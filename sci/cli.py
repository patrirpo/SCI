"""Interfaz de línea de comandos del sistema SCI.

Comandos:
    sci inicializar        Crea carpetas de trabajo, config de ejemplo y base de datos.
    sci dian iniciar-sesion  Guarda la sesión del portal DIAN (interactivo).
    sci dian descargar     Descarga documentos del portal DIAN a la carpeta de entrada.
    sci procesar           Procesa la carpeta de entrada y aplica inventario/cartera/CxP.
    sci enviar             Envía al ERP los documentos aplicados.
    sci exportar           Genera CSV de revisión desde la base de staging.
    sci estado             Muestra un resumen de la base de staging.
    sci probar-conexion    Verifica el conector ERP activo.
"""

import argparse
import datetime as dt
import shutil
import sys
from pathlib import Path

from . import __version__, basedatos, conectores, envio, exportador, procesador
from .configuracion import cargar, valor


def _abrir_bd(config):
    return basedatos.conectar(valor(config, "base_datos"))


def _cmd_inicializar(config, _args) -> int:
    for clave in ("rutas.entrada", "rutas.procesados", "rutas.errores", "rutas.salida"):
        Path(valor(config, clave)).mkdir(parents=True, exist_ok=True)
    destino_config = Path("config/config.yaml")
    ejemplo = Path("config/config.ejemplo.yaml")
    if not destino_config.exists() and ejemplo.exists():
        destino_config.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ejemplo, destino_config)
        print(f"Configuración creada en {destino_config}; ajústela antes de procesar.")
    _abrir_bd(config).close()
    print("Carpetas y base de datos listas.")
    return 0


def _cmd_procesar(config, args) -> int:
    con = _abrir_bd(config)
    try:
        resultado = procesador.procesar_directorio(config, con)
        print(
            f"Archivos procesados: {resultado.archivos_procesados} | "
            f"documentos nuevos: {resultado.documentos_nuevos} | "
            f"duplicados omitidos: {resultado.duplicados} | "
            f"ajustes de inventario: {resultado.ajustes_inventario} | "
            f"ignorados: {resultado.archivos_ignorados}"
        )
        for nombre, motivo in resultado.errores:
            print(f"  ERROR {nombre}: {motivo}")

        if valor(config, "erp.enviar_automatico", True) and not args.sin_envio:
            enviados, fallidos = envio.enviar_pendientes(config, con)
            print(f"Envío al ERP ({valor(config, 'erp.conector')}): {enviados} ok, {fallidos} fallidos")
        return 1 if resultado.hubo_errores else 0
    finally:
        con.close()


def _cmd_enviar(config, _args) -> int:
    con = _abrir_bd(config)
    try:
        enviados, fallidos = envio.enviar_pendientes(config, con)
        print(f"Envío al ERP ({valor(config, 'erp.conector')}): {enviados} ok, {fallidos} fallidos")
        return 1 if fallidos else 0
    finally:
        con.close()


def _cmd_exportar(config, _args) -> int:
    con = _abrir_bd(config)
    try:
        rutas = exportador.exportar(con, valor(config, "rutas.salida"))
        for ruta in rutas:
            print(f"  generado: {ruta}")
        return 0
    finally:
        con.close()


def _cmd_estado(config, _args) -> int:
    con = _abrir_bd(config)
    try:
        datos = basedatos.resumen(con)
        print("Documentos por estado:")
        for estado, cantidad in sorted(datos["documentos_por_estado"].items()):
            print(f"  {estado}: {cantidad}")
        print("Documentos por tipo:")
        for tipo, cantidad in sorted(datos["documentos_por_tipo"].items()):
            print(f"  {tipo}: {cantidad}")
        print(f"Movimientos de inventario: {datos['movimientos_inventario']}")
        print(f"Saldo cartera (CxC): {datos['saldo_cartera']:,}")
        print(f"Saldo cuentas por pagar: {datos['saldo_cxp']:,}")
        return 0
    finally:
        con.close()


def _cmd_probar_conexion(config, _args) -> int:
    conector = conectores.crear(config)
    respuesta = conector.probar_conexion()
    print(f"Conector '{conector.nombre}': {'OK' if respuesta.exito else 'FALLO'} - {respuesta.mensaje}")
    return 0 if respuesta.exito else 1


def _cmd_dian(config, args) -> int:
    from .dian.descargador import DescargadorDIAN, PlaywrightNoInstaladoError, SesionExpiradaError

    descargador = DescargadorDIAN(config)
    try:
        if args.accion == "iniciar-sesion":
            descargador.iniciar_sesion_interactiva()
            return 0
        # descargar
        hasta = args.hasta or dt.date.today().isoformat()
        desde = args.desde or (dt.date.today() - dt.timedelta(days=7)).isoformat()
        tipos = ("recibidos", "enviados") if args.tipo == "ambos" else (args.tipo,)
        archivos = descargador.descargar(desde, hasta, tipos=tipos, visible=args.visible)
        print(f"Descargados {len(archivos)} archivos a {descargador.dir_entrada}")
        print("Ejecute ahora: sci procesar")
        return 0
    except (PlaywrightNoInstaladoError, SesionExpiradaError) as exc:
        print(f"ERROR: {exc}")
        return 1


def principal(argv=None) -> int:
    analizador = argparse.ArgumentParser(
        prog="sci",
        description="SCI - integración de documentos de TECNELEC hacia el ERP",
    )
    analizador.add_argument("--config", help="ruta del archivo de configuración YAML")
    analizador.add_argument("--version", action="version", version=f"sci {__version__}")
    subcomandos = analizador.add_subparsers(dest="comando", required=True)

    subcomandos.add_parser("inicializar", help="crea carpetas, config y base de datos")

    parser_procesar = subcomandos.add_parser("procesar", help="procesa la carpeta de entrada")
    parser_procesar.add_argument(
        "--sin-envio", action="store_true", help="no enviar al ERP al terminar"
    )

    subcomandos.add_parser("enviar", help="envía al ERP los documentos aplicados")
    subcomandos.add_parser("exportar", help="genera CSV de revisión")
    subcomandos.add_parser("estado", help="resumen de la base de staging")
    subcomandos.add_parser("probar-conexion", help="verifica el conector ERP activo")

    parser_dian = subcomandos.add_parser("dian", help="descarga de documentos del portal DIAN")
    parser_dian.add_argument("accion", choices=("iniciar-sesion", "descargar"))
    parser_dian.add_argument("--desde", help="fecha inicial AAAA-MM-DD (por defecto: hace 7 días)")
    parser_dian.add_argument("--hasta", help="fecha final AAAA-MM-DD (por defecto: hoy)")
    parser_dian.add_argument(
        "--tipo", choices=("recibidos", "enviados", "ambos"), default="ambos"
    )
    parser_dian.add_argument(
        "--visible", action="store_true", help="muestra el navegador durante la descarga"
    )

    args = analizador.parse_args(argv)
    config = cargar(args.config)

    comandos = {
        "inicializar": _cmd_inicializar,
        "procesar": _cmd_procesar,
        "enviar": _cmd_enviar,
        "exportar": _cmd_exportar,
        "estado": _cmd_estado,
        "probar-conexion": _cmd_probar_conexion,
        "dian": _cmd_dian,
    }
    return comandos[args.comando](config, args)


if __name__ == "__main__":
    sys.exit(principal())
