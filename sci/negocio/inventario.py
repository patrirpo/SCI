"""Movimientos de inventario derivados de los documentos electrónicos.

- Factura de venta: salida de inventario.
- Factura de compra: entrada de inventario.
- Nota crédito de venta (devolución de cliente): entrada.
- Nota crédito de compra (devolución a proveedor): salida.
- Notas débito: sin efecto en inventario (ajuste financiero).
"""

from .. import basedatos

DIRECCION = {
    "factura_venta": "salida",
    "factura_compra": "entrada",
    "nota_credito_venta": "entrada",
    "nota_credito_compra": "salida",
}


def aplicar(con, documento_id: int, doc, tipo_negocio: str) -> int:
    direccion = DIRECCION.get(tipo_negocio)
    if direccion is None:
        return 0
    registrados = 0
    for item in doc.items:
        basedatos.insertar_movimiento(
            con,
            documento_id,
            fecha=doc.fecha,
            codigo=item.codigo,
            descripcion=item.descripcion,
            tipo=direccion,
            cantidad=item.cantidad,
            costo_unitario=item.precio_unitario,
        )
        registrados += 1
    return registrados
