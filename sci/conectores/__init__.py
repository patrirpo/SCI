"""Conectores hacia el ERP. La fábrica `crear` elige el conector activo según la configuración."""

from ..configuracion import valor
from .archivo import ConectorArchivo
from .base import ConectorERP, RespuestaEnvio
from .rest import ConectorREST
from .siigo import ConectorSIIGO

_CONECTORES = {
    "archivo": ConectorArchivo,
    "rest": ConectorREST,
    "siigo": ConectorSIIGO,
}


def crear(config: dict) -> ConectorERP:
    nombre = valor(config, "erp.conector", "archivo")
    clase = _CONECTORES.get(nombre)
    if clase is None:
        raise ValueError(
            f"Conector ERP desconocido: {nombre!r}. Disponibles: {', '.join(sorted(_CONECTORES))}"
        )
    return clase(config)


__all__ = ["ConectorERP", "RespuestaEnvio", "crear"]
