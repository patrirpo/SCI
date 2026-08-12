from decimal import Decimal

import pytest

from sci.clasificador import DocumentoAjenoError, clasificar, nits_equivalentes
from sci.parsers import factura_dian
from tests.conftest import EJEMPLOS

NIT_TECNELEC = "890937525"


def test_parsea_factura_de_venta():
    doc = factura_dian.parsear((EJEMPLOS / "factura_venta_ejemplo.xml").read_bytes())

    assert doc.tipo_ubl == "Invoice"
    assert doc.numero == "FVE-1001"
    assert doc.cufe.startswith("e5f9c3a1")
    assert doc.fecha == "2026-08-01"
    assert doc.fecha_vencimiento == "2026-08-31"
    assert doc.nit_emisor == NIT_TECNELEC
    assert doc.nombre_emisor == "TECNELEC S.A.S."
    assert doc.nit_receptor == "800555111"
    assert doc.subtotal == Decimal("100000.00")
    assert doc.impuestos == Decimal("19000.00")
    assert doc.total == Decimal("119000.00")
    assert len(doc.items) == 2
    assert doc.items[0].codigo == "BRK-20A"
    assert doc.items[0].cantidad == Decimal("10")
    assert doc.items[1].precio_unitario == Decimal("1600.00")


def test_parsea_fecha_vencimiento_de_payment_means():
    doc = factura_dian.parsear((EJEMPLOS / "factura_compra_ejemplo.xml").read_bytes())
    assert doc.fecha_vencimiento == "2026-09-02"


def test_parsea_attached_document():
    factura = (EJEMPLOS / "factura_venta_ejemplo.xml").read_text(encoding="utf-8")
    cuerpo = factura.split("?>", 1)[1]
    envoltura = f"""<?xml version="1.0" encoding="UTF-8"?>
<AttachedDocument xmlns="urn:oasis:names:specification:ubl:schema:xsd:AttachedDocument-2"
                  xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
                  xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
  <cbc:ID>anexo-1</cbc:ID>
  <cac:Attachment>
    <cac:ExternalReference>
      <cbc:Description><![CDATA[{cuerpo}]]></cbc:Description>
    </cac:ExternalReference>
  </cac:Attachment>
</AttachedDocument>"""
    doc = factura_dian.parsear(envoltura)
    assert doc.numero == "FVE-1001"
    assert doc.total == Decimal("119000.00")


def test_rechaza_xml_desconocido():
    with pytest.raises(factura_dian.FormatoNoSoportadoError):
        factura_dian.parsear("<Otro><ID>1</ID></Otro>")


def test_nits_equivalentes_tolera_dv_y_separadores():
    assert nits_equivalentes("890937525", "890937525")
    assert nits_equivalentes("890.937.525", "890937525")
    assert nits_equivalentes("890937525-0", "890937525")
    assert nits_equivalentes("8909375250", "890937525")
    assert not nits_equivalentes("890937525", "811222333")
    assert not nits_equivalentes("", "890937525")


def test_clasifica_venta_y_compra():
    venta = factura_dian.parsear((EJEMPLOS / "factura_venta_ejemplo.xml").read_bytes())
    tipo, nit, nombre = clasificar(venta, NIT_TECNELEC)
    assert tipo == "factura_venta"
    assert nit == "800555111"
    assert nombre == "CLIENTE INDUSTRIAL S.A."

    compra = factura_dian.parsear((EJEMPLOS / "factura_compra_ejemplo.xml").read_bytes())
    tipo, nit, nombre = clasificar(compra, NIT_TECNELEC)
    assert tipo == "factura_compra"
    assert nit == "811222333"


def test_documento_ajeno_lanza_error():
    venta = factura_dian.parsear((EJEMPLOS / "factura_venta_ejemplo.xml").read_bytes())
    with pytest.raises(DocumentoAjenoError):
        clasificar(venta, "999999999")
