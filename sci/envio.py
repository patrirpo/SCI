"""Envío de los documentos aplicados hacia el ERP mediante el conector activo."""

from . import basedatos, conectores


def enviar_pendientes(config: dict, con) -> tuple[int, int]:
    """Envía al ERP los documentos en estado 'aplicado'.

    Devuelve (enviados, fallidos). Los que fallan permanecen en estado
    'aplicado' para reintentar en la siguiente ejecución.
    """
    conector = conectores.crear(config)
    pendientes = basedatos.documentos_por_estado(con, "aplicado")
    enviados = fallidos = 0
    for fila in pendientes:
        documento = dict(fila)
        items = [dict(item) for item in basedatos.items_de(con, fila["id"])]
        try:
            respuesta = conector.enviar_documento(documento, items)
        except Exception as exc:  # noqa: BLE001 - el motivo queda registrado
            respuesta = conectores.RespuestaEnvio(False, f"excepción del conector: {exc}")
        basedatos.registrar_envio(con, fila["id"], conector.nombre, respuesta.exito, respuesta.mensaje)
        if respuesta.exito:
            basedatos.marcar_estado(con, fila["id"], "enviado")
            enviados += 1
        else:
            fallidos += 1
    con.commit()
    return enviados, fallidos
