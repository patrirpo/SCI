"""Descargador de documentos electrónicos del portal DIAN (catalogo-vpfe.dian.gov.co).

Cómo funciona
=============
El portal de facturación electrónica de la DIAN exige un inicio de sesión
que incluye un enlace/token enviado al correo registrado en el RUT, por lo
que la primera autenticación es interactiva:

1. `sci dian iniciar-sesion` abre un navegador visible ya posicionado en el
   portal. Usted inicia sesión como lo hace normalmente (NIT de la empresa
   890937525, su usuario y su clave; NUNCA escriba la clave en archivos del
   proyecto). Al terminar presiona Enter en la terminal y la sesión
   (cookies) queda guardada en `datos/dian_sesion.json`.

2. `sci dian descargar --desde 2026-08-01 --hasta 2026-08-12` reutiliza esa
   sesión para navegar a "Documentos recibidos" y "Documentos enviados",
   filtrar por fechas y descargar el ZIP (XML + PDF) de cada documento en
   la carpeta de entrada del pipeline (`rutas.entrada`). Después basta con
   ejecutar `sci procesar`.

Cuando la sesión expira, el comando lo indica y se repite el paso 1.

NOTA (beta): la DIAN cambia su portal con cierta frecuencia. Los selectores
CSS usados para ubicar los filtros y botones están concentrados en
`SELECTORES` para poder ajustarlos en un solo lugar; la primera ejecución
conviene hacerla con `--visible` para verificar el recorrido.

Requiere Playwright:  pip install playwright  &&  playwright install chromium
"""

import time
from pathlib import Path

from ..configuracion import valor

URL_LOGIN = "/User/Login"

RUTAS_TIPO = {
    "recibidos": "/Document/Received",
    "enviados": "/Document/Sent",
}

# Cada entrada es una lista de selectores candidatos: se usa el primero que exista.
SELECTORES = {
    "fecha_desde": ["#StartDate", "#DateStartRecepcion", "input[name='StartDate']", "#fechaInicio"],
    "fecha_hasta": ["#EndDate", "#DateEndRecepcion", "input[name='EndDate']", "#fechaFin"],
    "buscar_boton": ["#btnSearch", "button:has-text('Buscar')", "input[value='Buscar']"],
    "enlaces_descarga": ["a[href*='DownloadZipFiles']", "a:has-text('Descargar')"],
    "paginador_siguiente": [".paginate_button.next:not(.disabled)", "a:has-text('Siguiente')"],
}


class PlaywrightNoInstaladoError(Exception):
    pass


class SesionExpiradaError(Exception):
    pass


def _playwright():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise PlaywrightNoInstaladoError(
            "La descarga DIAN requiere Playwright. Instálelo con:\n"
            "  pip install playwright\n"
            "  playwright install chromium"
        ) from exc
    return sync_playwright


def _primero_visible(pagina, candidatos: list[str]):
    for selector in candidatos:
        localizador = pagina.locator(selector)
        try:
            if localizador.count() > 0:
                return localizador.first
        except Exception:  # noqa: BLE001 - selector inválido para esta página
            continue
    return None


class DescargadorDIAN:
    def __init__(self, config: dict):
        self.config = config
        self.base_url = (valor(config, "dian.url_portal", "https://catalogo-vpfe.dian.gov.co") or "").rstrip("/")
        self.ruta_estado = Path(valor(config, "dian.estado_sesion", "datos/dian_sesion.json"))
        self.dir_entrada = Path(valor(config, "rutas.entrada", "documentos/entrada"))
        self.espera_ms = int(valor(config, "dian.espera_ms", 1500))

    # ------------------------------------------------------------------ sesión
    def iniciar_sesion_interactiva(self) -> None:
        """Abre el navegador para que el usuario inicie sesión y guarda las cookies."""
        sync_playwright = _playwright()
        nit = valor(self.config, "dian.nit", "") or valor(self.config, "empresa.nit", "")
        with sync_playwright() as p:
            navegador = p.chromium.launch(headless=False)
            contexto = navegador.new_context()
            pagina = contexto.new_page()
            pagina.goto(self.base_url + URL_LOGIN, wait_until="domcontentloaded")
            print()
            print("Se abrió el portal de la DIAN en el navegador.")
            if nit:
                print(f"Inicie sesión con la opción 'Empresa' usando el NIT {nit}.")
            print("Complete el proceso (incluido el enlace que la DIAN envía al correo)")
            print("hasta ver el panel de documentos. La clave se digita SOLO en el portal.")
            input("Cuando haya ingresado, presione Enter aquí para guardar la sesión... ")
            self.ruta_estado.parent.mkdir(parents=True, exist_ok=True)
            contexto.storage_state(path=str(self.ruta_estado))
            navegador.close()
        print(f"Sesión guardada en {self.ruta_estado}")

    # --------------------------------------------------------------- descargas
    def descargar(
        self,
        desde: str,
        hasta: str,
        tipos: tuple[str, ...] = ("recibidos", "enviados"),
        visible: bool = False,
    ) -> list[Path]:
        """Descarga los ZIP de los documentos del rango de fechas a `rutas.entrada`."""
        if not self.ruta_estado.exists():
            raise SesionExpiradaError(
                "No hay sesión DIAN guardada. Ejecute primero: sci dian iniciar-sesion"
            )
        sync_playwright = _playwright()
        self.dir_entrada.mkdir(parents=True, exist_ok=True)
        descargados: list[Path] = []

        with sync_playwright() as p:
            navegador = p.chromium.launch(headless=not visible)
            contexto = navegador.new_context(
                storage_state=str(self.ruta_estado), accept_downloads=True
            )
            pagina = contexto.new_page()
            try:
                for tipo in tipos:
                    ruta = RUTAS_TIPO.get(tipo)
                    if ruta is None:
                        raise ValueError(f"Tipo de descarga desconocido: {tipo!r}")
                    descargados.extend(self._descargar_tipo(pagina, ruta, tipo, desde, hasta))
            finally:
                navegador.close()
        return descargados

    def _descargar_tipo(self, pagina, ruta: str, tipo: str, desde: str, hasta: str) -> list[Path]:
        pagina.goto(self.base_url + ruta, wait_until="domcontentloaded")
        if URL_LOGIN.lower() in pagina.url.lower():
            raise SesionExpiradaError(
                "La sesión DIAN expiró. Ejecute de nuevo: sci dian iniciar-sesion"
            )

        campo_desde = _primero_visible(pagina, SELECTORES["fecha_desde"])
        campo_hasta = _primero_visible(pagina, SELECTORES["fecha_hasta"])
        if campo_desde and campo_hasta:
            campo_desde.fill(desde)
            campo_hasta.fill(hasta)
            boton = _primero_visible(pagina, SELECTORES["buscar_boton"])
            if boton:
                boton.click()
                pagina.wait_for_load_state("networkidle")
        else:
            print(
                f"Aviso: no se encontraron los filtros de fecha en {tipo}; "
                "se descargará la página tal como aparece. Ajuste SELECTORES si es necesario."
            )

        descargados: list[Path] = []
        while True:
            time.sleep(self.espera_ms / 1000)
            enlaces = _primero_visible(pagina, SELECTORES["enlaces_descarga"])
            if enlaces is None:
                print(f"Sin documentos para descargar en '{tipo}' con el filtro dado.")
                break
            cantidad = pagina.locator(SELECTORES["enlaces_descarga"][0]).count() or enlaces.count()
            for indice in range(cantidad):
                enlace = pagina.locator(SELECTORES["enlaces_descarga"][0]).nth(indice)
                try:
                    with pagina.expect_download() as info:
                        enlace.click()
                    descarga = info.value
                    destino = self.dir_entrada / descarga.suggested_filename
                    contador = 1
                    while destino.exists():
                        destino = self.dir_entrada / (
                            f"{destino.stem}_{contador}{destino.suffix}"
                        )
                        contador += 1
                    descarga.save_as(str(destino))
                    descargados.append(destino)
                    print(f"  descargado: {destino.name}")
                except Exception as exc:  # noqa: BLE001 - continúa con el siguiente
                    print(f"  error descargando el documento {indice + 1} de {tipo}: {exc}")

            siguiente = _primero_visible(pagina, SELECTORES["paginador_siguiente"])
            if siguiente is None:
                break
            siguiente.click()
            pagina.wait_for_load_state("networkidle")
        return descargados
