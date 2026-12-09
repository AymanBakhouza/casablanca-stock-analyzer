# 📊 Casablanca Stock Analyzer

🌐 **Live Demo:** https://aymanbakhouza.github.io/casablanca-stock-analyzer

> ℹ️ **La demo publicada todavía es la versión antigua.** Hasta completar la publicación
> (Fase 5.5: primero cambiar el origen de GitHub Pages a GitHub Actions y después fusionar en
> `main`; ese push lanza el workflow que publica el sitio), esa URL sirve la versión anterior
> de la rama `main`, no la descrita en este README.

Una aplicación web para analizar y visualizar datos de las principales empresas de la **Bolsa de Casablanca (CSE)** con análisis técnico básico.

> ⚠️ **Datos simulados.** Proyecto académico: los precios se generan artificialmente
> (`fetch_data.py`, paseo aleatorio con semilla fija) y **no son cotizaciones reales** de la
> Bolsa de Casablanca. Sirven solo para demostrar la aplicación; no constituyen asesoramiento financiero.

## ✨ Características

- 📈 Gráficos interactivos de precios (año 2024, datos simulados)
- 📊 Métricas de riesgo y rentabilidad calculadas en el backend: rentabilidad de precio,
  volatilidad anualizada, medias móviles 20/50/200, máx. drawdown y tendencia
  (metodología: [`docs/METHODOLOGY.md`](docs/METHODOLOGY.md))
- 🔄 Comparador de 2 a 4 empresas: rentabilidad acumulada (%) desde un punto de partida común,
  o precio (MAD), con tabla de métricas, barras de riesgo y un resumen de la selección
- ⭐ Watchlist con favoritas guardadas en el navegador (`localStorage`)
- 🧾 API JSON documentada (Flask en local, instantáneas estáticas en GitHub Pages)
- 📱 Diseño responsive y moderno

## 🛠️ Tech Stack

**Frontend:** HTML5, CSS3, JavaScript, Chart.js\
**Backend:** Flask (Python), SQLite (fuente de datos de la API), pandas, numpy\
**Tests:** pytest + Node.js 24 para las pruebas del frontend (opcional en local, obligatorio en CI)\
**CI y despliegue:** GitHub Actions (tests y comprobaciones de datos) → GitHub Pages (solo el frontend estático)

## 📊 Empresas Incluidas

| Ticker | Empresa | Sector |
|--------|---------|--------|
| IAM | Maroc Telecom | Telecomunicaciones |
| ATW | Attijariwafa Bank | Banca |
| BCP | Banque Centrale Populaire | Banca |
| CIH | CIH Bank | Banca |
| LBV | Label Vie | Distribución |
| MNG | Managem | Minería |
| TQM | Taqa Morocco | Energía |

## 🚀 Cómo Usar

### Frontend (GitHub Pages)

Abre: https://aymanbakhouza.github.io/casablanca-stock-analyzer

- Mercado: resumen del mercado (medianas de rentabilidad, volatilidad y máximo drawdown;
  mejor y peor rentabilidad, con empates), barras de rentabilidad 2024 de todas las empresas
  y tabla ordenable con volatilidad y máximo drawdown
- Análisis: Datos detallados, gráficos y análisis por empresa
- Comparar: compara de 2 a 4 empresas (`?tickers=IAM,ATW`). Por defecto muestra la rentabilidad
  acumulada de precio desde el primer cierre (todas parten de 0 %), útil cuando cotizan a precios muy distintos; también
  hay una vista de precio en MAD
- Watchlist: todas las empresas con sus datos; marca ☆ tus favoritas. Se guardan solo en ese
  navegador. Si el navegador no permite guardarlas, se mantienen mientras la página siga abierta

El frontend no necesita servidor: lee las instantáneas JSON de `data/api/v1/`.
En local, sírvelo desde la raíz del proyecto (abrir los `.html` con `file://` no funciona):

```bash
python3 -m http.server 8000   # → http://localhost:8000
```

**Usar la API Flask en lugar de las instantáneas (solo en local).** Flask no sirve las
páginas HTML. Arranca Flask (ver abajo) y el servidor estático, y añade temporalmente, antes
de `<script src="js/api.js">` en la página que quieras probar:

```html
<script>window.CASABOURSE_API = 'http://127.0.0.1:5000/api/v1';</script>
```

No subas ese cambio: en GitHub Pages no hay servidor Flask. El navegador solo puede llamar a
Flask desde un origen permitido. Por defecto son `http://localhost:8000` y
`http://127.0.0.1:8000`, justo el servidor estático de arriba; para otro puerto u origen, usa
`CASABOURSE_CORS_ORIGINS` (ver *Variables de entorno*).

### Despliegue en GitHub Pages

Un único workflow de GitHub Actions (`.github/workflows/ci.yml`) prueba y publica:

1. **`test`** — en cada push, pull request o ejecución manual: tests, comprobación de las
   instantáneas, validación de datos y reconstrucción completa desde cero.
2. **`build-site`** — monta el sitio solo con los ficheros del frontend y lo verifica.
3. **`deploy`** — solo en un push o una ejecución manual sobre `main`, y solo si los dos
   trabajos anteriores terminan bien. Es el único trabajo con permisos de escritura (Pages).

**Qué se publica en Pages:** las 4 páginas `.html`, `css/`, `js/` y `data/api/v1/`. Nada más:
ni `backend/` (incluida la base de datos), ni `data/stocks.csv`, ni `scripts/`, `tests/` o
`docs/`. *No publicado* no significa *privado*: el repositorio es público y todos sus ficheros
se pueden ver en GitHub; simplemente no forman parte del sitio web.

Notas:
- Los cambios de otras ramas no aparecen hasta fusionarlos en `main`.
- Los datos son las instantáneas de `data/api/v1/`. Tras cambiar datos o cálculos, regenéralas
  y súbelas (ver *Instantáneas estáticas*). CI no las regenera, pero **falla** si no están al día.
- Chart.js se carga desde jsDelivr, fijado a la versión 4.6.3 con hash de integridad (SRI).
  Sin acceso a jsDelivr, los gráficos no se muestran; el resto de la página sí.
- Pages guarda los ficheros en caché unos minutos. Justo después de publicar, un navegador
  puede mezclar HTML antiguo con JavaScript nuevo; recargar la página lo corrige.

Procedimientos (publicación, lista de comprobación, actualización de dependencias y de las
acciones fijadas por SHA): [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md).

### Requisitos

| Herramienta | Versión | Notas |
|---|---|---|
| Python | **3.11** | La versión que prueba CI. numpy 2.4 exige ≥ 3.11; otras versiones no se prueban. |
| Node.js | **24** | Solo para las pruebas del frontend. En local es opcional (sin Node esas pruebas se omiten); en CI es obligatorio. |

### Instalación

```bash
python3.11 -m venv venv && source venv/bin/activate
python -m pip install -r requirements-dev.txt -c constraints.txt
```

`requirements*.txt` dicen *qué* se instala; `constraints.txt` fija la versión exacta de cada
paquete, también de las dependencias indirectas, para que local y CI usen el mismo entorno.

### Backend local (Flask API)

> ⚠️ **Flask es solo para desarrollo local.** La web publicada no lo usa: lee las instantáneas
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
inválidos: Flask no arranca con un valor inválido. CORS solo se aplica a `/api/*`.

```bash
PORT=5050 CASABOURSE_CORS_ORIGINS=http://localhost:3000 python3 app.py
```

**API v1 (recomendada)** — contrato completo en [`docs/API_CONTRACT.md`](docs/API_CONTRACT.md):

| Endpoint | Instantánea estática equivalente |
|---|---|
| `GET /api/v1/meta` | `data/api/v1/meta.json` |
| `GET /api/v1/companies` | `data/api/v1/companies.json` |
| `GET /api/v1/prices/<TICKER>` | `data/api/v1/prices/<TICKER>.json` |
| `GET /api/v1/metrics/<TICKER>` | `data/api/v1/metrics/<TICKER>.json` |
| `GET /api/v1/summary` | `data/api/v1/summary.json` |

Los errores de `/api/v1` son JSON: `{"error": {"code": "TICKER_NOT_FOUND", "message": "..."}}`.

**Endpoints legacy (obsoletos, se mantienen temporalmente por compatibilidad):**
`GET /api/stocks`, `GET /api/stock/<ticker>`, `GET /api/analysis/<ticker>`.
Mantienen su formato; desde la Fase 3, `volatility_pct` usa la metodología corregida.
Ver la sección *Legacy endpoints* de `docs/API_CONTRACT.md`.

### Instantáneas estáticas

Se generan desde la base SQLite con el mismo código que usa Flask:

```bash
python3 scripts/export_static_api.py           # regenerar data/api/v1/
python3 scripts/export_static_api.py --check   # comprobar que están al día
```

### Datos: CSV → SQLite

`data/stocks.csv` (datos **simulados**) es solo la entrada. La aplicación lee únicamente
SQLite (`backend/casabourse.db`). Detalles: [`docs/DATA_PIPELINE.md`](docs/DATA_PIPELINE.md).

```bash
python3 fetch_data.py              # regenerar los datos simulados (semilla fija)
python3 scripts/db.py init         # migrar el esquema e importar el CSV (validado, transaccional)
python3 scripts/db.py status       # versión del esquema y número de filas
```

### Tests y validación de datos

```bash
python -m pytest                                             # suite completa (como en CI)
python3 scripts/validate_data.py --db backend/casabourse.db  # informe de calidad (solo lectura)
```

Las pruebas del frontend ejecutan los scripts reales con Node. Sin Node se **omiten** en local;
con `CASABOURSE_REQUIRE_NODE=1` (así se ejecuta CI) **fallan** en lugar de omitirse.

Estado de referencia y problemas conocidos: [`docs/BASELINE.md`](docs/BASELINE.md).

## 📁 Estructura del Proyecto


```
casablanca-stock-analyzer/
├── .github/workflows/ci.yml   # CI (tests y datos) y despliegue en GitHub Pages
├── index.html / stock.html / compare.html / watchlist.html
├── css/
│   ├── style.css
│   └── stock.css
├── js/
│   ├── api.js          # acceso a datos (contrato API v1)
│   ├── common.js       # presentación compartida (formatos, colores, tema de gráficos)
│   ├── main.js
│   ├── stock.js
│   ├── compare.js
│   └── watchlist.js
├── data/
│   ├── stocks.csv      # datos simulados (entrada de la ingesta)
│   ├── calendar/       # calendario de festivos de la bolsa
│   └── api/v1/         # instantáneas JSON estáticas
├── backend/
│   ├── app.py          # Flask: API v1 + endpoints legacy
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
├── docs/               # contrato API, pipeline de datos, metodología, despliegue
├── fetch_data.py       # genera los datos simulados
├── requirements.txt / requirements-dev.txt
├── constraints.txt     # versiones exactas de todas las dependencias
├── pytest.ini
└── README.md
```

## 👨‍💻 Autor

**Ayman Bakhouza**  
Ciclo Formativo Superior en Desarrollo de Aplicaciones Web  
ITP Granada · 2026