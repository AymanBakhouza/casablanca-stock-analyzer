from flask import Flask, jsonify
from flask_cors import CORS
import numpy as np

from paths import db_path
from repository import load_prices_frame
from routes.api_v1 import register_api_v1
from models.contract import on_session_calendar
from services import financial as fin

app = Flask(__name__)
CORS(app)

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
    app.run(debug=True)