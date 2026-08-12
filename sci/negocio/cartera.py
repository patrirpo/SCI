"""Cartera (cuentas por cobrar): documentos de venta.

Cada factura de venta genera una partida abierta por su valor total.
Las notas crédito de venta generan partidas negativas y las notas débito,
positivas; el cruce definitivo contra facturas lo hace el ERP.
"""

from .. import basedatos

SIGNO = {
    "factura_venta": 1,
    "nota_credito_venta": -1,
    "nota_debito_venta": 1,
}


def aplicar(con, documento_id: int, doc, tipo_negocio: str) -> bool:
    signo = SIGNO.get(tipo_negocio)
    if signo is None:
        return False
    valor = doc.total * signo
    basedatos.insertar_cartera(
        con,
        documento_id,
        numero_factura=doc.numero,
        nit_cliente=doc.nit_receptor,
        nombre_cliente=doc.nombre_receptor,
        fecha_emision=doc.fecha,
        fecha_vencimiento=doc.fecha_vencimiento,
        valor=valor,
        saldo=valor,
    )
    return True
