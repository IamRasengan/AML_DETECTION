"""Synthetic AML dataset generator.

Generating our own synthetic dataset ensures the demo runs end-to-end with zero
external API dependencies, with documented schema/fields per the hackathon rules.

Schema (transactions.csv):
- txn_id         : unique transaction id
- timestamp      : ISO 8601 timestamp
- from_account   : originating account id (synthetic)
- to_account     : destination account id (synthetic)
- amount         : transaction amount in USD
- currency       : ISO 4217 currency code
- payment_type   : WIRE / TRANSFER / CASH_OUT / CASH_IN / DEBIT / PAYMENT
- is_laundering  : 0 = normal, 1 = suspicious (ground-truth label)
- typology       : one of [normal, structuring, smurfing, layering, fan_out, fan_in, cycle, rapid_cashout, round_amounts, velocity, off_hours]

Generation logic:
1. Pick 200 customer accounts. Each account has a normal "baseline" behaviour
   (avg transactions/day, typical amount, currency, working window).
2. 95% of transactions are generated from a normal distribution. 5% are
   anomalies injected with one of the typologies above, each tagged as
   is_laundering=1.
3. We deliberately keep the suspicious rate around ~3% so the demo visibly
   shows flagged transactions in the UI without being degenerate.

Run:  python -m app.synthetic_data --out data/transactions.csv --rows 8000
"""
from __future__ import annotations

import argparse
import json
import random
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import numpy as np


CURRENCIES = ["USD", "EUR", "GBP", "INR", "AED"]
PAYMENT_TYPES = ["WIRE", "TRANSFER", "CASH_OUT", "CASH_IN", "DEBIT", "PAYMENT"]
TYPOLOGIES = [
    "normal",
    "structuring",
    "smurfing",
    "layering",
    "fan_out",
    "fan_in",
    "cycle",
    "rapid_cashout",
    "round_amounts",
    "velocity",
    "off_hours",
]


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def generate_dataset(rows: int = 8000, n_accounts: int = 200, seed: int = 42) -> pd.DataFrame:
    random.seed(seed)
    np.random.seed(seed)

    accounts = [f"C{idx:05d}" for idx in range(1, n_accounts + 1)]

    # Per-account baseline profile
    profiles = {}
    for acc in accounts:
        profiles[acc] = {
            "txns_per_day": np.clip(np.random.gamma(1.5, 1.2), 0.2, 8),
            "mean_amount": max(100.0, np.random.lognormal(5.5, 1.2)),
            "std_amount": max(50.0, np.random.lognormal(4.0, 0.8)),
            "currency": np.random.choice(CURRENCIES, p=[0.45, 0.25, 0.10, 0.15, 0.05]),
            "pref_payment": np.random.choice(
                PAYMENT_TYPES, p=[0.18, 0.27, 0.20, 0.15, 0.10, 0.10]
            ),
            "p_off_hours": 0.02,
        }

    start_date = datetime(2026, 1, 1, tzinfo=None)
    end_date = start_date + timedelta(days=120)

    ts_at = start_date
    dataset = []
    cnt_normal = 0
    cnt_laundering = 0
    target_laundering = int(rows * 0.05)

    while cnt_normal + cnt_laundering < rows:
        ts_at = ts_at + timedelta(seconds=int(np.random.exponential(scale=1800)))
        if ts_at >= end_date:
            ts_at = start_date + timedelta(hours=int(np.random.randint(0, 2400)))

        # Decide typology per transaction
        is_laundering = 0
        typology = "normal"

        need_more_laundering = cnt_laundering < target_laundering
        # If we still need laundering cases, roll the dice with higher probability
        # Each batch samples ~5% typologies.
        if need_more_laundering and random.random() < (target_laundering - cnt_laundering) / max(1, rows - cnt_normal - cnt_laundering) * 6:
            typology = random.choice([t for t in TYPOLOGIES if t != "normal"])
            is_laundering = 1
        else:
            cnt_normal += 1
            typology = "normal"

        sender = random.choice(accounts)
        receiver = random.choice(accounts)
        if receiver == sender:
            receiver = random.choice([a for a in accounts if a != sender])

        prof = profiles[sender]

        # Normal amount/time sampling
        amount = abs(np.random.normal(prof["mean_amount"], prof["std_amount"]))
        hour = ts_at.hour
        minute = ts_at.minute
        ts = ts_at

        # Inject typology-specific patterns
        if typology == "structuring":
            # Amounts $9000-$9999 (just below $10000 reporting)
            amount = float(random.uniform(9000.0, 9999.0))
            hour = random.choice([9, 10, 11, 14, 15])

        elif typology == "smurfing":
            # Multiple recipients sending to a small set of accounts in a short window
            smurf_targets = accounts[:max(1, len(accounts) // 10)]
            receiver = random.choice(smurf_targets)
            amount = float(random.uniform(800.0, 4500.0))
            hour = random.choice([10, 14, 16])

        elif typology == "layering":
            # Sender fanning out money to many counterparties
            receiver = random.choice([a for a in accounts if a != sender] or accounts)
            amount = float(random.uniform(15000.0, 250000.0))
            hour = random.choice([3, 23, 2])

        elif typology == "fan_out":
            receiver = random.choice(accounts)
            amount = float(random.uniform(8000.0, 75000.0))
            hour = random.choice([12, 14, 16])

        elif typology == "fan_in":
            senders_slice = accounts[:max(1, len(accounts) // 10)]
            recvs_slice = accounts[int(len(accounts) * 0.7):] or accounts
            sender = random.choice(senders_slice)
            receiver = random.choice(recvs_slice)
            amount = float(random.uniform(5000.0, 40000.0))
            hour = random.choice([9, 11])

        elif typology == "cycle":
            # Closing the loop: small fixed ring of 3-5 accounts
            sample_size = min(3, len(accounts))
            ring = random.sample(accounts, sample_size)
            sender = ring[0]
            receiver = ring[1 if sample_size > 1 else 0]
            amount = float(random.uniform(5000.0, 30000.0))

        elif typology == "rapid_cashout":
            cashout_slice = accounts[int(len(accounts) * 0.5):int(len(accounts) * 0.75)] or accounts
            sender = random.choice(cashout_slice)
            receiver = random.choice(accounts)
            amount = float(random.uniform(40000.0, 200000.0))
            # Cash withdrawal within 6h of inbound
            ts = ts_at + timedelta(hours=random.randint(1, 6))

        elif typology == "round_amounts":
            amount = float(random.choice([10000.0, 20000.0, 50000.0, 100000.0]) * random.choice([1, 2, 3]))

        elif typology == "velocity":
            sender = random.choice(accounts)
            receiver = random.choice(accounts)
            amount = float(np.random.normal(2000.0, 500.0))
            # Burst check happens in feature engineering

        elif typology == "off_hours":
            sender = random.choice(accounts)
            receiver = random.choice(accounts)
            amount = float(random.uniform(3000.0, 25000.0))
            hour = random.choice([2, 3, 4, 5, 23, 0])
            ts = ts_at.replace(hour=hour)

        # Reassign ts.hour (replace for off-hours)
        ts_final = ts if hour == ts_at.hour else ts.replace(hour=hour)

        dataset.append(
            {
                "txn_id": f"T{len(dataset) + 1:07d}",
                "timestamp": _iso(ts_final),
                "from_account": sender,
                "to_account": receiver,
                "amount": round(amount, 2),
                "currency": prof["currency"],
                "payment_type": (
                    prof["pref_payment"]
                    if typology == "normal"
                    else random.choice(PAYMENT_TYPES)
                ),
                "is_laundering": is_laundering,
                "typology": typology,
            }
        )

        if is_laundering == 1:
            cnt_laundering += 1

    df = pd.DataFrame(dataset)
    df = df.sort_values("timestamp").reset_index(drop=True)
    df["txn_id"] = [f"T{i + 1:07d}" for i in range(len(df))]
    return df


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=str, default="data/transactions.csv")
    parser.add_argument("--rows", type=int, default=8000)
    parser.add_argument("--accounts", type=int, default=200)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    df = generate_dataset(rows=args.rows, n_accounts=args.accounts, seed=args.seed)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_path, index=False)
    print(f"Wrote {len(df):,} rows -> {out_path}")
    print(f"  laundering freq: {df['is_laundering'].mean():.2%}")
    print(f"  typology counts:\n{df['typology'].value_counts()}")


if __name__ == "__main__":
    main()
