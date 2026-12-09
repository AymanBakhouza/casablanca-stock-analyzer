# Casablanca Stock Analyzer

[English](README.md) · Español

**CasaBourse** es un panel de datos financieros de siete empresas cotizadas en la Bolsa de
Casablanca. Muestra precios, rentabilidad y métricas de riesgo de 2024 en cuatro páginas:
resumen del mercado, análisis de una empresa, comparación de empresas y una watchlist. Es un
proyecto académico de portfolio: el pipeline de datos, la definición de las métricas, el
contrato de la API y los tests importan tanto como la interfaz.

> **Datos simulados de 2024.** Los nombres de las empresas son reales, pero todos los precios
> son generados: un paseo aleatorio con semilla fija (`fetch_data.py`) desde precios iniciales
> aproximados, sobre el calendario real de sesiones de 2024 de la bolsa. Los precios **no son
> cotizaciones reales** de la Bolsa de Casablanca, y nada en este proyecto es asesoramiento de
> inversión.

## Demo publicada

> **La demo publicada todavía es la versión antigua.** Hasta completar la publicación de la
> Fase 5.5 (primero cambiar el origen de GitHub Pages a GitHub Actions y después fusionar en
> `main`; ese push lanza el workflow que publica el sitio), la URL de abajo sirve la versión
> anterior de la rama `main`, no la descrita en este README.

https://aymanbakhouza.github.io/casablanca-stock-analyzer

Para ver la versión actual, ejecútala en local (ver [Puesta en marcha](#puesta-en-marcha)).

## Qué demuestra este proyecto

- **Un pipeline de datos con validación:** CSV generado → ingesta validada y transaccional →
  SQLite, comprobado con el calendario oficial de festivos de 2024 de la bolsa.
- **Métricas financieras documentadas:** cada cifra se calcula en un único módulo de Python
  (`backend/services/financial.py`), con fórmulas, convenciones y limitaciones por escrito.
- **Un contrato de API versionado:** el mismo JSON desde una API Flask local y desde
  instantáneas estáticas, así que el sitio publicado no necesita servidor.
- **Un frontend que solo muestra:** el JavaScript formatea y dibuja los valores de la API; no
  contiene fórmulas financieras.
- **Tests y CI/CD:** pytest para el backend y los datos, Node.js para los scripts reales del
  frontend, y un workflow de GitHub Actions que prueba, reconstruye los datos desde cero, monta
  el sitio y lo publica en GitHub Pages.

## Capturas de pantalla

Las capturas se añadirán en la fase de publicación. Hasta entonces, ejecuta el sitio en local.

<!-- SCREENSHOT market-desktop
     file: docs/images/market-desktop.png (1440 × 900)
     page: index.html, estado inicial, parte superior de la página
     alt: Página Mercado: tarjetas de medianas, barras de rentabilidad 2024 y gráfico de precios (datos simulados)
-->
<!-- SCREENSHOT stock-desktop
     file: docs/images/stock-desktop.png (1440 × 900)
     page: stock.html?ticker=IAM, vista de precio con SMA 20 y el tooltip del mejor día
     alt: Análisis de Maroc Telecom: grupos de indicadores y gráfico de precios (datos simulados)
-->
<!-- SCREENSHOT compare-desktop
     file: docs/images/compare-desktop.png (1440 × 900)
     page: compare.html?tickers=ATW,BCP,CIH,IAM, vista de rentabilidad
     alt: Comparación de cuatro empresas: gráfico de rentabilidad acumulada de precio (datos simulados)
-->
<!-- SCREENSHOT watchlist-desktop
     file: docs/images/watchlist-desktop.png (1440 × 900)
     page: watchlist.html con dos favoritas
     alt: Watchlist con dos empresas favoritas (datos simulados)
-->
<!-- SCREENSHOT market-mobile
     file: docs/images/market-mobile.png (390 × 844)
     page: index.html a 390 px, tarjetas y barras de rentabilidad
     alt: Página Mercado en un móvil (datos simulados)
-->

## Funcionalidades

La interfaz está en español; las etiquetas se citan tal como aparecen en las páginas. Todas
las páginas muestran el aviso de datos simulados, y las fechas se escriben con el día primero
(DD/MM/AAAA, o DD/MM en los ejes de los gráficos).

### Mercado (`index.html`)

- Tarjetas de resumen: la rentabilidad de precio mediana, la volatilidad anualizada mediana y
  el máximo drawdown mediano de las siete empresas, y la mejor y la peor rentabilidad de precio
  de 2024 (se nombran todas las empresas empatadas).
- Un gráfico de barras con la rentabilidad de precio 2024 de cada empresa.
- Un gráfico de precios de una empresa cada vez, elegida con chips.
- Una tabla ordenable de todas las empresas: sector, precio inicial y final, rentabilidad de
  precio 2024, volatilidad anualizada y máximo drawdown. El máximo drawdown se ordena por
  profundidad (ver [Métricas y metodología](#métricas-y-metodología)).

### Análisis (`stock.html`)

- Una empresa por página (`?ticker=IAM`), elegida en una lista.
- Grupos de indicadores: rentabilidad del periodo, riesgo, sesiones, y tendencia con medias
  móviles.
- La volatilidad y el máximo drawdown situados respecto a la mediana de las siete empresas.
- Dos vistas del gráfico, precio (MAD) y rentabilidad acumulada de precio (%), con botones
  para las SMA 20, 50 y 200 y marcadores en el mejor y el peor día.
- «Observaciones»: frases breves y objetivas construidas con los valores de la API, sin
  recomendaciones.
- La tabla de datos diarios.

### Comparar (`compare.html`)

- De dos a cuatro empresas, elegidas con chips. La selección se guarda en el enlace
  (`?tickers=IAM,ATW`), así que una comparación se puede compartir.
- Dos vistas del gráfico: rentabilidad acumulada de precio desde un punto de partida común
  (todas las líneas parten de 0 %), útil para empresas con precios muy distintos, y precio en
  MAD. Las líneas se distinguen por color y por la forma del marcador.
- Una tabla de métricas con una columna neutra para la mediana de las siete empresas.
- Gráficos de barras de rentabilidad de precio, volatilidad anualizada y máximo drawdown, y un
  breve resumen de la selección que tiene en cuenta los empates.

### Watchlist (`watchlist.html`)

- Una tarjeta por empresa con su sector, último cierre y rentabilidad de precio 2024, y un
  enlace a su análisis. Marca con una estrella las empresas que quieras seguir.
- Las favoritas se guardan solo en ese navegador (`localStorage`). Si el navegador no lo
  permite, se mantienen en memoria mientras la página siga abierta, y la página lo avisa.

## Métricas y metodología

Cada métrica se calcula en `backend/services/financial.py` a partir del **cierre** diario y la
sirve la API; el frontend solo la muestra. Fórmulas completas, casos límite y ejemplos
resueltos: [`docs/METHODOLOGY.md`](docs/METHODOLOGY.md) (en inglés).

| Métrica | Definición | Notas |
|---|---|---|
| Rentabilidad de precio | (último cierre − primer cierre) / primer cierre | Solo precio: no hay datos de dividendos, así que nunca se presenta como rentabilidad total. La interfaz dice «Rentabilidad (precio)» |
| Rentabilidad anualizada | (1 + R)^(252 / n) − 1, solo para un periodo completo de n ≥ 252 intervalos diarios | No disponible para 2024 (ver abajo) |
| Volatilidad anualizada | Desviación típica muestral (`ddof = 1`) de los rendimientos logarítmicos diarios × √252 | Necesita al menos 20 rendimientos diarios |
| Medias móviles | SMA 20, 50 y 200 del cierre, sin usar datos futuros | Vacías hasta completar la ventana: la SMA 200 solo existe en las últimas 47 sesiones de 2024 |
| Máximo drawdown | La mayor caída del cierre desde un máximo anterior, con las fechas del máximo y del mínimo | Negativo: −20 % es una caída más profunda que −10 % |
| Drawdown actual | El mismo cociente en el último día | 0 cuando el periodo termina en su cierre más alto |
| Estado de la tendencia | Último cierre comparado con la SMA 50 y la SMA 200 | Describe solo la posición actual; no es una previsión |
| Mejor y peor día, sesiones al alza | Mayor y menor rendimiento diario, y el porcentaje de días positivos | Con fechas |
| Medianas entre empresas | Mediana de la rentabilidad de precio, la volatilidad y el máximo drawdown de las siete empresas | Se usan en Mercado, Análisis y Comparar |

**Rentabilidad anualizada: por qué no se muestra.** 2024 tiene 246 sesiones, así que cada
empresa tiene 245 intervalos diarios, menos que los 252 de un año completo. Extrapolar una
parte del año a un año completo exagera el resultado, así que la API devuelve `null` con un
motivo (`period_under_one_year`), y las páginas muestran ese motivo en lugar de una cifra.

**Volatilidad.** Usa rendimientos logarítmicos diarios, que se suman a lo largo del tiempo.
Anualizar con √252 supone rendimientos independientes e idénticamente distribuidos y sigue la
convención habitual de 252 sesiones al año. La bolsa tuvo en realidad 246 sesiones en 2024;
usar 246 reduciría cada volatilidad por un factor de aproximadamente 0,988.

**Profundidad del drawdown.** Los drawdowns son negativos, así que las comparaciones usan la
profundidad |D|: un drawdown es más profundo que otro cuando su |D| es mayor. La tabla de
Mercado ordena por profundidad, y la página de análisis indica si el drawdown de una empresa
es más o menos profundo que la mediana.

**Sin ratio de Sharpe.** El ratio de Sharpe necesita un tipo libre de riesgo para el dírham
marroquí (por ejemplo, el rendimiento de las letras del Tesoro de 2024), que este proyecto no
tiene. Usar 0 % sobrestimaría la rentabilidad ajustada al riesgo, así que se omite hasta
disponer de una serie con fuente.

**Las medianas son una posición, no una calificación.** Estar por encima o por debajo de la
mediana sitúa a una empresa solo entre siete empresas simuladas. No es una calificación de
riesgo ni una recomendación.

## Datos

| Ticker | Empresa | Sector |
|---|---|---|
| ATW | Attijariwafa Bank | Banca |
| BCP | Banque Centrale Populaire | Banca |
| CIH | CIH Bank | Banca |
| IAM | Maroc Telecom | Telecomunicaciones |
| LBV | Label Vie | Distribución |
| MNG | Managem | Minería |
| TQM | Taqa Morocco | Energía |

- **Periodo:** del 02/01/2024 al 31/12/2024, 246 sesiones.
- **Calendario:** días laborables menos los festivos de la bolsa publicados por la Bourse de
  Casablanca (aviso AV-2024-035), guardados en `data/calendar/`.
- **Generación:** cada día abre en el cierre anterior y varía con un rendimiento aleatorio de
  distribución normal (desviación típica 1,2 %), con semilla fija, así que los datos son
  reproducibles. También se generan el máximo, el mínimo y el volumen. Detalles:
  [`docs/DATA_PIPELINE.md`](docs/DATA_PIPELINE.md) (en inglés).
- La API marca los datos como sintéticos, y todas las páginas lo indican.

## Arquitectura

```mermaid
flowchart LR
  cal["Calendario de festivos de la bolsa"] --> gen["fetch_data.py: generador con semilla fija"]
  gen --> csv["data/stocks.csv (solo entrada)"]
  csv --> ingest["scripts/db.py: validación e ingesta"]
  ingest --> db[("SQLite: backend/casabourse.db")]
  db --> fin["repository.py y services/financial.py"]
  fin --> flask["Flask /api/v1 (solo desarrollo local)"]
  fin --> export["scripts/export_static_api.py"]
  export --> json["data/api/v1/*.json"]
  json --> fe["HTML, CSS, JavaScript, Chart.js"]
  flask -.->|"opcional, local"| fe
  fe --> build["scripts/build_site.py (CI)"]
  build --> pages["GitHub Pages: 29 ficheros estáticos"]
```

- **Sitio publicado (estático):** las páginas leen las instantáneas JSON de `data/api/v1/` a
  través de `js/api.js`. GitHub Pages solo sirve ficheros estáticos; no hay servidor.
- **Desarrollo local (Flask):** `backend/app.py` sirve el mismo contrato en `/api/v1`, desde
  la misma base SQLite y con el mismo código de cálculo. Nunca se despliega.
- **Una sola fuente para cada cifra:** Flask y la exportación estática usan
  `backend/services/financial.py`, y una comprobación falla si las instantáneas no están al día.

## Tecnologías

| Capa | Tecnología |
|---|---|
| Frontend | HTML5, CSS3, JavaScript (sin framework), Chart.js 4.6.3 |
| Backend (local) | Python 3.11, Flask, flask-cors |
| Datos | SQLite, pandas, numpy |
| Tests | pytest, Node.js 24 para los scripts del frontend |
| CI y alojamiento | GitHub Actions, GitHub Pages |

## Puesta en marcha

### Requisitos

| Herramienta | Versión | Notas |
|---|---|---|
| Python | **3.11** | La versión que prueba CI. numpy 2.4 exige 3.11 o superior; otras versiones no se prueban. |
| Node.js | **24** | Solo para las pruebas del frontend. En local es opcional (sin Node esas pruebas se omiten); en CI es obligatorio. |

### Instalación

```bash
git clone https://github.com/AymanBakhouza/casablanca-stock-analyzer.git
cd casablanca-stock-analyzer
python3.11 -m venv venv && source venv/bin/activate
python -m pip install -r requirements-dev.txt -c constraints.txt
```

`requirements*.txt` dicen *qué* se instala; `constraints.txt` fija la versión exacta de cada
paquete, también de las dependencias indirectas, para que local y CI usen el mismo entorno.

### Servir el sitio estático

El frontend no necesita servidor de aplicación: lee las instantáneas JSON de `data/api/v1/`.
Sírvelo desde la raíz del proyecto (abrir los `.html` con `file://` no funciona):

```bash
python3 -m http.server 8000   # http://localhost:8000
```

### API Flask local

> **Flask es solo para desarrollo local.** La web publicada no lo usa: lee las instantáneas
> estáticas. El servidor escucha solo en `127.0.0.1` y el modo debug está desactivado por defecto.

```bash
cd backend
python3 app.py                    # http://127.0.0.1:5000
```

#### Variables de entorno

| Variable | Por defecto | Uso |
|---|---|---|
| `CASABOURSE_DB` | `backend/casabourse.db` | Fichero SQLite que lee la aplicación (lo usan tests y herramientas). |
| `FLASK_DEBUG` | desactivado | `1`, `true`, `yes` u `on` activan el depurador y la recarga automática. Nunca fuera de tu equipo. |
| `PORT` | `5000` | Puerto de `python3 app.py` (1–65535). El host es siempre `127.0.0.1`. |
| `CASABOURSE_CORS_ORIGINS` | `http://localhost:8000,http://127.0.0.1:8000` | Orígenes, separados por comas, que pueden llamar a `/api/*` desde un navegador. |

`CASABOURSE_CORS_ORIGINS` solo admite orígenes exactos (`esquema://host[:puerto]`, http o
https). Se rechazan comodines (`*`), rutas, credenciales, `?`/`#`, IPv6 literales y puertos
inválidos, y Flask no arranca con un valor inválido. CORS solo se aplica a `/api/*`.

```bash
PORT=5050 CASABOURSE_CORS_ORIGINS=http://localhost:3000 python3 app.py
```

### Usar la API Flask desde el frontend

Flask no sirve las páginas HTML. Arranca Flask y el servidor estático, y añade temporalmente
esta línea, antes de `<script src="js/api.js">`, en la página que quieras probar:

```html
<script>window.CASABOURSE_API = 'http://127.0.0.1:5000/api/v1';</script>
```

No subas ese cambio: en GitHub Pages no hay servidor Flask. El navegador solo puede llamar a
Flask desde un origen permitido; por defecto son justo los del servidor estático de arriba.
Para otro puerto u origen, usa `CASABOURSE_CORS_ORIGINS`.

## Pipeline de datos

`data/stocks.csv` es solo la entrada. La aplicación lee SQLite (`backend/casabourse.db`).

```bash
python3 fetch_data.py                          # regenerar los datos simulados (semilla fija)
python3 scripts/db.py init                     # migrar el esquema e importar el CSV (validado, en una transacción)
python3 scripts/db.py status                   # versión del esquema y número de filas
python3 scripts/export_static_api.py           # regenerar data/api/v1/ desde SQLite
python3 scripts/export_static_api.py --check   # comprobar que las instantáneas están al día
```

Detalles: [`docs/DATA_PIPELINE.md`](docs/DATA_PIPELINE.md).

## Tests y validación de datos

```bash
python -m pytest                                             # suite completa
CASABOURSE_REQUIRE_NODE=1 python -m pytest                   # como en CI: las pruebas del frontend fallan en lugar de omitirse
python3 scripts/validate_data.py --db backend/casabourse.db  # informe de calidad de los datos (solo lectura)
python3 scripts/build_site.py --out ../site-check            # montar y verificar el sitio de Pages
```

- **Backend y datos:** las fórmulas financieras con ejemplos resueltos, el contrato de la API,
  la ingesta, el calendario y las instantáneas estáticas.
- **Frontend:** los scripts reales de las páginas se ejecutan en Node con las instantáneas
  reales, y comprueban que cada cifra mostrada es el valor de la API, además de los estados
  vacío, de error y de teclado.
- **Documentación:** los dos README también se prueban: los dos idiomas deben mantener las
  mismas secciones, comandos y enlaces, y los datos que citan (versiones, valores por defecto,
  sesiones, empresas, ficheros publicados) se leen de su fuente.

Sin Node, las pruebas del frontend se **omiten** en local; con `CASABOURSE_REQUIRE_NODE=1` (así
se ejecuta CI) **fallan** en lugar de omitirse. `--out` debe ser una carpeta nueva o vacía fuera
del repositorio.

## Despliegue

Un único workflow de GitHub Actions (`.github/workflows/ci.yml`) prueba y publica:

1. **`test`**: en cada push, pull request o ejecución manual: la suite de tests con Node
   obligatorio, la comprobación de las instantáneas, la validación de datos y la reconstrucción
   completa desde cero.
2. **`build-site`**: monta el sitio solo con los ficheros del frontend y lo verifica.
3. **`deploy`**: solo en un push o una ejecución manual sobre `main`, y solo si los dos
   trabajos anteriores terminan bien. Es el único trabajo con permisos de escritura (Pages).

**Qué se publica en Pages:** las 4 páginas `.html`, `css/`, `js/` y `data/api/v1/`: 29 ficheros
en total. Nada más: ni `backend/` (incluida la base de datos), ni `data/stocks.csv`, ni
`scripts/`, `tests/`, `docs/` o estos README. *No publicado* no significa *privado*: el
repositorio es público y todos sus ficheros se pueden ver en GitHub; simplemente no forman
parte del sitio web.

- Los cambios de otras ramas no aparecen hasta fusionarlos en `main`.
- CI no regenera las instantáneas, pero **falla** si no están al día.
- Chart.js se carga desde jsDelivr, fijado a la versión 4.6.3 con hash de integridad (SRI).
  Sin acceso a jsDelivr, los gráficos no se muestran; el resto de la página sí.
- Pages guarda los ficheros en caché unos minutos. Justo después de publicar, un navegador
  puede mezclar HTML antiguo con JavaScript nuevo; recargar la página lo corrige.

Lista de comprobación de la publicación, actualización de dependencias y acciones fijadas por
SHA: [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md).

## API

Contrato v1 (esquema 1.3), el mismo desde Flask y desde los ficheros estáticos. Contrato
completo: [`docs/API_CONTRACT.md`](docs/API_CONTRACT.md).

| Endpoint (Flask, local) | Instantánea estática (publicada) |
|---|---|
| `GET /api/v1/meta` | `data/api/v1/meta.json` |
| `GET /api/v1/companies` | `data/api/v1/companies.json` |
| `GET /api/v1/prices/<TICKER>` | `data/api/v1/prices/<TICKER>.json` |
| `GET /api/v1/metrics/<TICKER>` | `data/api/v1/metrics/<TICKER>.json` |
| `GET /api/v1/summary` | `data/api/v1/summary.json` |

Los errores de Flask en `/api/v1` son JSON: `{"error": {"code": "TICKER_NOT_FOUND", "message": "..."}}`.
Los endpoints legacy `GET /api/stocks`, `GET /api/stock/<ticker>` y `GET /api/analysis/<ticker>`
están obsoletos y se mantienen temporalmente por compatibilidad; ver *Legacy endpoints* en el contrato.

## Estructura del proyecto

```
casablanca-stock-analyzer/
├── .github/workflows/ci.yml   # CI (tests y comprobaciones de datos) y despliegue en GitHub Pages
├── index.html / stock.html / compare.html / watchlist.html
├── css/
│   ├── style.css       # sistema de diseño y estilos compartidos
│   └── stock.css       # página de análisis
├── js/
│   ├── api.js          # acceso a datos (contrato API v1)
│   ├── common.js       # presentación compartida (formatos, colores, tema de gráficos)
│   ├── main.js         # Mercado
│   ├── stock.js        # Análisis
│   ├── compare.js      # Comparar
│   └── watchlist.js    # Watchlist
├── data/
│   ├── stocks.csv      # datos simulados (entrada de la ingesta)
│   ├── calendar/       # calendario de festivos de la bolsa
│   └── api/v1/         # instantáneas JSON estáticas
├── backend/
│   ├── app.py          # Flask: API v1 y endpoints legacy
│   ├── paths.py / database.py / ingest.py / repository.py / market_calendar.py
│   ├── services/financial.py   # cálculos financieros (única fuente)
│   ├── models/contract.py
│   ├── routes/api_v1.py
│   └── casabourse.db   # fuente de datos de la aplicación (esquema v2)
├── scripts/
│   ├── db.py           # migraciones e ingesta
│   ├── export_static_api.py
│   ├── build_site.py   # monta y verifica el sitio de GitHub Pages
│   └── validate_data.py
├── tests/
├── docs/               # contrato API, pipeline de datos, metodología, despliegue, referencia inicial
├── fetch_data.py       # genera los datos simulados
├── requirements.txt / requirements-dev.txt
├── constraints.txt     # versiones exactas de todas las dependencias
├── pytest.ini
├── README.md           # inglés
└── README.es.md        # español
```

## Limitaciones

- **Precios simulados:** nombres reales de empresas con precios generados. No permiten sacar
  ninguna conclusión sobre las empresas reales ni sobre el mercado real.
- **Un solo año:** todas las métricas cubren 2024, así que la rentabilidad anualizada no está
  disponible y los drawdowns dependen de ese periodo.
- **Solo rentabilidad de precio:** no se tienen en cuenta dividendos, comisiones, impuestos ni
  liquidez.
- **Supuestos estadísticos:** la volatilidad supone rendimientos independientes y la convención
  de 252 sesiones.
- **Librería externa:** los gráficos necesitan el CDN de jsDelivr.
- **Demo publicada:** sirve la versión antigua hasta la Fase 5.5.
- **No es asesoramiento de inversión:** las observaciones y comparaciones describen solo datos
  simulados.

## Hoja de ruta

- **Fase 5.5:** cambiar el origen de Pages a GitHub Actions y fusionar en `main`, para que la
  demo publicada sirva esta versión.
- **Publicación:** control de calidad final y capturas de pantalla.
- **Posible trabajo futuro:** una fuente con licencia de precios reales, datos de dividendos
  para la rentabilidad total, y un tipo libre de riesgo con fuente para el ratio de Sharpe.

## Documentación

| Documento | Contenido |
|---|---|
| [`docs/METHODOLOGY.md`](docs/METHODOLOGY.md) | Fórmulas, convenciones, datos que faltan y limitaciones de cada métrica |
| [`docs/DATA_PIPELINE.md`](docs/DATA_PIPELINE.md) | Generación de datos, calendario de festivos, esquema de la base de datos, migraciones e ingesta |
| [`docs/API_CONTRACT.md`](docs/API_CONTRACT.md) | API v1 y endpoints legacy |
| [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) | CI, qué se publica, lista de comprobación de la publicación y mantenimiento |
| [`docs/BASELINE.md`](docs/BASELINE.md) | Referencia de la Fase 0 del proyecto original (histórica) |

Los documentos de `docs/` están en inglés.

## Autor

**Ayman Bakhouza**\
Ciclo Formativo Superior en Desarrollo de Aplicaciones Web (DAW)\
ITP Granada · 2026
