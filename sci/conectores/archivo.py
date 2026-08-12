"""Conector de archivos planos: genera CSV listos para importar en el ERP.

Es el conector por defecto: funciona con cualquier ERP que permita
importar plantillas (SIIGO, World Office, SAP B1, etc.) y sirve para
validar la integración antes de conectar un API.
"""

import csv
import os

from ..configuracion import valor
from .base import ConectorERP, RespuestaEnvio

_COLUMNAS_DOCUMENTO = (
    "id", "tipo", "numero", "cufe", "fecha", "fecha_vencimiento",
    "nit_tercero", "nombre_tercero", "moneda", "subtotal", "impuestos", "total",
)
_COLUMNAS_ITEM = (
    "documento_id", "numero_documento", "codigo", "descripcion",
    "cantidad", "precio_unitario", "total",
)


class ConectorArchivo(ConectorERP):
    nombre = "archivo"

    def __init__(self, config: dict):
        super().__init__(config)
        self.directorio = os.path.join(valor(config, "rutas.salida", "salida"), "erp")

    def _agregar_fila(self, nombre_archivo: str, columnas: tuple, fila: dict):
        os.makedirs(self.directorio, exist_ok=True)
        ruta = os.path.join(self.directorio, nombre_archivo)
        nuevo = not os.path.exists(ruta)
        with open(ruta, "a", encoding="utf-8-sig", newline="") as archivo:
            escritor = csv.DictWriter(archivo, fieldnames=columnas, delimiter=";", extrasaction="ignore")
            if nuevo:
                escritor.writeheader()
            escritor.writerow(fila)

    def enviar_documento(self, documento: dict, items: list[dict]) -> RespuestaEnvio:
        self._agregar_fila("documentos_erp.csv", _COLUMNAS_DOCUMENTO, documento)
        for item in items:
            fila = dict(item)
            fila["numero_documento"] = documento.get("numero")
            self._agregar_fila("items_erp.csv", _COLUMNAS_ITEM, fila)
        return RespuestaEnvio(True, f"agregado a {self.directorio}")
