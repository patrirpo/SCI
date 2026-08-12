import shutil
import zipfile
from decimal import Decimal
from pathlib import Path

from sci import basedatos, envio, exportador, procesador
from sci.configuracion import PREDETERMINADA, _fusionar
from tests.conftest import EJEMPLOS

NIT_TECNELEC = "890937525"


def _config_de_prueba(tmp_path: Path) -> dict:
    return _fusionar(
        PREDETERMINADA,
        {
            "empresa": {"nit": NIT_TECNELEC},
            "rutas": {
                "entrada": str(tmp_path / "entrada"),
                "procesados": str(tmp_path / "procesados"),
                "errores": str(tmp_path / "errores"),
                "salida": str(tmp_path / "salida"),
            },
            "base_datos": str(tmp_path / "sci.db"),
        },
    )


def _copiar_ejemplos(destino: Path):
    destino.mkdir(parents=True, exist_ok=True)
    for nombre in (
        "factura_venta_ejemplo.xml",
        "factura_compra_ejemplo.xml",
        "ajuste_inventario_ejemplo.csv",
    ):
        shutil.copy(EJEMPLOS / nombre, destino / nombre)


def test_pipeline_completo(tmp_path):
    config = _config_de_prueba(tmp_path)
    _copiar_ejemplos(Path(config["rutas"]["entrada"]))

    resultado = procesador.procesar_directorio(config)

    assert resultado.errores == []
    assert resultado.archivos_procesados == 3
    assert resultado.documentos_nuevos == 3
    assert resultado.ajustes_inventario == 3

    con = basedatos.conectar(config["base_datos"])

    # La venta quedó en cartera y la compra en CxP, cada una por su total.
    cartera = con.execute("SELECT * FROM cartera").fetchall()
    assert len(cartera) == 1
    assert cartera[0]["numero_factura"] == "FVE-1001"
    assert Decimal(cartera[0]["saldo"]) == Decimal("119000.00")

    cxp = con.execute("SELECT * FROM cxp").fetchall()
    assert len(cxp) == 1
    assert cxp[0]["nit_proveedor"] == "811222333"
    assert Decimal(cxp[0]["saldo"]) == Decimal("595000.00")

    # Inventario: venta (2 salidas) + compra (2 entradas) + CSV (1 entrada,
    # 1 salida y 1 ajuste).
    movimientos = con.execute(
        "SELECT tipo, COUNT(*) AS cantidad FROM movimientos_inventario GROUP BY tipo"
    ).fetchall()
    conteos = {fila["tipo"]: fila["cantidad"] for fila in movimientos}
    assert conteos == {"salida": 3, "entrada": 3, "ajuste": 1}

    # Los archivos se movieron a procesados y la entrada quedó vacía.
    assert list(Path(config["rutas"]["entrada"]).iterdir()) == []
    assert len(list(Path(config["rutas"]["procesados"]).iterdir())) == 3
    con.close()


def test_reproceso_no_duplica(tmp_path):
    config = _config_de_prueba(tmp_path)
    _copiar_ejemplos(Path(config["rutas"]["entrada"]))
    procesador.procesar_directorio(config)

    _copiar_ejemplos(Path(config["rutas"]["entrada"]))
    resultado = procesador.procesar_directorio(config)

    assert resultado.documentos_nuevos == 0
    assert resultado.duplicados == 3

    con = basedatos.conectar(config["base_datos"])
    assert con.execute("SELECT COUNT(*) FROM documentos").fetchone()[0] == 3
    con.close()


def test_zip_dian_se_procesa(tmp_path):
    config = _config_de_prueba(tmp_path)
    entrada = Path(config["rutas"]["entrada"])
    entrada.mkdir(parents=True)

    contenido = (EJEMPLOS / "factura_venta_ejemplo.xml").read_text(encoding="utf-8")
    contenido = contenido.replace("FVE-1001", "FVE-1002").replace("e5f9c3a1", "ffff0000")
    with zipfile.ZipFile(entrada / "documento_dian.zip", "w") as contenedor:
        contenedor.writestr("fv08000000000000000000.xml", contenido)
        contenedor.writestr("representacion_grafica.pdf", b"%PDF-1.4 falso")

    resultado = procesador.procesar_directorio(config)
    assert resultado.errores == []
    assert resultado.documentos_nuevos == 1

    con = basedatos.conectar(config["base_datos"])
    fila = con.execute("SELECT numero, tipo FROM documentos").fetchone()
    assert fila["numero"] == "FVE-1002"
    assert fila["tipo"] == "factura_venta"
    con.close()


def test_archivo_invalido_va_a_errores(tmp_path):
    config = _config_de_prueba(tmp_path)
    entrada = Path(config["rutas"]["entrada"])
    entrada.mkdir(parents=True)
    (entrada / "roto.xml").write_text("<esto no es una factura>", encoding="utf-8")

    resultado = procesador.procesar_directorio(config)

    assert len(resultado.errores) == 1
    errores = list(Path(config["rutas"]["errores"]).iterdir())
    assert any(ruta.name == "roto.xml" for ruta in errores)
    assert any(ruta.name.endswith(".error.txt") for ruta in errores)


def test_envio_con_conector_archivo_y_exportacion(tmp_path):
    config = _config_de_prueba(tmp_path)
    _copiar_ejemplos(Path(config["rutas"]["entrada"]))
    procesador.procesar_directorio(config)

    con = basedatos.conectar(config["base_datos"])
    enviados, fallidos = envio.enviar_pendientes(config, con)
    assert (enviados, fallidos) == (3, 0)
    assert basedatos.documentos_por_estado(con, "aplicado") == []
    assert len(basedatos.documentos_por_estado(con, "enviado")) == 3

    salida_erp = Path(config["rutas"]["salida"]) / "erp"
    assert (salida_erp / "documentos_erp.csv").exists()
    assert (salida_erp / "items_erp.csv").exists()

    rutas = exportador.exportar(con, config["rutas"]["salida"])
    assert len(rutas) == 4
    for ruta in rutas:
        assert Path(ruta).exists()
    con.close()
