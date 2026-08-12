"""Base de datos de staging (SQLite).

Aquí se registra todo documento procesado y los asientos derivados
(movimientos de inventario, cartera y cuentas por pagar) antes de
enviarse al ERP. Los valores monetarios se guardan como TEXT para no
perder precisión decimal.
"""

import os
import sqlite3
from decimal import Decimal

ESQUEMA = """
CREATE TABLE IF NOT EXISTS documentos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tipo TEXT NOT NULL,
    numero TEXT,
    cufe TEXT,
    fecha TEXT,
    fecha_vencimiento TEXT,
    nit_tercero TEXT,
    nombre_tercero TEXT,
    moneda TEXT DEFAULT 'COP',
    subtotal TEXT,
    impuestos TEXT,
    total TEXT,
    estado TEXT NOT NULL DEFAULT 'pendiente',
    detalle_error TEXT,
    archivo_origen TEXT,
    hash_contenido TEXT,
    creado_en TEXT DEFAULT (datetime('now')),
    UNIQUE (tipo, numero, nit_tercero)
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_documentos_hash
    ON documentos (hash_contenido);

CREATE TABLE IF NOT EXISTS documento_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    documento_id INTEGER NOT NULL REFERENCES documentos (id),
    codigo TEXT,
    descripcion TEXT,
    cantidad TEXT,
    precio_unitario TEXT,
    total TEXT
);

CREATE TABLE IF NOT EXISTS movimientos_inventario (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    documento_id INTEGER NOT NULL REFERENCES documentos (id),
    fecha TEXT,
    codigo TEXT,
    descripcion TEXT,
    tipo TEXT NOT NULL, -- entrada | salida | ajuste
    cantidad TEXT,
    costo_unitario TEXT
);

CREATE TABLE IF NOT EXISTS cartera (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    documento_id INTEGER NOT NULL REFERENCES documentos (id),
    numero_factura TEXT,
    nit_cliente TEXT,
    nombre_cliente TEXT,
    fecha_emision TEXT,
    fecha_vencimiento TEXT,
    valor TEXT,
    saldo TEXT,
    estado TEXT NOT NULL DEFAULT 'abierta'
);

CREATE TABLE IF NOT EXISTS cxp (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    documento_id INTEGER NOT NULL REFERENCES documentos (id),
    numero_factura TEXT,
    nit_proveedor TEXT,
    nombre_proveedor TEXT,
    fecha_emision TEXT,
    fecha_vencimiento TEXT,
    valor TEXT,
    saldo TEXT,
    estado TEXT NOT NULL DEFAULT 'abierta'
);

CREATE TABLE IF NOT EXISTS envios_erp (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    documento_id INTEGER NOT NULL REFERENCES documentos (id),
    conector TEXT,
    exito INTEGER NOT NULL,
    mensaje TEXT,
    fecha TEXT DEFAULT (datetime('now'))
);
"""


def conectar(ruta: str) -> sqlite3.Connection:
    directorio = os.path.dirname(ruta)
    if directorio:
        os.makedirs(directorio, exist_ok=True)
    conexion = sqlite3.connect(ruta)
    conexion.row_factory = sqlite3.Row
    conexion.executescript(ESQUEMA)
    return conexion


def _texto(valor) -> str | None:
    if valor is None:
        return None
    return str(valor)


def existe_hash(con: sqlite3.Connection, hash_contenido: str) -> bool:
    fila = con.execute(
        "SELECT 1 FROM documentos WHERE hash_contenido = ?", (hash_contenido,)
    ).fetchone()
    return fila is not None


def existe_documento(con: sqlite3.Connection, tipo: str, numero, nit_tercero) -> bool:
    fila = con.execute(
        "SELECT 1 FROM documentos WHERE tipo = ? AND numero IS ? AND nit_tercero IS ?",
        (tipo, _texto(numero), _texto(nit_tercero)),
    ).fetchone()
    return fila is not None


def insertar_documento(
    con: sqlite3.Connection,
    *,
    tipo: str,
    numero=None,
    cufe=None,
    fecha=None,
    fecha_vencimiento=None,
    nit_tercero=None,
    nombre_tercero=None,
    moneda="COP",
    subtotal=None,
    impuestos=None,
    total=None,
    archivo_origen=None,
    hash_contenido=None,
) -> int:
    cursor = con.execute(
        """
        INSERT INTO documentos (
            tipo, numero, cufe, fecha, fecha_vencimiento, nit_tercero,
            nombre_tercero, moneda, subtotal, impuestos, total,
            archivo_origen, hash_contenido
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            tipo,
            _texto(numero),
            _texto(cufe),
            _texto(fecha),
            _texto(fecha_vencimiento),
            _texto(nit_tercero),
            nombre_tercero,
            moneda or "COP",
            _texto(subtotal),
            _texto(impuestos),
            _texto(total),
            archivo_origen,
            hash_contenido,
        ),
    )
    return cursor.lastrowid


def insertar_item(con, documento_id: int, *, codigo, descripcion, cantidad, precio_unitario, total):
    con.execute(
        """
        INSERT INTO documento_items (documento_id, codigo, descripcion, cantidad, precio_unitario, total)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (documento_id, codigo, descripcion, _texto(cantidad), _texto(precio_unitario), _texto(total)),
    )


def insertar_movimiento(con, documento_id: int, *, fecha, codigo, descripcion, tipo, cantidad, costo_unitario):
    con.execute(
        """
        INSERT INTO movimientos_inventario (documento_id, fecha, codigo, descripcion, tipo, cantidad, costo_unitario)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (documento_id, _texto(fecha), codigo, descripcion, tipo, _texto(cantidad), _texto(costo_unitario)),
    )


def insertar_cartera(con, documento_id: int, *, numero_factura, nit_cliente, nombre_cliente,
                     fecha_emision, fecha_vencimiento, valor, saldo):
    con.execute(
        """
        INSERT INTO cartera (documento_id, numero_factura, nit_cliente, nombre_cliente,
                             fecha_emision, fecha_vencimiento, valor, saldo)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (documento_id, numero_factura, _texto(nit_cliente), nombre_cliente,
         _texto(fecha_emision), _texto(fecha_vencimiento), _texto(valor), _texto(saldo)),
    )


def insertar_cxp(con, documento_id: int, *, numero_factura, nit_proveedor, nombre_proveedor,
                 fecha_emision, fecha_vencimiento, valor, saldo):
    con.execute(
        """
        INSERT INTO cxp (documento_id, numero_factura, nit_proveedor, nombre_proveedor,
                         fecha_emision, fecha_vencimiento, valor, saldo)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (documento_id, numero_factura, _texto(nit_proveedor), nombre_proveedor,
         _texto(fecha_emision), _texto(fecha_vencimiento), _texto(valor), _texto(saldo)),
    )


def marcar_estado(con, documento_id: int, estado: str, detalle: str | None = None):
    con.execute(
        "UPDATE documentos SET estado = ?, detalle_error = ? WHERE id = ?",
        (estado, detalle, documento_id),
    )


def documentos_por_estado(con, estado: str) -> list[sqlite3.Row]:
    return con.execute(
        "SELECT * FROM documentos WHERE estado = ? ORDER BY id", (estado,)
    ).fetchall()


def items_de(con, documento_id: int) -> list[sqlite3.Row]:
    return con.execute(
        "SELECT * FROM documento_items WHERE documento_id = ? ORDER BY id", (documento_id,)
    ).fetchall()


def registrar_envio(con, documento_id: int, conector: str, exito: bool, mensaje: str):
    con.execute(
        "INSERT INTO envios_erp (documento_id, conector, exito, mensaje) VALUES (?, ?, ?, ?)",
        (documento_id, conector, 1 if exito else 0, mensaje),
    )


def _suma_decimal(con, consulta: str) -> Decimal:
    total = Decimal("0")
    for fila in con.execute(consulta):
        if fila[0] is not None:
            total += Decimal(str(fila[0]))
    return total


def resumen(con) -> dict:
    """Resumen general para el comando `sci estado`."""
    por_estado = {
        fila["estado"]: fila["cantidad"]
        for fila in con.execute(
            "SELECT estado, COUNT(*) AS cantidad FROM documentos GROUP BY estado"
        )
    }
    por_tipo = {
        fila["tipo"]: fila["cantidad"]
        for fila in con.execute(
            "SELECT tipo, COUNT(*) AS cantidad FROM documentos GROUP BY tipo"
        )
    }
    return {
        "documentos_por_estado": por_estado,
        "documentos_por_tipo": por_tipo,
        "movimientos_inventario": con.execute(
            "SELECT COUNT(*) FROM movimientos_inventario"
        ).fetchone()[0],
        "saldo_cartera": _suma_decimal(con, "SELECT saldo FROM cartera WHERE estado = 'abierta'"),
        "saldo_cxp": _suma_decimal(con, "SELECT saldo FROM cxp WHERE estado = 'abierta'"),
    }
