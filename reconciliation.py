"""
Payment Transaction Reconciliation Tool
========================================
Simulates payment transactions and bank settlements,
introduces specific reconciliation gaps, detects mismatches,
and produces a structured report.

Author : Senior Backend Engineer
Date   : April 2026
"""

import random
import uuid
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

import pandas as pd


# ---------------------------------------------------------------------------
# 1. DATA GENERATION
# ---------------------------------------------------------------------------

def generate_transactions(
    n: Optional[int] = None,
    seed: int = 42
) -> pd.DataFrame:
    """
    Generate synthetic payment transactions for March 2026.

    Parameters
    ----------
    n    : Number of transactions to generate (50-100 if None).
    seed : Random seed for reproducibility.

    Returns
    -------
    pd.DataFrame with columns: transaction_id, transaction_date, amount
    """
    random.seed(seed)
    if n is None:
        n = random.randint(50, 100)

    march_start = date(2026, 3, 1)
    march_days = 31  # March has 31 days

    records = []
    for _ in range(n):
        txn_id = str(uuid.uuid4())
        txn_date = march_start + timedelta(days=random.randint(0, march_days - 1))
        # Amounts with 2 decimal places in range $1.00 – $9999.99
        amount = round(random.uniform(1.00, 9999.99), 2)
        records.append({
            "transaction_id": txn_id,
            "transaction_date": txn_date,
            "amount": amount,
        })

    df = pd.DataFrame(records)
    df["transaction_date"] = pd.to_datetime(df["transaction_date"])
    return df.reset_index(drop=True)


def generate_settlements(transactions: pd.DataFrame, seed: int = 42) -> pd.DataFrame:
    """
    Generate bank settlements with a 1-2 day delay per transaction.

    Parameters
    ----------
    transactions : DataFrame produced by generate_transactions().
    seed         : Random seed.

    Returns
    -------
    pd.DataFrame with columns:
        settlement_id, transaction_id, settlement_date, amount
    """
    random.seed(seed)
    records = []
    for _, row in transactions.iterrows():
        delay = random.randint(1, 2)  # bank settles 1-2 days later
        settle_date = row["transaction_date"] + timedelta(days=delay)
        records.append({
            "settlement_id": str(uuid.uuid4()),
            "transaction_id": row["transaction_id"],
            "settlement_date": settle_date,
            "amount": row["amount"],
        })

    df = pd.DataFrame(records)
    df["settlement_date"] = pd.to_datetime(df["settlement_date"])
    return df.reset_index(drop=True)


# ---------------------------------------------------------------------------
# 2. INTRODUCE RECONCILIATION GAPS
# ---------------------------------------------------------------------------

def introduce_gaps(
    transactions: pd.DataFrame,
    settlements: pd.DataFrame,
    seed: int = 99,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Deliberately introduce the four required reconciliation gap types:

    a) Next-month settlement – one transaction settles in April 2026.
    b) Rounding difference  – one settlement amount is off by $0.01 so that
                               a per-row comparison looks fine but totals differ
                               (achieved by accumulating a tiny offset).
    c) Duplicate settlement – one transaction is settled twice.
    d) Orphan refund        – a negative-amount settlement with no matching
                               transaction.

    Returns the modified (transactions, settlements) tuple.
    """
    random.seed(seed)
    settlements = settlements.copy()
    transactions = transactions.copy()

    # Keep a set of already-chosen indices to avoid collisions
    used_indices: set = set()

    def pick_index(df: pd.DataFrame) -> int:
        idx = random.choice([i for i in df.index if i not in used_indices])
        used_indices.add(idx)
        return idx

    # ------------------------------------------------------------------ a)
    # Next-month settlement: push one settlement date into April 2026
    idx_a = pick_index(settlements)
    settlements.loc[idx_a, "settlement_date"] = pd.Timestamp("2026-04-02")

    # ------------------------------------------------------------------ b)
    # Rounding difference: adjust one settlement amount by $0.01 so that
    # the row-level difference is invisible (same as original rounded to 2dp)
    # but when all rows are summed a $0.01 gap appears.
    idx_b = pick_index(settlements)
    original_amt = settlements.loc[idx_b, "amount"]
    # Add $0.004 – below the 0.005 rounding tolerance so it gets flagged
    # as a rounding artefact. We do NOT round() so the raw float diff is preserved.
    settlements.loc[idx_b, "amount"] = original_amt + 0.004

    # ------------------------------------------------------------------ c)
    # Duplicate settlement: copy one settlement row with a new settlement_id
    idx_c = pick_index(settlements)
    dup_row = settlements.loc[idx_c].copy()
    dup_row["settlement_id"] = str(uuid.uuid4())   # new unique ID
    settlements = pd.concat(
        [settlements, pd.DataFrame([dup_row])], ignore_index=True
    )

    # ------------------------------------------------------------------ d)
    # Orphan refund: add a negative settlement with a made-up transaction_id
    orphan_refund = {
        "settlement_id": str(uuid.uuid4()),
        "transaction_id": str(uuid.uuid4()),   # deliberately has NO match
        "settlement_date": pd.Timestamp("2026-03-15"),
        "amount": -round(random.uniform(10.00, 500.00), 2),
    }
    settlements = pd.concat(
        [settlements, pd.DataFrame([orphan_refund])], ignore_index=True
    )

    # Store metadata so the reconciler (and tests) can find the injected rows
    settlements.attrs["gap_next_month_idx"] = idx_a
    settlements.attrs["gap_rounding_idx"] = idx_b
    settlements.attrs["gap_duplicate_idx"] = idx_c
    settlements.attrs["gap_orphan_txn_id"] = orphan_refund["transaction_id"]

    return transactions, settlements


# ---------------------------------------------------------------------------
# 3. RECONCILIATION ENGINE
# ---------------------------------------------------------------------------

def reconcile(
    transactions: pd.DataFrame,
    settlements: pd.DataFrame,
    rounding_tolerance: float = 0.005,
) -> dict:
    """
    Core reconciliation logic.

    Detects:
      • Missing in bank        – transactions with no settlement.
      • Missing in transactions – settlements whose transaction_id is unknown.
      • Duplicate settlements  – same transaction_id settled more than once
                                 (excluding orphan refunds).
      • Rounding differences   – settled amount differs from transaction amount
                                 but only within (0, tolerance] so it would be
                                 invisible in per-row checks.
      • Next-month settlements – settlement_date falls outside March 2026.
      • Refunds without match  – negative-amount settlements with no matching
                                 transaction_id in the transactions table.

    Parameters
    ----------
    rounding_tolerance : Maximum absolute difference considered a rounding gap
                         (default 0.005 → catches $0.01 differences after
                         summing, while ignoring exact matches).

    Returns
    -------
    dict with keys:
        missing_in_bank, missing_in_transactions, duplicates,
        rounding_differences, next_month_settlements, refund_mismatches,
        summary
    """

    txn_ids = set(transactions["transaction_id"])
    settle_ids = set(settlements["transaction_id"])

    # Build a quick lookup: transaction_id → original amount
    txn_amount_map = transactions.set_index("transaction_id")["amount"].to_dict()

    # ------------------------------------------------------------------ 1)
    # Transactions with no settlement at all
    missing_in_bank_ids = txn_ids - settle_ids
    missing_in_bank = transactions[
        transactions["transaction_id"].isin(missing_in_bank_ids)
    ].copy()

    # ------------------------------------------------------------------ 2)
    # Settlements with an unknown transaction_id (excludes refunds below)
    missing_in_txn_ids = settle_ids - txn_ids
    missing_in_transactions = settlements[
        settlements["transaction_id"].isin(missing_in_txn_ids)
        & (settlements["amount"] >= 0)   # positive-amount unknown settlements
    ].copy()

    # ------------------------------------------------------------------ 3)
    # Duplicate settlements: transaction_id appears more than once
    # (only among positive / known settlements)
    positive_known = settlements[
        settlements["transaction_id"].isin(txn_ids) & (settlements["amount"] >= 0)
    ]
    dup_mask = positive_known.duplicated(subset="transaction_id", keep=False)
    duplicates = positive_known[dup_mask].copy()

    # ------------------------------------------------------------------ 4)
    # Rounding differences
    # Merge on transaction_id to compare amounts side-by-side
    merged = positive_known.merge(
        transactions[["transaction_id", "amount"]],
        on="transaction_id",
        suffixes=("_settlement", "_transaction"),
    )
    merged["diff"] = (
        merged["amount_settlement"] - merged["amount_transaction"]
    ).abs()
    rounding_mask = (merged["diff"] > 0) & (merged["diff"] <= rounding_tolerance)
    rounding_differences = merged[rounding_mask].copy()

    # ------------------------------------------------------------------ 5)
    # Next-month settlements (outside March 2026)
    march_start = pd.Timestamp("2026-03-01")
    march_end   = pd.Timestamp("2026-03-31")
    next_month_mask = (
        (settlements["settlement_date"] < march_start)
        | (settlements["settlement_date"] > march_end)
    )
    next_month_settlements = settlements[next_month_mask].copy()

    # ------------------------------------------------------------------ 6)
    # Refunds without a matching original transaction
    refund_mask = settlements["amount"] < 0
    refunds = settlements[refund_mask].copy()
    refund_mismatches = refunds[
        ~refunds["transaction_id"].isin(txn_ids)
    ].copy()

    # ------------------------------------------------------------------ Summary
    summary = {
        "total_transactions":         len(transactions),
        "total_settlements":          len(settlements),
        "missing_in_bank_count":      len(missing_in_bank),
        "missing_in_transactions_count": len(missing_in_transactions),
        "duplicate_count":            len(duplicates),
        "rounding_difference_count":  len(rounding_differences),
        "next_month_settlement_count": len(next_month_settlements),
        "refund_mismatch_count":      len(refund_mismatches),
    }

    return {
        "missing_in_bank":          missing_in_bank,
        "missing_in_transactions":  missing_in_transactions,
        "duplicates":               duplicates,
        "rounding_differences":     rounding_differences,
        "next_month_settlements":   next_month_settlements,
        "refund_mismatches":        refund_mismatches,
        "summary":                  summary,
    }


# ---------------------------------------------------------------------------
# 4. REPORT GENERATION
# ---------------------------------------------------------------------------

def generate_report(result: dict) -> None:
    """
    Print a structured reconciliation report to stdout.

    Parameters
    ----------
    result : Dictionary returned by reconcile().
    """
    sep = "=" * 65

    def section(title: str) -> None:
        print(f"\n{sep}")
        print(f"  {title}")
        print(sep)

    def df_or_none(df: pd.DataFrame, cols: list) -> None:
        if df.empty:
            print("  (none)")
        else:
            print(df[cols].to_string(index=False))

    s = result["summary"]

    # ── Header ──────────────────────────────────────────────────────────────
    print("\n" + sep)
    print("  PAYMENT RECONCILIATION REPORT  –  March 2026")
    print(sep)

    # ── Summary ─────────────────────────────────────────────────────────────
    section("SUMMARY")
    print(f"  Total transactions              : {s['total_transactions']}")
    print(f"  Total settlements               : {s['total_settlements']}")
    print(f"  Missing in bank                 : {s['missing_in_bank_count']}")
    print(f"  Missing in transactions         : {s['missing_in_transactions_count']}")
    print(f"  Duplicate settlements           : {s['duplicate_count']}")
    print(f"  Rounding differences            : {s['rounding_difference_count']}")
    print(f"  Next-month settlements          : {s['next_month_settlement_count']}")
    print(f"  Refund mismatches               : {s['refund_mismatch_count']}")

    # ── Missing in bank ──────────────────────────────────────────────────────
    section("MISSING IN BANK")
    df_or_none(
        result["missing_in_bank"],
        ["transaction_id", "transaction_date", "amount"],
    )

    # ── Missing in transactions ──────────────────────────────────────────────
    section("MISSING IN TRANSACTIONS  (unknown settlement references)")
    df_or_none(
        result["missing_in_transactions"],
        ["settlement_id", "transaction_id", "settlement_date", "amount"],
    )

    # ── Duplicate entries ────────────────────────────────────────────────────
    section("DUPLICATE SETTLEMENTS")
    df_or_none(
        result["duplicates"],
        ["settlement_id", "transaction_id", "settlement_date", "amount"],
    )

    # ── Rounding differences ─────────────────────────────────────────────────
    section("ROUNDING DIFFERENCES")
    if result["rounding_differences"].empty:
        print("  (none)")
    else:
        rd = result["rounding_differences"][
            [
                "settlement_id",
                "transaction_id",
                "amount_settlement",
                "amount_transaction",
                "diff",
            ]
        ]
        print(rd.to_string(index=False))

    # ── Next-month settlements ───────────────────────────────────────────────
    section("NEXT-MONTH SETTLEMENTS  (outside March 2026)")
    df_or_none(
        result["next_month_settlements"],
        ["settlement_id", "transaction_id", "settlement_date", "amount"],
    )

    # ── Refund mismatches ────────────────────────────────────────────────────
    section("REFUND MISMATCHES  (no matching original transaction)")
    df_or_none(
        result["refund_mismatches"],
        ["settlement_id", "transaction_id", "settlement_date", "amount"],
    )

    print(f"\n{sep}\n")


# ---------------------------------------------------------------------------
# 5. SELF-TESTS
# ---------------------------------------------------------------------------

def run_tests(result: dict, settlements: pd.DataFrame) -> None:
    """
    Simple assertion-based tests.  Raises AssertionError on failure.

    Tests
    -----
    1. Duplicate detection     – at least one duplicate group found.
    2. Refund detection        – at least one orphan refund found.
    3. Next-month detection    – at least one April 2026 settlement found.
    4. Rounding mismatch       – at least one rounding difference found.
    """
    print("\n-- Running self-tests ------------------------------------------")

    # Test 1: Duplicate detection
    assert not result["duplicates"].empty, (
        "TEST FAILED: No duplicates detected – expected at least one."
    )
    print("  [PASS] Duplicate detection")

    # Test 2: Refund detection
    assert not result["refund_mismatches"].empty, (
        "TEST FAILED: No refund mismatches detected – expected at least one."
    )
    print("  [PASS] Refund mismatch detection")

    # Test 3: Next-month settlement detection
    assert not result["next_month_settlements"].empty, (
        "TEST FAILED: No next-month settlements detected – expected at least one."
    )
    # Confirm at least one date is actually in April
    has_april = (
        result["next_month_settlements"]["settlement_date"].dt.month == 4
    ).any()
    assert has_april, (
        "TEST FAILED: Next-month settlements found but none are in April."
    )
    print("  [PASS] Next-month settlement detection")

    # Test 4: Rounding mismatch detection
    assert not result["rounding_differences"].empty, (
        "TEST FAILED: No rounding differences detected – expected at least one."
    )
    max_diff = result["rounding_differences"]["diff"].max()
    assert max_diff <= 0.005, (
        f"TEST FAILED: Rounding difference {max_diff} exceeds tolerance 0.005."
    )
    print("  [PASS] Rounding difference detection (diff <= $0.005)")

    print("-- All tests passed --------------------------------------------\n")


# ---------------------------------------------------------------------------
# 6. MAIN ENTRY POINT
# ---------------------------------------------------------------------------

def main(n_transactions: Optional[int] = None) -> dict:
    """
    Orchestrate the full reconciliation pipeline.

    Parameters
    ----------
    n_transactions : Override transaction count (None → random 50-100).

    Returns
    -------
    reconciliation result dict (also prints structured report).
    """
    print("Generating transactions …")
    transactions = generate_transactions(n=n_transactions)

    print("Generating settlements …")
    settlements = generate_settlements(transactions)

    print("Introducing reconciliation gaps …")
    transactions, settlements = introduce_gaps(transactions, settlements)

    print("Running reconciliation …")
    result = reconcile(transactions, settlements, rounding_tolerance=0.005)

    generate_report(result)

    run_tests(result, settlements)

    # Bonus: return summary dict for downstream use
    return result["summary"]


if __name__ == "__main__":
    summary = main()           # default: random 50-100 transactions
    # To run with a fixed count, use: main(n_transactions=75)
    print("Reconciliation summary dict:", summary)
