"""Conector REST genérico: envía cada documento como JSON a un endpoint por tipo.

Configuración (config/config.yaml → erp.rest):

    base_url: https://mi-erp.ejemplo.com/api
    token: "..."            # se envía como Authorization: Bearer <token>
    endpoints:
      factura_venta: /ventas/facturas
      factura_compra: /compras/facturas
      ...
"""

import requests

from ..configuracion import valor
from .base import ConectorERP, RespuestaEnvio


class ConectorREST(ConectorERP):
    nombre = "rest"

    def __init__(self, config: dict):
        super().__init__(config)
        self.base_url = (valor(config, "erp.rest.base_url", "") or "").rstrip("/")
        self.token = valor(config, "erp.rest.token", "")
        self.endpoints = valor(config, "erp.rest.endpoints", {}) or {}
        self.timeout = valor(config, "erp.rest.timeout_segundos", 30)

    def _cabeceras(self) -> dict:
        cabeceras = {"Content-Type": "application/json"}
        if self.token:
            cabeceras["Authorization"] = f"Bearer {self.token}"
        return cabeceras

    def probar_conexion(self) -> RespuestaEnvio:
        if not self.base_url:
            return RespuestaEnvio(False, "configure erp.rest.base_url")
        ruta_salud = valor(self.config, "erp.rest.ruta_salud", "/")
        try:
            respuesta = requests.get(
                self.base_url + ruta_salud, headers=self._cabeceras(), timeout=self.timeout
            )
        except requests.RequestException as exc:
            return RespuestaEnvio(False, f"sin conexión: {exc}")
        return RespuestaEnvio(respuesta.status_code < 500, f"HTTP {respuesta.status_code}")

    def enviar_documento(self, documento: dict, items: list[dict]) -> RespuestaEnvio:
        if not self.base_url:
            return RespuestaEnvio(False, "configure erp.rest.base_url")
        ruta = self.endpoints.get(documento.get("tipo"))
        if not ruta:
            return RespuestaEnvio(
                False, f"sin endpoint configurado para el tipo {documento.get('tipo')!r}"
            )
        carga = {"documento": documento, "items": items}
        try:
            respuesta = requests.post(
                self.base_url + ruta, json=carga, headers=self._cabeceras(), timeout=self.timeout
            )
        except requests.RequestException as exc:
            return RespuestaEnvio(False, f"error de red: {exc}")
        if respuesta.ok:
            return RespuestaEnvio(True, f"HTTP {respuesta.status_code}")
        return RespuestaEnvio(False, f"HTTP {respuesta.status_code}: {respuesta.text[:300]}")
