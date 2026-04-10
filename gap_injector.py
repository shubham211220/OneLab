"""
gap_injector.py
---------------
Deliberately introduces four types of reconciliation gaps into the
settlements dataset so the reconciler has real issues to detect.

Gap types injected
------------------
  a) Next-month settlement  – one settlement date pushed into April 2026.
  b) Rounding difference    – one settlement amount is off by $0.004
                               (within the 0.005 rounding tolerance).
  c) Duplicate settlement   – one transaction settled twice.
  d) Orphan refund          – negative-amount settlement with no matching
                               transaction_id.
"""

import random
import uuid

import pandas as pd


def introduce_gaps(
    transactions: pd.DataFrame,
    settlements: pd.DataFrame,
    seed: int = 99,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Mutate the settlements DataFrame to inject all four gap types.

    Parameters
    ----------
    transactions : Original transactions DataFrame (unchanged).
    settlements  : Settlements DataFrame to modify.
    seed         : Random seed for reproducibility.

    Returns
    -------
    (transactions, settlements) tuple — settlements contains injected gaps.
    """
    random.seed(seed)
    settlements  = settlements.copy()
    transactions = transactions.copy()

    # Track indices already used so we never modify the same row twice
    used_indices: set = set()

    def pick_index(df: pd.DataFrame) -> int:
        """Choose a random index not yet used."""
        available = [i for i in df.index if i not in used_indices]
        idx = random.choice(available)
        used_indices.add(idx)
        return idx

    # ------------------------------------------------------------------
    # Gap (a): Next-month settlement
    #   Push one settlement's date into April 2026.
    # ------------------------------------------------------------------
    idx_a = pick_index(settlements)
    settlements.loc[idx_a, "settlement_date"] = pd.Timestamp("2026-04-02")

    # ------------------------------------------------------------------
    # Gap (b): Rounding difference
    #   Add $0.004 to one settlement — below the 0.005 tolerance so it
    #   is flagged as a rounding artefact, not a large discrepancy.
    #   We deliberately skip round() to keep the raw float difference.
    # ------------------------------------------------------------------
    idx_b = pick_index(settlements)
    original_amt = settlements.loc[idx_b, "amount"]
    settlements.loc[idx_b, "amount"] = original_amt + 0.004

    # ------------------------------------------------------------------
    # Gap (c): Duplicate settlement
    #   Copy one row and give the copy a fresh settlement_id.
    # ------------------------------------------------------------------
    idx_c = pick_index(settlements)
    dup_row = settlements.loc[idx_c].copy()
    dup_row["settlement_id"] = str(uuid.uuid4())
    settlements = pd.concat(
        [settlements, pd.DataFrame([dup_row])],
        ignore_index=True,
    )

    # ------------------------------------------------------------------
    # Gap (d): Orphan refund
    #   Add a negative settlement whose transaction_id exists nowhere
    #   in the transactions table.
    # ------------------------------------------------------------------
    orphan_refund = {
        "settlement_id":   str(uuid.uuid4()),
        "transaction_id":  str(uuid.uuid4()),   # made-up — will not match
        "settlement_date": pd.Timestamp("2026-03-15"),
        "amount":          -round(random.uniform(10.00, 500.00), 2),
    }
    settlements = pd.concat(
        [settlements, pd.DataFrame([orphan_refund])],
        ignore_index=True,
    )

    # Store gap metadata in DataFrame attributes for test assertions
    settlements.attrs["gap_next_month_idx"] = idx_a
    settlements.attrs["gap_rounding_idx"]   = idx_b
    settlements.attrs["gap_duplicate_idx"]  = idx_c
    settlements.attrs["gap_orphan_txn_id"]  = orphan_refund["transaction_id"]

    return transactions, settlements
