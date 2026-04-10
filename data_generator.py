"""
data_generator.py
-----------------
Responsible for generating synthetic payment transactions
and the corresponding bank settlement records.
"""

import random
import uuid
from datetime import date, timedelta
from typing import Optional

import pandas as pd


def generate_transactions(
    n: Optional[int] = None,
    seed: int = 42,
) -> pd.DataFrame:
    """
    Generate synthetic payment transactions for March 2026.

    Parameters
    ----------
    n    : Number of transactions (randomly chosen 50-100 if None).
    seed : Random seed for reproducibility.

    Returns
    -------
    pd.DataFrame  columns: transaction_id | transaction_date | amount
    """
    random.seed(seed)
    if n is None:
        n = random.randint(50, 100)

    march_start = date(2026, 3, 1)
    march_days  = 31  # March has 31 days

    records = []
    for _ in range(n):
        txn_id   = str(uuid.uuid4())
        txn_date = march_start + timedelta(days=random.randint(0, march_days - 1))
        amount   = round(random.uniform(1.00, 9999.99), 2)   # 2-dp amounts
        records.append({
            "transaction_id":   txn_id,
            "transaction_date": txn_date,
            "amount":           amount,
        })

    df = pd.DataFrame(records)
    df["transaction_date"] = pd.to_datetime(df["transaction_date"])
    return df.reset_index(drop=True)


def generate_settlements(
    transactions: pd.DataFrame,
    seed: int = 42,
) -> pd.DataFrame:
    """
    Generate bank settlements for every transaction with a 1-2 day delay.

    Parameters
    ----------
    transactions : DataFrame from generate_transactions().
    seed         : Random seed.

    Returns
    -------
    pd.DataFrame  columns: settlement_id | transaction_id | settlement_date | amount
    """
    random.seed(seed)
    records = []

    for _, row in transactions.iterrows():
        delay       = random.randint(1, 2)          # bank settles 1-2 days later
        settle_date = row["transaction_date"] + timedelta(days=delay)
        records.append({
            "settlement_id":   str(uuid.uuid4()),
            "transaction_id":  row["transaction_id"],
            "settlement_date": settle_date,
            "amount":          row["amount"],        # initially matches transaction
        })

    df = pd.DataFrame(records)
    df["settlement_date"] = pd.to_datetime(df["settlement_date"])
    return df.reset_index(drop=True)
