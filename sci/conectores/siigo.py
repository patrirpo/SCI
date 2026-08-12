"""Conector para el API de SIIGO Nube (plantilla).

SIIGO es uno de los ERP más usados en Colombia; este conector implementa
la autenticación y un envío básico. ANTES de usarlo en producción hay que
completar la parametrización propia de la cuenta SIIGO (ids de tipo de
comprobante, ids de vendedor, códigos de impuestos y de bodega), que se
consultan en el API (/v1/document-types, /v1/taxes, /v1/users).

Configuración (config/config.yaml → erp.siigo):

    base_url: https://api.siigo.com
    usuario: correo@empresa.com
    access_key: "..."     # o variable de entorno SCI_SIIGO_ACCESS_KEY
    partner_id: sci-tecnelec
"""

import os

import requests

from ..configuracion import valor
from .base import ConectorERP, RespuestaEnvio

_TIPOS_SOPORTADOS = {"factura_venta", "nota_credito_venta", "factura_compra"}


class ConectorSIIGO(ConectorERP):
    nombre = "siigo"

    def __init__(self, config: dict):
        super().__init__(config)
        self.base_url = (valor(config, "erp.siigo.base_url", "https://api.siigo.com") or "").rstrip("/")
        self.usuario = valor(config, "erp.siigo.usuario", "")
        self.access_key = os.environ.get("SCI_SIIGO_ACCESS_KEY") or valor(
            config, "erp.siigo.access_key", ""
        )
        self.partner_id = valor(config, "erp.siigo.partner_id", "sci-tecnelec")
        self._token = None

    def _autenticar(self) -> str:
        if self._token:
            return self._token
        if not self.usuario or not self.access_key:
            raise RuntimeError(
                "Configure erp.siigo.usuario y la variable de entorno SCI_SIIGO_ACCESS_KEY"
            )
        respuesta = requests.post(
            f"{self.base_url}/auth",
            json={"username": self.usuario, "access_key": self.access_key},
            headers={"Partner-Id": self.partner_id},
            timeout=30,
        )
        respuesta.raise_for_status()
        self._token = respuesta.json()["access_token"]
        return self._token

    def _cabeceras(self) -> dict:
        return {
            "Authorization": f"Bearer {self._autenticar()}",
            "Partner-Id": self.partner_id,
            "Content-Type": "application/json",
        }

    def probar_conexion(self) -> RespuestaEnvio:
        try:
            self._autenticar()
        except Exception as exc:  # noqa: BLE001 - se informa el motivo al usuario
            return RespuestaEnvio(False, f"autenticación SIIGO fallida: {exc}")
        return RespuestaEnvio(True, "autenticación SIIGO correcta")

    def enviar_documento(self, documento: dict, items: list[dict]) -> RespuestaEnvio:
        tipo = documento.get("tipo")
        if tipo not in _TIPOS_SOPORTADOS:
            return RespuestaEnvio(
                False,
                f"el conector SIIGO aún no mapea el tipo {tipo!r}; "
                "use el conector 'archivo' para importarlo manualmente",
            )
        # Carga mínima; los campos comentados dependen de la parametrización
        # de cada cuenta SIIGO y deben completarse antes de producción.
        carga = {
            # "document": {"id": <id del tipo de comprobante en /v1/document-types>},
            "date": documento.get("fecha"),
            "customer": {"identification": documento.get("nit_tercero")},
            "observations": f"Cargado por SCI desde {documento.get('archivo_origen')}",
            "items": [
                {
                    "code": item.get("codigo"),
                    "description": item.get("descripcion"),
                    "quantity": float(item.get("cantidad") or 0),
                    "price": float(item.get("precio_unitario") or 0),
                }
                for item in items
            ],
        }
        ruta = "/v1/invoices" if tipo != "nota_credito_venta" else "/v1/credit-notes"
        try:
            respuesta = requests.post(
                self.base_url + ruta, json=carga, headers=self._cabeceras(), timeout=60
            )
        except requests.RequestException as exc:
            return RespuestaEnvio(False, f"error de red con SIIGO: {exc}")
        if respuesta.ok:
            return RespuestaEnvio(True, f"HTTP {respuesta.status_code}")
        return RespuestaEnvio(False, f"HTTP {respuesta.status_code}: {respuesta.text[:300]}")
