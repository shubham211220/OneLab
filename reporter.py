"""
reporter.py
-----------
Formats and prints the final reconciliation report to stdout.

Each section is printed only when relevant data exists.
Sections printed:
  - Header & summary counts
  - Missing in bank
  - Missing in transactions
  - Duplicate settlements
  - Rounding differences
  - Next-month settlements
  - Refund mismatches
"""

import pandas as pd


# Width of every section separator line
_SEP_WIDTH = 65


def _sep() -> str:
    return "=" * _SEP_WIDTH


def _section(title: str) -> None:
    """Print a titled section separator."""
    print(f"\n{_sep()}")
    print(f"  {title}")
    print(_sep())


def _print_df(df: pd.DataFrame, cols: list[str]) -> None:
    """Print a DataFrame subset, or '(none)' when empty."""
    if df.empty:
        print("  (none)")
    else:
        print(df[cols].to_string(index=False))


def generate_report(result: dict) -> None:
    """
    Print a structured reconciliation report to stdout.

    Parameters
    ----------
    result : Dictionary returned by reconciler.reconcile().
    """
    s = result["summary"]

    # ------------------------------------------------------------------
    # Header
    # ------------------------------------------------------------------
    print(f"\n{_sep()}")
    print("  PAYMENT RECONCILIATION REPORT  -  March 2026")
    print(_sep())

    # ------------------------------------------------------------------
    # Summary counts
    # ------------------------------------------------------------------
    _section("SUMMARY")
    print(f"  Total transactions              : {s['total_transactions']}")
    print(f"  Total settlements               : {s['total_settlements']}")
    print(f"  Missing in bank                 : {s['missing_in_bank_count']}")
    print(f"  Missing in transactions         : {s['missing_in_transactions_count']}")
    print(f"  Duplicate settlements           : {s['duplicate_count']}")
    print(f"  Rounding differences            : {s['rounding_difference_count']}")
    print(f"  Next-month settlements          : {s['next_month_settlement_count']}")
    print(f"  Refund mismatches               : {s['refund_mismatch_count']}")

    # ------------------------------------------------------------------
    # Section 1 – Missing in bank
    # ------------------------------------------------------------------
    _section("MISSING IN BANK")
    _print_df(
        result["missing_in_bank"],
        ["transaction_id", "transaction_date", "amount"],
    )

    # ------------------------------------------------------------------
    # Section 2 – Missing in transactions
    # ------------------------------------------------------------------
    _section("MISSING IN TRANSACTIONS  (unknown settlement references)")
    _print_df(
        result["missing_in_transactions"],
        ["settlement_id", "transaction_id", "settlement_date", "amount"],
    )

    # ------------------------------------------------------------------
    # Section 3 – Duplicate settlements
    # ------------------------------------------------------------------
    _section("DUPLICATE SETTLEMENTS")
    _print_df(
        result["duplicates"],
        ["settlement_id", "transaction_id", "settlement_date", "amount"],
    )

    # ------------------------------------------------------------------
    # Section 4 – Rounding differences
    #   Show both amounts and the computed diff for easy comparison.
    # ------------------------------------------------------------------
    _section("ROUNDING DIFFERENCES")
    if result["rounding_differences"].empty:
        print("  (none)")
    else:
        rd = result["rounding_differences"][[
            "settlement_id",
            "transaction_id",
            "amount_settlement",
            "amount_transaction",
            "diff",
        ]]
        print(rd.to_string(index=False))

    # ------------------------------------------------------------------
    # Section 5 – Next-month settlements
    # ------------------------------------------------------------------
    _section("NEXT-MONTH SETTLEMENTS  (outside March 2026)")
    _print_df(
        result["next_month_settlements"],
        ["settlement_id", "transaction_id", "settlement_date", "amount"],
    )

    # ------------------------------------------------------------------
    # Section 6 – Refund mismatches
    # ------------------------------------------------------------------
    _section("REFUND MISMATCHES  (no matching original transaction)")
    _print_df(
        result["refund_mismatches"],
        ["settlement_id", "transaction_id", "settlement_date", "amount"],
    )

    print(f"\n{_sep()}\n")
