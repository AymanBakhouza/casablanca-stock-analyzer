# 📊 Casablanca Stock Analyzer

🌐 **Live Demo:** https://aymanbakhouza.github.io/casablanca-stock-analyzer

Una aplicación web para analizar y visualizar datos de las principales empresas de la **Bolsa de Casablanca (CSE)** con análisis técnico básico.

> ⚠️ **Datos simulados.** Proyecto académico: los precios se generan artificialmente
> (`fetch_data.py`, paseo aleatorio con semilla fija) y **no son cotizaciones reales** de la
> Bolsa de Casablanca. Sirven solo para demostrar la aplicación; no constituyen asesoramiento financiero.

## ✨ Características

- 📈 Gráficos interactivos de precios (año 2024, datos simulados)
- 📊 Métricas de riesgo y rentabilidad calculadas en el backend: rentabilidad de precio,
  volatilidad anualizada, medias móviles 20/50/200, máx. drawdown y tendencia
  (metodología: [`docs/METHODOLOGY.md`](docs/METHODOLOGY.md))
- 🔄 Comparador de 2 empresas: rentabilidad acumulada (%) desde un punto de partida común,
  o precio (MAD)
- ⭐ Watchlist con favoritas guardadas en el navegador (`localStorage`)
- 🧾 API JSON documentada (Flask en local, instantáneas estáticas en GitHub Pages)
- 📱 Diseño responsive y moderno

## 🛠️ Tech Stack

**Frontend:** HTML5, CSS3, JavaScript, Chart.js  
**Backend:** Flask (Python), SQLite (fuente de datos de la API), pandas, numpy  
**Tests:** pytest (+ Node.js opcional para las pruebas del frontend)  
**Deployment:** GitHub Pages (instantáneas JSON estáticas)  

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

- Mercado: Resumen de todas las empresas con KPIs
- Análisis: Datos detallados, gráficos y análisis por empresa
- Comparar: compara 2 empresas. Por defecto muestra la rentabilidad acumulada de precio desde
  el primer cierre (ambas parten de 0 %), útil cuando cotizan a precios muy distintos; también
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

No subas ese cambio: en GitHub Pages no hay servidor Flask.

**Despliegue en GitHub Pages: limitaciones**
- Pages publica la rama `main`. Los cambios de otras ramas no aparecen hasta fusionarlos en
  `main` y subirlos.
- Los datos son las instantáneas de `data/api/v1/`. Tras cambiar datos o cálculos, regénéralas
  y súbelas (ver *Instantáneas estáticas*); nada lo hace automáticamente.
- Chart.js se carga desde jsDelivr, fijado a la versión 4.6.3 con hash de integridad (SRI).
  Sin acceso a jsDelivr, los gráficos no se muestran; el resto de la página sí.
- Pages guarda los ficheros en caché unos minutos. Justo después de publicar, un navegador
  puede mezclar HTML antiguo con JavaScript nuevo; recargar la página lo corrige.

### Instalación (Python ≥ 3.11)

```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements-dev.txt
```

### Backend local (Flask API)

```bash
cd backend
python3 app.py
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
pytest                                                       # suite completa
python3 scripts/validate_data.py --db backend/casabourse.db  # informe de calidad (solo lectura)
```

Estado de referencia y problemas conocidos: [`docs/BASELINE.md`](docs/BASELINE.md).

## 📁 Estructura del Proyecto


```
casablanca-stock-analyzer/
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
│   └── validate_data.py
├── tests/
├── docs/
├── fetch_data.py       # genera los datos simulados
└── README.md
```

## 👨‍💻 Autor

**Ayman Bakhouza**  
Ciclo Formativo Superior en Desarrollo de Aplicaciones Web  
ITP Granada · 2026