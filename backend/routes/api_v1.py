"""Flask blueprint serving API contract v1 under /api/v1 (docs/API_CONTRACT.md §2).

Payloads come from models.contract, the same module the static export uses, so the
Flask responses and data/api/v1/*.json are identical by construction.
Legacy endpoints in app.py are not touched.
"""
from __future__ import annotations

from flask import Blueprint, jsonify, request
from werkzeug.exceptions import HTTPException

from models import contract

PREFIX = "/api/v1"


def register_api_v1(app, df) -> None:
    bp = Blueprint("api_v1", __name__, url_prefix=PREFIX)

    @bp.get("/meta")
    def get_meta():
        return jsonify(contract.meta(df))

    @bp.get("/companies")
    def get_companies():
        return jsonify(contract.companies(df))

    @bp.get("/summary")
    def get_summary():
        return jsonify(contract.summary(df))

    @bp.get("/metrics/<raw_ticker>")
    def get_metrics(raw_ticker):
        ticker = contract.normalize_ticker(raw_ticker, df)
        if ticker is None:
            return jsonify(contract.error("TICKER_NOT_FOUND", "Unknown ticker.")), 404
        return jsonify(contract.metrics(df, ticker))

    @bp.get("/prices/<raw_ticker>")
    def get_prices(raw_ticker):
        ticker = contract.normalize_ticker(raw_ticker, df)
        if ticker is None:
            return jsonify(contract.error("TICKER_NOT_FOUND", "Unknown ticker.")), 404
        return jsonify(contract.prices(df, ticker))

    app.register_blueprint(bp)

    @app.errorhandler(HTTPException)
    def v1_json_errors(exc: HTTPException):
        """JSON errors under /api/v1; every other path keeps Flask's default response."""
        if request.path == PREFIX or request.path.startswith(PREFIX + "/"):
            code = (exc.name or "error").upper().replace(" ", "_")
            return jsonify(contract.error(code, exc.description or exc.name)), exc.code
        return exc
