"""Exporta la base de staging a CSV de revisión (cartera, CxP, inventario, documentos)."""

import csv
import os

EXPORTACIONES = {
    "cartera_cxc.csv": "SELECT * FROM cartera ORDER BY fecha_emision, id",
    "cuentas_por_pagar.csv": "SELECT * FROM cxp ORDER BY fecha_emision, id",
    "movimientos_inventario.csv": "SELECT * FROM movimientos_inventario ORDER BY fecha, id",
    "documentos.csv": "SELECT * FROM documentos ORDER BY fecha, id",
}


def exportar(con, directorio_salida: str) -> list[str]:
    os.makedirs(directorio_salida, exist_ok=True)
    rutas = []
    for nombre, consulta in EXPORTACIONES.items():
        cursor = con.execute(consulta)
        columnas = [descripcion[0] for descripcion in cursor.description]
        ruta = os.path.join(directorio_salida, nombre)
        with open(ruta, "w", encoding="utf-8-sig", newline="") as archivo:
            escritor = csv.writer(archivo, delimiter=";")
            escritor.writerow(columnas)
            escritor.writerows(cursor)
        rutas.append(ruta)
    return rutas
