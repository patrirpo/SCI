"""Clasifica un documento electrónico como venta o compra según el NIT de la empresa."""

from .parsers.factura_dian import DocumentoElectronico

_BASE_POR_TIPO_UBL = {
    "Invoice": "factura",
    "CreditNote": "nota_credito",
    "DebitNote": "nota_debito",
}


class DocumentoAjenoError(Exception):
    """El documento no menciona a la empresa ni como emisor ni como receptor."""


def _solo_digitos(texto: str | None) -> str:
    return "".join(c for c in (texto or "") if c.isdigit())


def nits_equivalentes(a: str | None, b: str | None) -> bool:
    """Compara dos NIT ignorando separadores y tolerando el dígito de verificación.

    '890937525', '890.937.525' y '890937525-0' se consideran equivalentes.
    """
    da, db = _solo_digitos(a), _solo_digitos(b)
    if not da or not db:
        return False
    if da == db:
        return True
    corto, largo = sorted((da, db), key=len)
    return len(largo) == len(corto) + 1 and largo.startswith(corto)


def clasificar(doc: DocumentoElectronico, nit_empresa: str) -> tuple[str, str | None, str | None]:
    """Devuelve (tipo_negocio, nit_tercero, nombre_tercero).

    tipo_negocio: factura_venta | factura_compra | nota_credito_venta |
    nota_credito_compra | nota_debito_venta | nota_debito_compra.
    El tercero es la contraparte: el cliente en ventas, el proveedor en compras.
    """
    if not _solo_digitos(nit_empresa):
        raise ValueError(
            "Configure empresa.nit en config/config.yaml para poder clasificar "
            "los documentos como venta o compra"
        )
    base = _BASE_POR_TIPO_UBL[doc.tipo_ubl]
    if nits_equivalentes(doc.nit_emisor, nit_empresa):
        return f"{base}_venta", doc.nit_receptor, doc.nombre_receptor
    if nits_equivalentes(doc.nit_receptor, nit_empresa):
        return f"{base}_compra", doc.nit_emisor, doc.nombre_emisor
    raise DocumentoAjenoError(
        f"El documento {doc.numero} no corresponde a la empresa configurada "
        f"(NIT {nit_empresa}): emisor {doc.nit_emisor}, receptor {doc.nit_receptor}"
    )
