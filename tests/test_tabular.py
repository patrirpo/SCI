from decimal import Decimal

import pytest

from sci.parsers import tabular
from tests.conftest import EJEMPLOS


def test_lee_csv_con_formato_colombiano():
    ajustes = tabular.leer(EJEMPLOS / "ajuste_inventario_ejemplo.csv")

    assert len(ajustes) == 3
    assert ajustes[0].codigo == "BRK-20A"
    assert ajustes[0].tipo == "entrada"
    assert ajustes[0].cantidad == Decimal("50")
    assert ajustes[0].costo_unitario == Decimal("5500.00")
    assert ajustes[2].cantidad == Decimal("-3")
    assert ajustes[2].tipo == "ajuste"


def test_lee_xlsx(tmp_path):
    from openpyxl import Workbook

    libro = Workbook()
    hoja = libro.active
    hoja.append(["Codigo", "Descripcion", "Tipo", "Cantidad", "Costo"])
    hoja.append(["TUB-1/2", "Tubo EMT 1/2", "entrada", 30, 4200])
    ruta = tmp_path / "ajustes.xlsx"
    libro.save(ruta)

    ajustes = tabular.leer(ruta)
    assert len(ajustes) == 1
    assert ajustes[0].codigo == "TUB-1/2"
    assert ajustes[0].cantidad == Decimal("30")
    assert ajustes[0].costo_unitario == Decimal("4200")


def test_columna_obligatoria_faltante(tmp_path):
    ruta = tmp_path / "malo.csv"
    ruta.write_text("Descripción;Tipo\nalgo;entrada\n", encoding="utf-8")
    with pytest.raises(tabular.ArchivoTabularError, match="cantidad"):
        tabular.leer(ruta)


def test_tipo_movimiento_invalido(tmp_path):
    ruta = tmp_path / "malo.csv"
    ruta.write_text("Codigo;Cantidad;Tipo\nX1;5;traslado\n", encoding="utf-8")
    with pytest.raises(tabular.ArchivoTabularError, match="traslado"):
        tabular.leer(ruta)
