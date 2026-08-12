# SCI — Sistema de Carga e Integración de documentos de TECNELEC

SCI automatiza el flujo de los documentos de la empresa hacia el ERP:
descarga los documentos electrónicos del portal de la DIAN, los interpreta,
calcula sus efectos en **inventarios**, **cartera (CxC)** y **cuentas por
pagar (CxP)**, y los entrega al ERP mediante conectores intercambiables.

```
DIAN (portal FE) ──┐
XML / ZIP DIAN ────┤                                   ┌── inventarios
CSV / Excel ───────┼─> documentos/entrada ─> [SCI] ────┼── cartera (CxC)   ──> ERP
                   │        (pipeline)      staging    └── cuentas por pagar
                   └───────────────────────  SQLite  ──> CSV de revisión
```

## Requisitos

- Python 3.11+
- `pip install -r requirements.txt`
- Solo para la descarga automática desde la DIAN:
  `pip install playwright && playwright install chromium`

## Puesta en marcha

```bash
pip install -r requirements.txt
python -m sci inicializar          # crea carpetas, config y base de datos
# edite config/config.yaml (NIT, conector ERP, rutas)
```

`config/config.yaml` está en `.gitignore`: los datos sensibles nunca se
suben al repositorio.

## Flujo de trabajo diario

### 1. Descargar los documentos de la DIAN

La primera vez (o cuando la sesión expire) se inicia sesión de forma
interactiva — la clave se digita **solo en el portal de la DIAN**, nunca se
guarda en archivos ni debe compartirse por chat/correo:

```bash
python -m sci dian iniciar-sesion
```

Se abre un navegador en `catalogo-vpfe.dian.gov.co`; ingrese como
**Empresa** con el NIT `890937525`, complete el enlace que la DIAN envía al
correo registrado en el RUT y presione Enter en la terminal. Las cookies de
la sesión quedan en `datos/dian_sesion.json` (gitignored).

Luego, las descargas son automáticas:

```bash
python -m sci dian descargar --desde 2026-08-01 --hasta 2026-08-12
# opciones: --tipo recibidos|enviados|ambos   --visible (muestra el navegador)
```

Los ZIP (XML + PDF) quedan en `documentos/entrada/`.

> **Nota (beta):** la DIAN cambia su portal con frecuencia. Los selectores
> del recorrido están concentrados en `sci/dian/descargador.py`
> (`SELECTORES`) para ajustarlos en un solo lugar; haga la primera descarga
> con `--visible` para verificar el recorrido.

También puede omitir este paso y dejar manualmente los XML/ZIP descargados
de la DIAN (o los CSV/Excel de inventario) en `documentos/entrada/`.

### 2. Procesar

```bash
python -m sci procesar
```

Por cada archivo de la carpeta de entrada:

| Formato | Contenido | Efecto |
|---|---|---|
| `.xml` / `.zip` | Factura electrónica, nota crédito o débito (UBL 2.1 DIAN) | Ver tabla siguiente |
| `.csv` / `.xlsx` | Ajustes de inventario (columnas: `codigo`, `cantidad`, y opcionales `tipo`, `descripcion`, `costo_unitario`, `fecha`) | Movimientos de inventario |

Con el NIT configurado, cada documento electrónico se clasifica
automáticamente:

| Documento | Inventario | Cartera (CxC) | CxP |
|---|---|---|---|
| Factura de venta (TECNELEC emite) | salida | + | — |
| Factura de compra (TECNELEC recibe) | entrada | — | + |
| Nota crédito de venta | entrada (devolución) | − | — |
| Nota crédito de compra | salida | — | − |
| Nota débito | — | + / − según corresponda | |

Todo queda en la base de staging (`datos/sci.db`, SQLite): documentos,
ítems, movimientos de inventario, partidas de cartera y CxP. Los archivos
procesados pasan a `documentos/procesados/`; los rechazados, a
`documentos/errores/` con un `.error.txt` que explica el motivo. Los
duplicados (mismo contenido o mismo número + NIT) se omiten, así que
reprocesar es seguro.

### 3. Entregar al ERP

El conector activo se elige en `config/config.yaml` (`erp.conector`):

- **`archivo`** (por defecto): genera `salida/erp/documentos_erp.csv` e
  `items_erp.csv`, listos para importar con las plantillas del ERP.
  Funciona con cualquier sistema y sirve para validar la integración.
- **`rest`**: envía cada documento como JSON a un API REST genérico
  (un endpoint configurable por tipo de documento).
- **`siigo`**: plantilla para el API de SIIGO Nube (autenticación
  implementada; requiere completar la parametrización de la cuenta:
  tipos de comprobante, impuestos, bodegas).

```bash
python -m sci probar-conexion   # verifica el conector activo
python -m sci enviar            # reintenta los documentos aún no enviados
python -m sci exportar          # CSV de revisión: cartera, CxP, inventario
python -m sci estado            # resumen de la base de staging
```

Para conectar otro ERP basta con implementar `ConectorERP`
(`sci/conectores/base.py`) y registrarlo en `sci/conectores/__init__.py`.

## Estructura del proyecto

```
sci/
  configuracion.py      carga de config/config.yaml
  basedatos.py          staging SQLite (documentos, inventario, cartera, cxp)
  clasificador.py       venta vs. compra según el NIT de la empresa
  parsers/
    factura_dian.py     XML UBL 2.1 (Invoice, CreditNote, DebitNote, AttachedDocument)
    tabular.py          CSV / Excel de ajustes de inventario
  negocio/              reglas de inventario, cartera y CxP
  conectores/           archivo | rest | siigo (+ interfaz para nuevos ERP)
  dian/descargador.py   descarga automática del portal DIAN (Playwright)
  procesador.py         pipeline de la carpeta de entrada
  envio.py              entrega al ERP con registro de intentos
  exportador.py         CSV de revisión
  cli.py                comandos `python -m sci ...`
ejemplos/               factura de venta, de compra y CSV de inventario de prueba
tests/                  pruebas automatizadas (pytest)
```

## Pruebas

```bash
pip install -r requirements-dev.txt
python -m pytest tests/
```

Puede probar el flujo completo sin credenciales copiando los ejemplos:

```bash
cp ejemplos/*.xml ejemplos/*.csv documentos/entrada/
python -m sci procesar && python -m sci estado
```

## Seguridad de credenciales

- La clave del portal DIAN se digita únicamente en el navegador durante
  `sci dian iniciar-sesion`; SCI solo conserva las cookies de sesión en
  `datos/dian_sesion.json` (gitignored). **No comparta la clave por chat,
  correo ni la escriba en archivos del proyecto.**
- Las credenciales de ERP van en `config/config.yaml` (gitignored) o en
  variables de entorno (`SCI_SIIGO_ACCESS_KEY`).

## Pendientes conocidos

- Ajustar los selectores del portal DIAN en la primera ejecución real
  (`sci/dian/descargador.py`).
- Completar la parametrización del conector del ERP definitivo (¿cuál ERP
  usa la empresa y tiene API o solo plantillas de importación?).
- Definir si la cartera/CxP deben cruzar pagos (recibos de caja y egresos)
  además de registrar las facturas.
