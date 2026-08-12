"""Carga y acceso a la configuración del sistema (config/config.yaml)."""

import copy
import os

import yaml

RUTAS_CONFIG_PREDETERMINADAS = ("config/config.yaml", "config.yaml")

PREDETERMINADA = {
    "empresa": {
        "nombre": "TECNELEC",
        # NIT de la empresa SIN dígito de verificación. Es obligatorio para
        # clasificar los documentos electrónicos como venta o compra.
        "nit": "",
    },
    "rutas": {
        "entrada": "documentos/entrada",
        "procesados": "documentos/procesados",
        "errores": "documentos/errores",
        "salida": "salida",
    },
    "base_datos": "datos/sci.db",
    "dian": {
        # NIT con el que se ingresa al portal de facturación de la DIAN.
        # Si se deja vacío se usa empresa.nit.
        "nit": "",
        "url_portal": "https://catalogo-vpfe.dian.gov.co",
        # Archivo (gitignored) donde se guarda la sesión del portal.
        "estado_sesion": "datos/dian_sesion.json",
        "espera_ms": 1500,
    },
    "erp": {
        # Conector activo: archivo | rest | siigo
        "conector": "archivo",
        # Si es verdadero, `sci procesar` envía al ERP los documentos
        # aplicados al terminar la carga.
        "enviar_automatico": True,
        "rest": {
            "base_url": "",
            "token": "",
            "ruta_salud": "/",
            "timeout_segundos": 30,
            "endpoints": {
                "factura_venta": "/ventas/facturas",
                "factura_compra": "/compras/facturas",
                "nota_credito_venta": "/ventas/notas-credito",
                "nota_credito_compra": "/compras/notas-credito",
                "nota_debito_venta": "/ventas/notas-debito",
                "nota_debito_compra": "/compras/notas-debito",
                "ajuste_inventario": "/inventario/ajustes",
            },
        },
        "siigo": {
            "base_url": "https://api.siigo.com",
            "usuario": "",
            "access_key": "",
            "partner_id": "sci-tecnelec",
        },
    },
}


def _fusionar(base: dict, extra: dict) -> dict:
    """Fusión profunda: los valores de `extra` prevalecen sobre `base`."""
    resultado = copy.deepcopy(base)
    for clave, valor_extra in (extra or {}).items():
        if isinstance(valor_extra, dict) and isinstance(resultado.get(clave), dict):
            resultado[clave] = _fusionar(resultado[clave], valor_extra)
        else:
            resultado[clave] = copy.deepcopy(valor_extra)
    return resultado


def cargar(ruta: str | None = None) -> dict:
    """Carga la configuración desde YAML fusionada con los valores por defecto.

    Si no se indica `ruta`, busca `config/config.yaml` y luego `config.yaml`
    en el directorio de trabajo. Si no existe ninguno, usa los valores por
    defecto.
    """
    if ruta is None:
        for candidata in RUTAS_CONFIG_PREDETERMINADAS:
            if os.path.exists(candidata):
                ruta = candidata
                break

    if ruta is None:
        return copy.deepcopy(PREDETERMINADA)

    with open(ruta, "r", encoding="utf-8") as archivo:
        datos = yaml.safe_load(archivo) or {}
    if not isinstance(datos, dict):
        raise ValueError(f"El archivo de configuración {ruta} no es un mapa YAML válido")
    return _fusionar(PREDETERMINADA, datos)


def valor(config: dict, ruta_punteada: str, defecto=None):
    """Accede a un valor anidado con notación de puntos: valor(cfg, 'erp.conector')."""
    actual = config
    for parte in ruta_punteada.split("."):
        if not isinstance(actual, dict) or parte not in actual:
            return defecto
        actual = actual[parte]
    return actual
