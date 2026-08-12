"""Reglas de negocio: derivan asientos de staging a partir de cada documento.

- Inventario: entradas/salidas según el tipo de documento.
- Cartera (CxC): facturas de venta y sus notas.
- Cuentas por pagar (CxP): facturas de compra y sus notas.
"""

from . import cartera, cxp, inventario


def aplicar(con, documento_id: int, doc, tipo_negocio: str) -> None:
    """Aplica todas las reglas de negocio a un documento electrónico ya registrado."""
    inventario.aplicar(con, documento_id, doc, tipo_negocio)
    cartera.aplicar(con, documento_id, doc, tipo_negocio)
    cxp.aplicar(con, documento_id, doc, tipo_negocio)
