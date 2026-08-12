"""Interfaz común de los conectores hacia el ERP."""

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class RespuestaEnvio:
    exito: bool
    mensaje: str = ""


class ConectorERP(ABC):
    """Un conector sabe entregar al ERP un documento normalizado.

    `documento` es un dict con las columnas de la tabla `documentos` e
    `items` una lista de dicts con las columnas de `documento_items`.
    """

    nombre = "base"

    def __init__(self, config: dict):
        self.config = config

    def probar_conexion(self) -> RespuestaEnvio:
        return RespuestaEnvio(True, "este conector no requiere conexión")

    @abstractmethod
    def enviar_documento(self, documento: dict, items: list[dict]) -> RespuestaEnvio:
        ...
