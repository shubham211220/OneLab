"""
main.py
-------
Entry point for the Payment Transaction Reconciliation Tool.

Pipeline
--------
  1. data_generator  -> generate_transactions()  Build base transaction data
  2. data_generator  -> generate_settlements()   Build settlement records
  3. gap_injector    -> introduce_gaps()          Inject reconciliation issues
  4. reconciler      -> reconcile()               Detect all mismatches
  5. reporter        -> generate_report()         Print structured report
  6. tests           -> run_tests()               Verify detection accuracy

Usage
-----
  python main.py                  # random 50-100 transactions
  python main.py --n 75           # fixed transaction count

Returns
-------
  Reconciliation summary dict (printed at the end).
"""

import argparse
from typing import Optional

from data_generator import generate_transactions, generate_settlements
from gap_injector    import introduce_gaps
from reconciler      import reconcile
from reporter        import generate_report
from tests           import run_tests


def run_pipeline(n_transactions: Optional[int] = None) -> dict:
    """
    Execute the full reconciliation pipeline end-to-end.

    Parameters
    ----------
    n_transactions : Number of transactions to generate.
                     If None, a random count between 50 and 100 is used.

    Returns
    -------
    Summary dict with all reconciliation counts.
    """
    print("Step 1/4 - Generating transactions ...")
    transactions = generate_transactions(n=n_transactions)

    print("Step 2/4 - Generating bank settlements ...")
    settlements  = generate_settlements(transactions)

    print("Step 3/4 - Injecting reconciliation gaps ...")
    transactions, settlements = introduce_gaps(transactions, settlements)

    print("Step 4/4 - Running reconciliation engine ...")
    result = reconcile(transactions, settlements, rounding_tolerance=0.005)

    # Print the human-readable report
    generate_report(result)

    # Run assertion-based self-tests
    run_tests(result)

    # Return summary dict for downstream use (bonus requirement)
    return result["summary"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Payment Transaction Reconciliation Tool"
    )
    parser.add_argument(
        "--n",
        type=int,
        default=None,
        metavar="COUNT",
        help="Number of transactions to generate (default: random 50-100)",
    )
    args = parser.parse_args()

    summary = run_pipeline(n_transactions=args.n)

    print("Reconciliation summary dict:")
    for key, value in summary.items():
        print(f"  {key:<35}: {value}")
