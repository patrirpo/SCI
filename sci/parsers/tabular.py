"""Parser de archivos tabulares (CSV / Excel) con ajustes de inventario.

Columnas reconocidas (los encabezados se normalizan ignorando tildes,
mayúsculas y espacios):

- codigo (obligatoria)
- cantidad (obligatoria)
- tipo: entrada | salida | ajuste (opcional, por defecto 'ajuste')
- descripcion (opcional)
- costo_unitario / costo (opcional)
- fecha (opcional, formato AAAA-MM-DD)
"""

import csv
import unicodedata
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

from openpyxl import load_workbook

TIPOS_MOVIMIENTO = ("entrada", "salida", "ajuste")

_ALIAS_COLUMNAS = {
    "codigo": "codigo",
    "referencia": "codigo",
    "sku": "codigo",
    "descripcion": "descripcion",
    "nombre": "descripcion",
    "producto": "descripcion",
    "tipo": "tipo",
    "movimiento": "tipo",
    "cantidad": "cantidad",
    "costo_unitario": "costo_unitario",
    "costounitario": "costo_unitario",
    "costo": "costo_unitario",
    "valor_unitario": "costo_unitario",
    "fecha": "fecha",
}


class ArchivoTabularError(Exception):
    """El archivo tabular no tiene el formato esperado."""


@dataclass
class AjusteInventario:
    codigo: str
    descripcion: str
    tipo: str
    cantidad: Decimal
    costo_unitario: Decimal | None
    fecha: str | None


def _normalizar_encabezado(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", str(texto or ""))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return texto.strip().lower().replace(" ", "_")


def _a_decimal(valor) -> Decimal | None:
    """Convierte texto numérico tolerando formato colombiano (1.234,56)."""
    if valor is None:
        return None
    if isinstance(valor, (int, float, Decimal)):
        return Decimal(str(valor))
    texto = str(valor).strip().replace("$", "").replace(" ", "")
    if not texto:
        return None
    if "," in texto and "." in texto:
        texto = texto.replace(".", "").replace(",", ".")
    elif "," in texto:
        texto = texto.replace(",", ".")
    try:
        return Decimal(texto)
    except InvalidOperation as exc:
        raise ArchivoTabularError(f"Valor numérico inválido: {valor!r}") from exc


def leer(ruta: str | Path) -> list[AjusteInventario]:
    ruta = Path(ruta)
    extension = ruta.suffix.lower()
    if extension == ".csv":
        encabezados, filas = _leer_csv(ruta)
    elif extension in (".xlsx", ".xlsm"):
        encabezados, filas = _leer_xlsx(ruta)
    else:
        raise ArchivoTabularError(f"Extensión tabular no soportada: {extension}")
    return _filas_a_ajustes(encabezados, filas, origen=ruta.name)


def _leer_csv(ruta: Path):
    with open(ruta, "r", encoding="utf-8-sig", newline="") as archivo:
        muestra = archivo.read(4096)
        archivo.seek(0)
        try:
            dialecto = csv.Sniffer().sniff(muestra, delimiters=";,\t")
        except csv.Error:
            dialecto = csv.excel
            dialecto.delimiter = ";"
        lector = csv.reader(archivo, dialecto)
        filas = [fila for fila in lector if any(str(c).strip() for c in fila)]
    if not filas:
        raise ArchivoTabularError("El archivo CSV está vacío")
    return filas[0], filas[1:]


def _leer_xlsx(ruta: Path):
    libro = load_workbook(ruta, read_only=True, data_only=True)
    hoja = libro.active
    filas = [
        list(fila)
        for fila in hoja.iter_rows(values_only=True)
        if any(celda is not None and str(celda).strip() for celda in fila)
    ]
    libro.close()
    if not filas:
        raise ArchivoTabularError("El archivo Excel está vacío")
    return filas[0], filas[1:]


def _filas_a_ajustes(encabezados, filas, origen: str) -> list[AjusteInventario]:
    columnas = {}
    for indice, encabezado in enumerate(encabezados):
        nombre = _ALIAS_COLUMNAS.get(_normalizar_encabezado(encabezado))
        if nombre and nombre not in columnas:
            columnas[nombre] = indice

    faltantes = {"codigo", "cantidad"} - set(columnas)
    if faltantes:
        raise ArchivoTabularError(
            f"En {origen} faltan columnas obligatorias: {', '.join(sorted(faltantes))}. "
            f"Encabezados encontrados: {list(encabezados)}"
        )

    def celda(fila, nombre):
        indice = columnas.get(nombre)
        if indice is None or indice >= len(fila):
            return None
        valor = fila[indice]
        if valor is None:
            return None
        texto = str(valor).strip()
        return texto or None

    ajustes = []
    for numero_fila, fila in enumerate(filas, start=2):
        codigo = celda(fila, "codigo")
        cantidad = _a_decimal(celda(fila, "cantidad"))
        if not codigo or cantidad is None:
            raise ArchivoTabularError(
                f"En {origen}, fila {numero_fila}: 'codigo' y 'cantidad' son obligatorios"
            )
        tipo = (celda(fila, "tipo") or "ajuste").lower()
        if tipo not in TIPOS_MOVIMIENTO:
            raise ArchivoTabularError(
                f"En {origen}, fila {numero_fila}: tipo de movimiento inválido {tipo!r} "
                f"(use {', '.join(TIPOS_MOVIMIENTO)})"
            )
        fecha = celda(fila, "fecha")
        if fecha and " " in fecha:
            fecha = fecha.split(" ")[0]  # openpyxl entrega datetime como texto
        ajustes.append(
            AjusteInventario(
                codigo=codigo,
                descripcion=celda(fila, "descripcion") or "",
                tipo=tipo,
                cantidad=cantidad,
                costo_unitario=_a_decimal(celda(fila, "costo_unitario")),
                fecha=fecha,
            )
        )
    return ajustes
