"""
app.py
------
Flask web server for the Payment Transaction Reconciliation Tool.

Routes
------
  GET  /                   -> Main UI
  POST /api/generate       -> Auto-generate data & run reconciliation
  POST /api/reconcile      -> Reconcile manually entered data
  POST /api/clear          -> Clear in-memory data
"""

import json
from datetime import datetime
from typing import Optional

from flask import Flask, jsonify, render_template, request, session

from data_generator import generate_transactions, generate_settlements
from gap_injector    import introduce_gaps
from reconciler      import reconcile

app = Flask(__name__)
app.secret_key = "recon-tool-2026"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _df_to_records(df) -> list[dict]:
    """Convert a DataFrame to a JSON-serialisable list of dicts."""
    if df is None or df.empty:
        return []
    df = df.copy()
    for col in df.columns:
        if hasattr(df[col], "dt"):
            df[col] = df[col].dt.strftime("%Y-%m-%d")
    return df.to_dict(orient="records")


def _build_result_payload(result: dict) -> dict:
    """Serialise the full reconciliation result dict to plain Python types."""
    return {
        "summary":                  result["summary"],
        "missing_in_bank":          _df_to_records(result["missing_in_bank"]),
        "missing_in_transactions":  _df_to_records(result["missing_in_transactions"]),
        "duplicates":               _df_to_records(result["duplicates"]),
        "rounding_differences":     _df_to_records(result["rounding_differences"]),
        "next_month_settlements":   _df_to_records(result["next_month_settlements"]),
        "refund_mismatches":        _df_to_records(result["refund_mismatches"]),
    }


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/generate", methods=["POST"])
def api_generate():
    """
    Auto-generate synthetic transactions + settlements, inject gaps,
    and return reconciliation results.
    """
    data            = request.get_json(silent=True) or {}
    n               = data.get("n_transactions")            # None → random 50-100
    inject_gaps     = data.get("inject_gaps", True)
    rounding_tol    = float(data.get("rounding_tolerance", 0.005))

    n = int(n) if (n is not None and str(n).isdigit()) else None

    transactions = generate_transactions(n=n)
    settlements  = generate_settlements(transactions)

    if inject_gaps:
        transactions, settlements = introduce_gaps(transactions, settlements)

    result  = reconcile(transactions, settlements, rounding_tolerance=rounding_tol)
    payload = _build_result_payload(result)

    # Also return the raw datasets so the UI can display them
    payload["transactions"] = _df_to_records(transactions)
    payload["settlements"]  = _df_to_records(settlements)

    return jsonify({"ok": True, "data": payload})


@app.route("/api/reconcile", methods=["POST"])
def api_reconcile():
    """
    Accept manually entered transactions and settlements, run reconciliation,
    return the result.

    Expected body
    -------------
    {
      "transactions": [
        {"transaction_id": "...", "transaction_date": "2026-03-05", "amount": 123.45},
        ...
      ],
      "settlements": [
        {"settlement_id": "...", "transaction_id": "...",
         "settlement_date": "2026-03-06", "amount": 123.45},
        ...
      ],
      "rounding_tolerance": 0.005
    }
    """
    import pandas as pd
    import uuid as _uuid

    data         = request.get_json(silent=True) or {}
    txn_list     = data.get("transactions", [])
    settle_list  = data.get("settlements",  [])
    rounding_tol = float(data.get("rounding_tolerance", 0.005))

    if not txn_list:
        return jsonify({"ok": False, "error": "No transactions provided."}), 400
    if not settle_list:
        return jsonify({"ok": False, "error": "No settlements provided."}), 400

    # Build DataFrames
    txn_df = pd.DataFrame(txn_list)
    txn_df["transaction_date"] = pd.to_datetime(txn_df["transaction_date"])
    txn_df["amount"]           = txn_df["amount"].astype(float)
    if "transaction_id" not in txn_df.columns:
        txn_df["transaction_id"] = [str(_uuid.uuid4()) for _ in range(len(txn_df))]

    stl_df = pd.DataFrame(settle_list)
    stl_df["settlement_date"]  = pd.to_datetime(stl_df["settlement_date"])
    stl_df["amount"]           = stl_df["amount"].astype(float)
    if "settlement_id" not in stl_df.columns:
        stl_df["settlement_id"] = [str(_uuid.uuid4()) for _ in range(len(stl_df))]

    result  = reconcile(txn_df, stl_df, rounding_tolerance=rounding_tol)
    payload = _build_result_payload(result)
    payload["transactions"] = _df_to_records(txn_df)
    payload["settlements"]  = _df_to_records(stl_df)

    return jsonify({"ok": True, "data": payload})


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import os
    port = int(os.environ.get("PORT", 5000))
    debug = os.environ.get("FLASK_ENV") != "production"
    print(f"Starting Reconciliation UI at http://127.0.0.1:{port}")
    app.run(debug=debug, host="0.0.0.0", port=port)
