"""Read side of the data layer: the only way the application loads price data.

Both the Flask app (legacy + /api/v1) and scripts/export_static_api.py call
``load_prices_frame``, so they serve the same SQLite data. The database is opened
read-only and must be at the current schema version.

The frame keeps the column names and dtypes the code used when it read
data/stocks.csv with pandas, so models/contract.py and the legacy endpoints are unchanged.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from database import connect_readonly, require_current_schema
from paths import db_path as default_db_path

COLUMNS = ["fecha", "ticker", "nombre_empresa", "sector",
           "cierre", "apertura", "maximo", "minimo", "volumen", "fecha_carga"]

_QUERY = """
    SELECT p.fecha, p.ticker, c.nombre AS nombre_empresa, c.sector,
           p.cierre, p.apertura, p.maximo, p.minimo, p.volumen, p.fecha_carga
    FROM prices AS p
    JOIN companies AS c ON c.ticker = p.ticker
    ORDER BY p.ticker, p.fecha
"""


def load_prices_frame(path: Path | str | None = None) -> pd.DataFrame:
    conn = connect_readonly(path or default_db_path())
    try:
        require_current_schema(conn)
        df = pd.read_sql_query(_QUERY, conn)
    finally:
        conn.close()
    df["volumen"] = df["volumen"].astype("int64")
    for col in ("cierre", "apertura", "maximo", "minimo"):
        df[col] = df[col].astype("float64")
    df["fecha_carga"] = df["fecha_carga"].astype(object).where(df["fecha_carga"].notna(), None)
    return df[COLUMNS].reset_index(drop=True)
