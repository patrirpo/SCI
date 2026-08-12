"""Cuentas por pagar: documentos de compra.

Cada factura de compra genera una partida abierta por su valor total.
Las notas crédito de compra generan partidas negativas y las notas débito,
positivas; el cruce definitivo contra facturas lo hace el ERP.
"""

from .. import basedatos

SIGNO = {
    "factura_compra": 1,
    "nota_credito_compra": -1,
    "nota_debito_compra": 1,
}


def aplicar(con, documento_id: int, doc, tipo_negocio: str) -> bool:
    signo = SIGNO.get(tipo_negocio)
    if signo is None:
        return False
    valor = doc.total * signo
    basedatos.insertar_cxp(
        con,
        documento_id,
        numero_factura=doc.numero,
        nit_proveedor=doc.nit_emisor,
        nombre_proveedor=doc.nombre_emisor,
        fecha_emision=doc.fecha,
        fecha_vencimiento=doc.fecha_vencimiento,
        valor=valor,
        saldo=valor,
    )
    return True
