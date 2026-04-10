"""
tests.py
--------
Simple assertion-based tests for the reconciliation pipeline.

Each test verifies that a specific gap type was correctly detected
by the reconciler.  Raises AssertionError with a descriptive message
on failure; prints [PASS] on success.

Tests
-----
  1. Duplicate detection          – duplicates DataFrame is non-empty.
  2. Refund mismatch detection    – refund_mismatches DataFrame is non-empty.
  3. Next-month detection         – next_month_settlements has April dates.
  4. Rounding mismatch detection  – rounding_differences is non-empty and
                                    all diffs are within the 0.005 tolerance.
"""

import pandas as pd


def run_tests(result: dict) -> None:
    """
    Execute all four reconciliation self-tests.

    Parameters
    ----------
    result : Dictionary returned by reconciler.reconcile().

    Raises
    ------
    AssertionError if any test fails.
    """
    print("\n-- Running self-tests ------------------------------------------")

    # ------------------------------------------------------------------
    # Test 1: Duplicate detection
    # ------------------------------------------------------------------
    assert not result["duplicates"].empty, (
        "TEST FAILED: No duplicates detected -- expected at least one."
    )
    print("  [PASS] Duplicate detection")

    # ------------------------------------------------------------------
    # Test 2: Refund mismatch detection
    # ------------------------------------------------------------------
    assert not result["refund_mismatches"].empty, (
        "TEST FAILED: No refund mismatches detected -- expected at least one."
    )
    print("  [PASS] Refund mismatch detection")

    # ------------------------------------------------------------------
    # Test 3: Next-month settlement detection
    #   Also confirms at least one detected date is actually in April.
    # ------------------------------------------------------------------
    assert not result["next_month_settlements"].empty, (
        "TEST FAILED: No next-month settlements detected -- expected at least one."
    )
    has_april = (
        result["next_month_settlements"]["settlement_date"].dt.month == 4
    ).any()
    assert has_april, (
        "TEST FAILED: Next-month settlements found but none fall in April."
    )
    print("  [PASS] Next-month settlement detection")

    # ------------------------------------------------------------------
    # Test 4: Rounding mismatch detection
    #   Checks existence AND that every diff is within the 0.005 tolerance.
    # ------------------------------------------------------------------
    assert not result["rounding_differences"].empty, (
        "TEST FAILED: No rounding differences detected -- expected at least one."
    )
    max_diff = result["rounding_differences"]["diff"].max()
    assert max_diff <= 0.005, (
        f"TEST FAILED: Rounding diff {max_diff:.6f} exceeds tolerance 0.005."
    )
    print(f"  [PASS] Rounding difference detection (max diff = ${max_diff:.4f})")

    print("-- All tests passed --------------------------------------------\n")
