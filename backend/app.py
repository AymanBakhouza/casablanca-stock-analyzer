import ipaddress
import os
import re
from urllib.parse import urlsplit

from flask import Flask, jsonify
from flask_cors import CORS
import numpy as np

from paths import db_path
from repository import load_prices_frame
from routes.api_v1 import register_api_v1
from models.contract import on_session_calendar
from services import financial as fin

# ── Configuration (Phase 5) ─────────────────────────────────────────────────
# Flask is the LOCAL development API; production is the static site on GitHub Pages.
#   CASABOURSE_CORS_ORIGINS  comma-separated origins allowed to call /api/* from a browser
#                            (default: the local static server, see DEFAULT_CORS_ORIGINS)
#   FLASK_DEBUG              1/true/yes/on enables the debugger and reloader (default: off)
#   PORT                     port for `python3 app.py` (default: 5000); host is always 127.0.0.1
#   CASABOURSE_DB            database file (backend/paths.py)
DEFAULT_CORS_ORIGINS = ("http://localhost:8000", "http://127.0.0.1:8000")
HOST = "127.0.0.1"
DEFAULT_PORT = 5000
_TRUE = {"1", "true", "yes", "on"}
_DEFAULT_PORTS = {"http": 80, "https": 443}
_HOSTNAME = re.compile(r"^(?!-)[a-z0-9-]{1,63}(?<!-)(\.(?!-)[a-z0-9-]{1,63}(?<!-))*$")


def normalize_origin(raw: str) -> str:
    """One browser origin, scheme://host[:port], normalized; ValueError for anything else.

    Rejected: wildcards, credentials (user@), paths (a single trailing "/" is tolerated),
    query strings, fragments, schemes other than http/https, IPv6 literals and malformed
    hosts or ports. A default port (http:80, https:443) is dropped, as browsers send it.
    """
    value = raw.strip()
    if not value or any(ch.isspace() for ch in value):
        raise ValueError(f"invalid CORS origin {raw!r}: empty or contains spaces")
    if "*" in value:
        raise ValueError(f"invalid CORS origin {raw!r}: wildcards are not allowed")
    if "?" in value or "#" in value:
        raise ValueError(f"invalid CORS origin {raw!r}: query strings and fragments are not allowed")
    if value.endswith("/"):
        value = value[:-1]
    parts = urlsplit(value)
    scheme = parts.scheme.lower()
    if scheme not in _DEFAULT_PORTS or not value.lower().startswith(scheme + "://"):
        raise ValueError(f"invalid CORS origin {raw!r}: scheme must be http:// or https://")
    if "@" in parts.netloc:
        raise ValueError(f"invalid CORS origin {raw!r}: credentials are not allowed")
    if parts.path:
        raise ValueError(f"invalid CORS origin {raw!r}: paths are not allowed")
    if "[" in parts.netloc or "]" in parts.netloc:
        raise ValueError(f"invalid CORS origin {raw!r}: IPv6 literals are not supported")
    host = (parts.hostname or "").lower()
    if not _HOSTNAME.match(host):
        raise ValueError(f"invalid CORS origin {raw!r}: malformed host")
    if host.replace(".", "").isdigit():
        try:
            ipaddress.IPv4Address(host)
        except ValueError:
            raise ValueError(f"invalid CORS origin {raw!r}: malformed IPv4 address") from None
    if parts.netloc.endswith(":"):
        raise ValueError(f"invalid CORS origin {raw!r}: empty port")
    try:
        port = parts.port
    except ValueError:
        raise ValueError(f"invalid CORS origin {raw!r}: malformed port") from None
    if port is not None and not 1 <= port <= 65535:
        raise ValueError(f"invalid CORS origin {raw!r}: port out of range")
    if port is None or port == _DEFAULT_PORTS[scheme]:
        return f"{scheme}://{host}"
    return f"{scheme}://{host}:{port}"


def cors_origins(env=os.environ) -> list[str]:
    """Allowed origins from CASABOURSE_CORS_ORIGINS, or the defaults when unset/empty."""
    raw = env.get("CASABOURSE_CORS_ORIGINS", "")
    entries = [e for e in raw.split(",") if e.strip()]
    if not entries:
        return list(DEFAULT_CORS_ORIGINS)
    return list(dict.fromkeys(normalize_origin(e) for e in entries))


def run_options(env=os.environ) -> dict:
    """Arguments for app.run(): never on the network, debugger off unless FLASK_DEBUG is set."""
    debug = env.get("FLASK_DEBUG", "").strip().lower() in _TRUE
    raw_port = env.get("PORT", "").strip() or str(DEFAULT_PORT)
    if not raw_port.isdigit() or not 1 <= int(raw_port) <= 65535:
        raise ValueError(f"invalid PORT {raw_port!r}: expected an integer from 1 to 65535")
    return {"host": HOST, "port": int(raw_port), "debug": debug}


app = Flask(__name__)
# CORS only for the API, only for the configured origins; no credentials, and no CORS
# headers on requests without an Origin header.
CORS(app, resources={r"/api/*": {"origins": cors_origins()}}, always_send=False)

# Single source of truth: the SQLite database (read-only here). It is created and
# filled from data/stocks.csv by `python scripts/db.py init` (see docs/DATA_PIPELINE.md).
# The frame keeps the CSV column names, so the endpoints below are unchanged.
DB_PATH = db_path()
df = load_prices_frame(DB_PATH)

# API contract v1 (docs/API_CONTRACT.md). Legacy routes below are kept unchanged.
register_api_v1(app, df)

@app.route('/api/stocks')
def get_stocks():
    tickers = df.groupby('ticker').agg(
        nombre_empresa=('nombre_empresa', 'first'),
        sector=('sector', 'first'),
        precio_inicial=('cierre', 'first'),
        precio_final=('cierre', 'last'),
    ).reset_index()
    tickers['roi'] = [round(fin.cumulative_price_return([a, b]) * 100, 2)
                      for a, b in zip(tickers['precio_inicial'], tickers['precio_final'])]
    return jsonify(tickers.to_dict(orient='records'))

@app.route('/api/stock/<ticker>')
def get_stock(ticker):
    data = df[df['ticker'] == ticker.upper()]
    if data.empty:
        return jsonify({'error': 'Ticker not found'}), 404
    return jsonify(data.to_dict(orient='records'))

@app.route('/api/analysis/<ticker>')
def get_analysis(ticker):
    rows = df[df['ticker'] == ticker.upper()].sort_values('fecha', kind='stable')
    data = rows['cierre'].values
    if len(data) == 0:
        return jsonify({'error': 'Ticker not found'}), 404
    # Missing exchange sessions become gaps: no return or SMA window spans them.
    _, closes, _ = on_session_calendar([str(d) for d in rows['fecha']], [float(v) for v in data])
    # Phase 3: figures come from services/financial.py (docs/METHODOLOGY.md).
    # volatility_pct is now the annualized volatility of daily log returns
    # (sample std x sqrt(252)); it used to be std/mean of price levels (audit P0-4).
    sma20 = fin.sma(closes, 20)[-1]
    vol, _ = fin.annualized_volatility(closes)
    ma20  = None if sma20 is None else round(sma20, 2)
    vol   = None if vol is None else round(vol * 100, 2)
    roi   = round(fin.cumulative_price_return(closes) * 100, 2)
    # DEPRECATED, kept unchanged for compatibility (approved decision): not a forecast.
    x     = np.arange(len(data))
    slope = np.polyfit(x, data, 1)[0]
    pred  = round(float(data[-1] + slope), 2)
    return jsonify({
        'ticker'         : ticker.upper(),
        'moving_avg_20d' : ma20,
        'volatility_pct' : vol,
        'roi_2024'       : roi,
        'prediction_next': pred,
        'trend'          : 'alcista' if slope > 0 else 'bajista'
    })

if __name__ == '__main__':
    app.run(**run_options())