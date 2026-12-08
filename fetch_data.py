"""Generador de datos SIMULADOS (sintéticos) para Casablanca Stock Analyzer.

Los precios NO son cotizaciones reales de la Bolsa de Casablanca: se generan con un
paseo aleatorio reproducible (semilla fija) con fines académicos.

Metodología (docs/DATA_PIPELINE.md):
* Días de negociación: lunes-viernes menos los festivos del calendario documentado
  data/calendar/casablanca_exchange_holidays.json.
* Apertura(t) = Cierre(t-1) (sin hueco nocturno). El primer día abre en el precio base.
* Cierre(t)   = Apertura(t) * (1 + r),   r ~ Normal(0, 1.2 %).
* Máximo(t)   = max(Apertura, Cierre) * (1 + |u|),  u ~ Normal(0, 0.6 %).
* Mínimo(t)   = min(Apertura, Cierre) * (1 - |w|),  w ~ Normal(0, 0.6 %).
  Todo se redondea a 2 decimales; por construcción Máximo >= Apertura, Cierre >= Mínimo.
* Volumen ~ Uniforme entero [10 000, 500 000).

Uso:
    python fetch_data.py                      # escribe data/stocks.csv
    python fetch_data.py --out /tmp/x.csv --seed 7 --generated-on 2026-01-01
"""
from __future__ import annotations

import argparse
import csv
import sys
from datetime import date
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "backend"))

from market_calendar import default_calendar  # noqa: E402
from paths import CSV_PATH  # noqa: E402

EMPRESAS = {
    'IAM': {'nombre': 'Maroc Telecom',            'precio_base': 128.0, 'sector': 'Telecomunicaciones'},
    'ATW': {'nombre': 'Attijariwafa Bank',         'precio_base': 540.0, 'sector': 'Banca'},
    'BCP': {'nombre': 'Banque Centrale Populaire', 'precio_base': 310.0, 'sector': 'Banca'},
    'CIH': {'nombre': 'CIH Bank',                 'precio_base': 340.0, 'sector': 'Banca'},
    'LBV': {'nombre': 'Label Vie',                'precio_base': 4800.0,'sector': 'Distribución'},
    'MNG': {'nombre': 'Managem',                  'precio_base': 198.0, 'sector': 'Minería'},
    'TQM': {'nombre': 'Taqa Morocco',             'precio_base': 1050.0,'sector': 'Energía'},
}

COLUMNS = ['fecha', 'ticker', 'nombre_empresa', 'sector',
           'cierre', 'apertura', 'maximo', 'minimo', 'volumen', 'fecha_carga']

DEFAULT_SEED = 42
DEFAULT_START = date(2024, 1, 1)
DEFAULT_END = date(2024, 12, 31)
DAILY_RETURN_SD = 0.012
WICK_SD = 0.006


def generate(seed: int = DEFAULT_SEED, start: date = DEFAULT_START, end: date = DEFAULT_END,
             generated_on: str | None = None, empresas: dict = EMPRESAS) -> list[dict]:
    """Rows in CSV column order, grouped by ticker then date. Pure and deterministic."""
    generated_on = generated_on or date.today().isoformat()
    dias = default_calendar().trading_days(start, end)
    rng = np.random.default_rng(seed)
    filas = []
    for ticker, info in empresas.items():
        cierre_anterior = round(info['precio_base'], 2)
        for d in dias:
            apertura = cierre_anterior
            cierre = round(apertura * (1 + rng.normal(0, DAILY_RETURN_SD)), 2)
            maximo = round(max(apertura, cierre) * (1 + abs(rng.normal(0, WICK_SD))), 2)
            minimo = round(min(apertura, cierre) * (1 - abs(rng.normal(0, WICK_SD))), 2)
            volumen = int(rng.integers(10_000, 500_000))
            if not (maximo >= max(apertura, cierre) and minimo <= min(apertura, cierre) and minimo > 0):
                raise AssertionError(f"OHLC invariant broken for {ticker} {d}")  # unreachable by construction
            filas.append({
                'fecha': d.isoformat(), 'ticker': ticker,
                'nombre_empresa': info['nombre'], 'sector': info['sector'],
                'cierre': cierre, 'apertura': apertura, 'maximo': maximo, 'minimo': minimo,
                'volumen': volumen, 'fecha_carga': generated_on,
            })
            cierre_anterior = cierre
    return filas


def write_csv(filas: list[dict], out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(out.suffix + '.tmp')
    with open(tmp, 'w', encoding='utf-8', newline='') as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator='\n')
        writer.writeheader()
        writer.writerows(filas)
    tmp.replace(out)  # atomic: a failed run never leaves a half-written CSV


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Genera datos de precios SIMULADOS.")
    parser.add_argument('--out', type=Path, default=CSV_PATH)
    parser.add_argument('--seed', type=int, default=DEFAULT_SEED)
    parser.add_argument('--generated-on', default=None, help="fecha_carga (YYYY-MM-DD); por defecto hoy")
    args = parser.parse_args(argv)

    filas = generate(seed=args.seed, generated_on=args.generated_on)
    write_csv(filas, args.out)
    dias = len({f['fecha'] for f in filas})
    print(f"Datos SIMULADOS (no son cotizaciones reales) guardados en {args.out}")
    print(f"  Filas: {len(filas)}  Empresas: {len(EMPRESAS)}  Días de negociación: {dias}")
    print("  Siguiente paso: python scripts/db.py ingest")
    return 0


if __name__ == '__main__':
    sys.exit(main())
