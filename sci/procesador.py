"""Pipeline principal: lee la carpeta de entrada, interpreta cada documento,
lo registra en la base de staging y aplica las reglas de negocio.

Formatos soportados en la carpeta de entrada:
- .xml : documento electrónico DIAN (factura, nota crédito o débito)
- .zip : contenedor DIAN (se procesan todos los .xml internos)
- .csv / .xlsx : ajustes de inventario

Los archivos procesados se mueven a `rutas.procesados`; los que fallan,
a `rutas.errores` junto con un .error.txt que explica el motivo.
"""

import datetime as dt
import hashlib
import shutil
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from . import basedatos, clasificador
from .configuracion import valor
from .parsers import factura_dian, tabular

EXTENSIONES_XML = {".xml"}
EXTENSIONES_ZIP = {".zip"}
EXTENSIONES_TABULARES = {".csv", ".xlsx", ".xlsm"}


@dataclass
class Resultado:
    archivos_procesados: int = 0
    archivos_ignorados: int = 0
    documentos_nuevos: int = 0
    duplicados: int = 0
    ajustes_inventario: int = 0
    errores: list[tuple[str, str]] = field(default_factory=list)

    @property
    def hubo_errores(self) -> bool:
        return bool(self.errores)


def _hash(contenido: bytes) -> str:
    return hashlib.sha256(contenido).hexdigest()


def _mover(archivo: Path, destino: Path) -> Path:
    destino.mkdir(parents=True, exist_ok=True)
    objetivo = destino / archivo.name
    contador = 1
    while objetivo.exists():
        objetivo = destino / f"{archivo.stem}_{contador}{archivo.suffix}"
        contador += 1
    shutil.move(str(archivo), str(objetivo))
    return objetivo


def _procesar_xml(con, config, contenido: bytes, origen: str, resultado: Resultado) -> None:
    hash_contenido = _hash(contenido)
    if basedatos.existe_hash(con, hash_contenido):
        resultado.duplicados += 1
        return

    doc = factura_dian.parsear(contenido)
    nit_empresa = valor(config, "empresa.nit", "")
    tipo_negocio, nit_tercero, nombre_tercero = clasificador.clasificar(doc, nit_empresa)

    if basedatos.existe_documento(con, tipo_negocio, doc.numero, nit_tercero):
        resultado.duplicados += 1
        return

    documento_id = basedatos.insertar_documento(
        con,
        tipo=tipo_negocio,
        numero=doc.numero,
        cufe=doc.cufe,
        fecha=doc.fecha,
        fecha_vencimiento=doc.fecha_vencimiento,
        nit_tercero=nit_tercero,
        nombre_tercero=nombre_tercero,
        moneda=doc.moneda,
        subtotal=doc.subtotal,
        impuestos=doc.impuestos,
        total=doc.total,
        archivo_origen=origen,
        hash_contenido=hash_contenido,
    )
    for item in doc.items:
        basedatos.insertar_item(
            con,
            documento_id,
            codigo=item.codigo,
            descripcion=item.descripcion,
            cantidad=item.cantidad,
            precio_unitario=item.precio_unitario,
            total=item.total,
        )

    from . import negocio  # importación local para evitar ciclos

    negocio.aplicar(con, documento_id, doc, tipo_negocio)
    basedatos.marcar_estado(con, documento_id, "aplicado")
    resultado.documentos_nuevos += 1


def _procesar_zip(con, config, archivo: Path, resultado: Resultado) -> None:
    with zipfile.ZipFile(archivo) as contenedor:
        nombres_xml = [n for n in contenedor.namelist() if n.lower().endswith(".xml")]
        if not nombres_xml:
            raise factura_dian.FormatoNoSoportadoError(
                f"El ZIP {archivo.name} no contiene archivos XML"
            )
        for nombre in nombres_xml:
            contenido = contenedor.read(nombre)
            _procesar_xml(con, config, contenido, f"{archivo.name}:{nombre}", resultado)


def _procesar_tabular(con, config, archivo: Path, resultado: Resultado) -> None:
    contenido = archivo.read_bytes()
    hash_contenido = _hash(contenido)
    if basedatos.existe_hash(con, hash_contenido):
        resultado.duplicados += 1
        return

    ajustes = tabular.leer(archivo)
    documento_id = basedatos.insertar_documento(
        con,
        tipo="ajuste_inventario",
        numero=archivo.name,
        fecha=dt.date.today().isoformat(),
        archivo_origen=archivo.name,
        hash_contenido=hash_contenido,
    )
    for ajuste in ajustes:
        basedatos.insertar_movimiento(
            con,
            documento_id,
            fecha=ajuste.fecha,
            codigo=ajuste.codigo,
            descripcion=ajuste.descripcion,
            tipo=ajuste.tipo,
            cantidad=ajuste.cantidad,
            costo_unitario=ajuste.costo_unitario,
        )
        basedatos.insertar_item(
            con,
            documento_id,
            codigo=ajuste.codigo,
            descripcion=ajuste.descripcion,
            cantidad=ajuste.cantidad,
            precio_unitario=ajuste.costo_unitario,
            total=None,
        )
    basedatos.marcar_estado(con, documento_id, "aplicado")
    resultado.ajustes_inventario += len(ajustes)
    resultado.documentos_nuevos += 1


def procesar_directorio(config: dict, con=None) -> Resultado:
    """Procesa todos los archivos pendientes en la carpeta de entrada."""
    conexion_propia = con is None
    if conexion_propia:
        con = basedatos.conectar(valor(config, "base_datos"))

    entrada = Path(valor(config, "rutas.entrada"))
    procesados = Path(valor(config, "rutas.procesados"))
    errores = Path(valor(config, "rutas.errores"))
    entrada.mkdir(parents=True, exist_ok=True)

    resultado = Resultado()
    try:
        for archivo in sorted(entrada.iterdir()):
            if not archivo.is_file():
                continue
            extension = archivo.suffix.lower()
            try:
                if extension in EXTENSIONES_XML:
                    _procesar_xml(con, config, archivo.read_bytes(), archivo.name, resultado)
                elif extension in EXTENSIONES_ZIP:
                    _procesar_zip(con, config, archivo, resultado)
                elif extension in EXTENSIONES_TABULARES:
                    _procesar_tabular(con, config, archivo, resultado)
                else:
                    resultado.archivos_ignorados += 1
                    continue
                con.commit()
                _mover(archivo, procesados)
                resultado.archivos_procesados += 1
            except Exception as exc:  # noqa: BLE001 - el motivo queda registrado
                con.rollback()
                resultado.errores.append((archivo.name, str(exc)))
                movido = _mover(archivo, errores)
                movido.with_suffix(movido.suffix + ".error.txt").write_text(
                    str(exc), encoding="utf-8"
                )
    finally:
        if conexion_propia:
            con.close()
    return resultado
