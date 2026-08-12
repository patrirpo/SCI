"""Parser de documentos electrónicos DIAN en formato UBL 2.1.

Soporta facturas (Invoice), notas crédito (CreditNote) y notas débito
(DebitNote), tanto en su forma directa como envueltos en un
AttachedDocument (formato en que la DIAN distribuye los documentos, con
el documento real incrustado en cac:Attachment/cac:ExternalReference/
cbc:Description).

La búsqueda de elementos se hace por nombre local (ignorando los
namespaces) para tolerar las variantes de los distintos proveedores
tecnológicos de facturación.
"""

import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

TIPOS_UBL = ("Invoice", "CreditNote", "DebitNote")

_NOMBRE_LINEA = {
    "Invoice": "InvoiceLine",
    "CreditNote": "CreditNoteLine",
    "DebitNote": "DebitNoteLine",
}

_NOMBRES_CANTIDAD = ("InvoicedQuantity", "CreditedQuantity", "DebitedQuantity")


class FormatoNoSoportadoError(Exception):
    """El XML no es un documento UBL que el sistema sepa interpretar."""


@dataclass
class ItemDocumento:
    codigo: str
    descripcion: str
    cantidad: Decimal
    precio_unitario: Decimal
    total: Decimal


@dataclass
class DocumentoElectronico:
    tipo_ubl: str
    numero: str
    cufe: str | None
    fecha: str | None
    fecha_vencimiento: str | None
    moneda: str
    nit_emisor: str | None
    nombre_emisor: str | None
    nit_receptor: str | None
    nombre_receptor: str | None
    subtotal: Decimal
    impuestos: Decimal
    total: Decimal
    items: list[ItemDocumento] = field(default_factory=list)


def _local(etiqueta: str) -> str:
    return etiqueta.rsplit("}", 1)[-1] if "}" in etiqueta else etiqueta


def _hijos(elemento, nombre: str):
    return [hijo for hijo in elemento if _local(hijo.tag) == nombre]


def _hijo(elemento, *ruta: str):
    actual = elemento
    for nombre in ruta:
        if actual is None:
            return None
        encontrados = _hijos(actual, nombre)
        if not encontrados:
            return None
        actual = encontrados[0]
    return actual


def _texto(elemento, *ruta: str) -> str | None:
    nodo = _hijo(elemento, *ruta)
    if nodo is None or nodo.text is None:
        return None
    texto = nodo.text.strip()
    return texto or None


def _decimal(texto: str | None) -> Decimal:
    if not texto:
        return Decimal("0")
    try:
        return Decimal(texto)
    except InvalidOperation as exc:
        raise FormatoNoSoportadoError(f"Valor numérico inválido en el XML: {texto!r}") from exc


def _tercero(raiz, nombre_parte: str) -> tuple[str | None, str | None]:
    """Extrae (NIT, razón social) de AccountingSupplierParty/AccountingCustomerParty."""
    parte = _hijo(raiz, nombre_parte, "Party")
    if parte is None:
        return None, None
    nit = _texto(parte, "PartyTaxScheme", "CompanyID") or _texto(
        parte, "PartyLegalEntity", "CompanyID"
    )
    nombre = (
        _texto(parte, "PartyTaxScheme", "RegistrationName")
        or _texto(parte, "PartyLegalEntity", "RegistrationName")
        or _texto(parte, "PartyName", "Name")
    )
    return nit, nombre


def _extraer_incrustado(raiz):
    """Si la raíz es un AttachedDocument, devuelve el documento incrustado."""
    if _local(raiz.tag) != "AttachedDocument":
        return raiz
    incrustado = _texto(raiz, "Attachment", "ExternalReference", "Description")
    if not incrustado:
        raise FormatoNoSoportadoError(
            "El AttachedDocument no contiene un documento incrustado en "
            "Attachment/ExternalReference/Description"
        )
    try:
        return ET.fromstring(incrustado.strip())
    except ET.ParseError as exc:
        raise FormatoNoSoportadoError(
            f"El documento incrustado en el AttachedDocument no es XML válido: {exc}"
        ) from exc


def parsear(contenido: str | bytes) -> DocumentoElectronico:
    """Convierte un XML UBL de la DIAN en un DocumentoElectronico normalizado."""
    if isinstance(contenido, bytes):
        contenido = contenido.decode("utf-8", errors="replace")

    try:
        raiz = ET.fromstring(contenido.strip())
    except ET.ParseError as exc:
        raise FormatoNoSoportadoError(f"XML inválido: {exc}") from exc

    raiz = _extraer_incrustado(raiz)
    tipo_ubl = _local(raiz.tag)
    if tipo_ubl not in TIPOS_UBL:
        raise FormatoNoSoportadoError(
            f"Tipo de documento UBL no soportado: {tipo_ubl} "
            f"(se esperaba uno de {', '.join(TIPOS_UBL)})"
        )

    numero = _texto(raiz, "ID")
    if not numero:
        raise FormatoNoSoportadoError("El documento no tiene número (cbc:ID)")

    nit_emisor, nombre_emisor = _tercero(raiz, "AccountingSupplierParty")
    nit_receptor, nombre_receptor = _tercero(raiz, "AccountingCustomerParty")

    # DebitNote usa RequestedMonetaryTotal; Invoice y CreditNote, LegalMonetaryTotal.
    totales = _hijo(raiz, "LegalMonetaryTotal") or _hijo(raiz, "RequestedMonetaryTotal")
    subtotal = _decimal(_texto(totales, "LineExtensionAmount")) if totales is not None else Decimal("0")
    total = Decimal("0")
    if totales is not None:
        total = _decimal(
            _texto(totales, "PayableAmount") or _texto(totales, "TaxInclusiveAmount")
        )

    impuestos = Decimal("0")
    for nodo_impuesto in _hijos(raiz, "TaxTotal"):
        impuestos += _decimal(_texto(nodo_impuesto, "TaxAmount"))

    fecha_vencimiento = _texto(raiz, "DueDate")
    if not fecha_vencimiento:
        for medio_pago in _hijos(raiz, "PaymentMeans"):
            fecha_vencimiento = _texto(medio_pago, "PaymentDueDate")
            if fecha_vencimiento:
                break

    items = []
    for linea in _hijos(raiz, _NOMBRE_LINEA[tipo_ubl]):
        cantidad = Decimal("0")
        for nombre_cantidad in _NOMBRES_CANTIDAD:
            texto_cantidad = _texto(linea, nombre_cantidad)
            if texto_cantidad is not None:
                cantidad = _decimal(texto_cantidad)
                break
        codigo = (
            _texto(linea, "Item", "SellersItemIdentification", "ID")
            or _texto(linea, "Item", "StandardItemIdentification", "ID")
            or ""
        )
        items.append(
            ItemDocumento(
                codigo=codigo,
                descripcion=_texto(linea, "Item", "Description") or "",
                cantidad=cantidad,
                precio_unitario=_decimal(_texto(linea, "Price", "PriceAmount")),
                total=_decimal(_texto(linea, "LineExtensionAmount")),
            )
        )

    return DocumentoElectronico(
        tipo_ubl=tipo_ubl,
        numero=numero,
        cufe=_texto(raiz, "UUID"),
        fecha=_texto(raiz, "IssueDate"),
        fecha_vencimiento=fecha_vencimiento,
        moneda=_texto(raiz, "DocumentCurrencyCode") or "COP",
        nit_emisor=nit_emisor,
        nombre_emisor=nombre_emisor,
        nit_receptor=nit_receptor,
        nombre_receptor=nombre_receptor,
        subtotal=subtotal,
        impuestos=impuestos,
        total=total,
        items=items,
    )
