"""
reconciler.py
-------------
Core reconciliation engine.

Compares the transactions DataFrame against the settlements DataFrame
and identifies every category of mismatch.

Detected issues
---------------
  1. Missing in bank           – transactions with zero settlements.
  2. Missing in transactions   – settlements referencing unknown IDs.
  3. Duplicate settlements     – same transaction_id settled more than once.
  4. Rounding differences      – amount mismatch within (0, tolerance].
  5. Next-month settlements    – settlement_date outside March 2026.
  6. Refund mismatches         – negative settlements with no matching txn.
"""

import pandas as pd


def reconcile(
    transactions: pd.DataFrame,
    settlements: pd.DataFrame,
    rounding_tolerance: float = 0.005,
) -> dict:
    """
    Run the full reconciliation and return a result dictionary.

    Parameters
    ----------
    transactions       : Generated transactions DataFrame.
    settlements        : Generated (and gap-injected) settlements DataFrame.
    rounding_tolerance : Maximum absolute amount difference that is treated
                         as a rounding artefact (default 0.005, i.e. $0.005).

    Returns
    -------
    dict with keys:
        missing_in_bank          -> pd.DataFrame
        missing_in_transactions  -> pd.DataFrame
        duplicates               -> pd.DataFrame
        rounding_differences     -> pd.DataFrame
        next_month_settlements   -> pd.DataFrame
        refund_mismatches        -> pd.DataFrame
        summary                  -> dict of counts (also includes totals)
    """

    txn_ids    = set(transactions["transaction_id"])
    settle_ids = set(settlements["transaction_id"])

    # 1. Missing in bank ─────────────────────────────────────────────────────
    #    Transactions that have no corresponding settlement at all.
    missing_in_bank_ids = txn_ids - settle_ids
    missing_in_bank = transactions[
        transactions["transaction_id"].isin(missing_in_bank_ids)
    ].copy()

    # 2. Missing in transactions ──────────────────────────────────────────────
    #    Positive-amount settlements whose transaction_id is not in our records.
    missing_in_txn_ids = settle_ids - txn_ids
    missing_in_transactions = settlements[
        settlements["transaction_id"].isin(missing_in_txn_ids)
        & (settlements["amount"] >= 0)
    ].copy()

    # 3. Duplicate settlements ────────────────────────────────────────────────
    #    Work only with positive known settlements to avoid conflating with
    #    refunds or unknowns.
    positive_known = settlements[
        settlements["transaction_id"].isin(txn_ids) & (settlements["amount"] >= 0)
    ]
    dup_mask   = positive_known.duplicated(subset="transaction_id", keep=False)
    duplicates = positive_known[dup_mask].copy()

    # 4. Rounding differences ─────────────────────────────────────────────────
    #    Merge known settlements with transactions and compare amounts.
    #    Flag rows where 0 < |diff| <= tolerance.
    merged = positive_known.merge(
        transactions[["transaction_id", "amount"]],
        on="transaction_id",
        suffixes=("_settlement", "_transaction"),
    )
    merged["diff"] = (merged["amount_settlement"] - merged["amount_transaction"]).abs()
    rounding_mask       = (merged["diff"] > 0) & (merged["diff"] <= rounding_tolerance)
    rounding_differences = merged[rounding_mask].copy()

    # 5. Next-month settlements ───────────────────────────────────────────────
    #    Any settlement whose date falls outside the March 2026 window.
    march_start = pd.Timestamp("2026-03-01")
    march_end   = pd.Timestamp("2026-03-31")
    next_month_mask       = (settlements["settlement_date"] < march_start) \
                          | (settlements["settlement_date"] > march_end)
    next_month_settlements = settlements[next_month_mask].copy()

    # 6. Refund mismatches ────────────────────────────────────────────────────
    #    Negative settlements with no matching original transaction_id.
    refunds          = settlements[settlements["amount"] < 0].copy()
    refund_mismatches = refunds[~refunds["transaction_id"].isin(txn_ids)].copy()

    # Summary ─────────────────────────────────────────────────────────────────
    summary = {
        "total_transactions":            len(transactions),
        "total_settlements":             len(settlements),
        "missing_in_bank_count":         len(missing_in_bank),
        "missing_in_transactions_count": len(missing_in_transactions),
        "duplicate_count":               len(duplicates),
        "rounding_difference_count":     len(rounding_differences),
        "next_month_settlement_count":   len(next_month_settlements),
        "refund_mismatch_count":         len(refund_mismatches),
    }

    return {
        "missing_in_bank":         missing_in_bank,
        "missing_in_transactions": missing_in_transactions,
        "duplicates":              duplicates,
        "rounding_differences":    rounding_differences,
        "next_month_settlements":  next_month_settlements,
        "refund_mismatches":       refund_mismatches,
        "summary":                 summary,
    }
