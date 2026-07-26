"""Feature engineering service.

Pure function module: given a transactions DataFrame, compute account-level +
transaction-level features used by both the rule layer and the ML model.

All functions are stateless and idempotent — the agent can call them on any
filtered subset of transactions.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Tuple

import numpy as np
import pandas as pd


ALERT_THRESHOLD = 10_000  # USD reporting threshold for structuring detection


def ensure_schema(df: pd.DataFrame) -> pd.DataFrame:
    """Coerce raw CSV into a typed dataframe."""
    out = df.copy()
    out["timestamp"] = pd.to_datetime(out["timestamp"], utc=True, errors="coerce")
    # Drop rows with missing timestamp (data quality)
    out = out.dropna(subset=["timestamp"]).reset_index(drop=True)
    for col in ["from_account", "to_account", "currency", "payment_type", "typology"]:
        if col in out.columns:
            out[col] = out[col].astype(str)
    for col in ["amount", "is_laundering"] if "is_laundering" in out.columns else ["amount"]:
        if col in out.columns:
            out[col] = pd.to_numeric(out[col], errors="coerce")
    return out


def feature_engineer(df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Engineer account- and transaction-level features.

    Returns (tx_features_df, account_features_df).

    Transaction features:
      - txn_hour               : hour of transaction
      - txn_day_of_week        : day of week
      - txn_is_off_hours       : 1 if hour in 0-5 or 23
      - near_threshold         : 1 if 9000 <= amount < 10000
      - is_large               : 1 if amount >= 10000
      - amount_log             : log1p(amount)
      - is_round               : 1 if amount mod 1000 == 0
      - amount_zscore          : customer-amount deviation (vs from_account mean)
      - velocity_24h           : count of sender's txns in 24h window

    Account features (one row per account):
      - n_txns_sent            : total outbound
      - n_txns_recv            : total inbound
      - total_sent_usd         : sum sent
      - total_recv_usd         : sum received
      - n_unique_recipients    : distinct outbound destinations
      - n_unique_senders       : distinct inbound sources
      - mean_amount_sent       : mean sender amount
      - std_amount_sent        : std sender amount
      - max_amount_sent        : max sender amount
      - fan_out_ratio          : n_unique_recipients / n_txns_sent
      - fan_in_ratio           : n_unique_senders / n_txns_recv
      - sent_recv_ratio        : total_sent_usd / (total_recv_usd + 1)
      - off_hours_pct          : off-hours transaction share
      - round_amount_pct       : round-amount share
      - near_threshold_pct     : structuring share
      - cash_out_ratio         : CASH_OUT usage
      - reciprocal_pairs       : back-and-forth counterparties count
      - max_burst_24h          : max txns in 24h window
    """
    df = ensure_schema(df)

    # ----- Transaction-level features -----
    tx = df.copy()
    tx["txn_hour"] = tx["timestamp"].dt.hour
    tx["txn_day_of_week"] = tx["timestamp"].dt.dayofweek
    tx["txn_is_off_hours"] = ((tx["txn_hour"] < 6) | (tx["txn_hour"] >= 23)).astype(int)
    tx["near_threshold"] = ((tx["amount"] >= 9000) & (tx["amount"] < 10000)).astype(int)
    tx["is_large"] = (tx["amount"] >= 10000).astype(int)
    tx["is_round_amount"] = (tx["amount"] % 1000 == 0).astype(int) & (tx["amount"] > 0)
    tx["amount_log"] = np.log1p(tx["amount"])

    # Per-sender rolling 24h velocity is computed after sort
    tx = tx.sort_values("timestamp").reset_index(drop=True)
    # Build a per-sender rolling count of transactions in the prior 24h
    sender_groups = tx.groupby("from_account")
    counts = []
    for sender, group in sender_groups:
        times = group["timestamp"].values
        ts_index = group.index.values
        for idx, current_t in zip(ts_index, times):
            # Count txns for this sender within 24h preceding (inclusive)
            lb = current_t - np.timedelta64(24, "h")
            cnt = int(((times >= lb) & (times <= current_t)).sum())
            counts.append((idx, cnt))
    velocity_map = {idx: cnt for idx, cnt in counts}
    tx["velocity_24h"] = tx.index.map(lambda i: velocity_map.get(i, 1)).astype(int)

    # Per-from-account zscore of amount
    sender_stats = tx.groupby("from_account")["amount"].agg(["mean", "std"])
    sender_stats.columns = ["sender_mean", sender_stats.columns[1] if len(sender_stats.columns) > 1 else "sender_std"]
    sender_stats = sender_stats.reset_index()
    # Handle empty std (single-row account)
    if "sender_std" in sender_stats.columns:
        sender_stats["sender_std"] = sender_stats["sender_std"].replace({0.0: np.nan, np.nan: np.nan}).fillna(0.01)
    else:
        sender_stats["sender_std"] = 0.01
    tx = tx.merge(sender_stats, on="from_account", how="left")
    tx["amount_zscore"] = ((tx["amount"] - tx["sender_mean"]) / tx["sender_std"]).fillna(0)

    # ----- Account-level aggregations -----
    sent_grp = tx.groupby("from_account")
    recv_grp = tx.groupby("to_account")
    sent_df = (sent_grp
        .agg(
            n_txns_sent=("txn_id", "count"),
            total_sent_usd=("amount", "sum"),
            mean_amount_sent=("amount", "mean"),
            std_amount_sent=("amount", "std"),
            max_amount_sent=("amount", "max"),
            n_unique_recipients=("to_account", "nunique"),
            off_hours_sent=("txn_is_off_hours", "mean"),
            round_amount_sent=("is_round_amount", "mean"),
            near_threshold_sent=("near_threshold", "mean"),
            cash_out_sent=("payment_type", lambda s: (s == "CASH_OUT").mean()),
        )
    ).reset_index().rename(columns={"from_account": "account"})

    recv_df = (recv_grp
        .agg(
            n_txns_recv=("txn_id", "count"),
            total_recv_usd=("amount", "sum"),
            n_unique_senders=("from_account", "nunique"),
        )
    ).reset_index().rename(columns={"to_account": "account"})

    acc = sent_df.merge(recv_df, on="account", how="outer").fillna(0)

    # Derived ratios
    acc["fan_out_ratio"] = acc["n_unique_recipients"] / acc["n_txns_sent"].replace({0: np.nan})
    acc["fan_in_ratio"] = acc["n_unique_senders"] / acc["n_txns_recv"].replace({0: np.nan})
    acc["sent_recv_ratio"] = acc["total_sent_usd"] / (acc["total_recv_usd"] + 1.0)

    # Reciprocal pairs: count counterparties where A->B AND B->A both exist
    sent_pairs = tx.groupby(["from_account", "to_account"]).size().reset_index(name="n")
    sent_pairs["pair"] = sent_pairs["from_account"] + "|" + sent_pairs["to_account"]
    reciprocal = []
    pair_set = set(sent_pairs["pair"])
    for _, row in sent_pairs.iterrows():
        a, b = row["from_account"], row["to_account"]
        if b + "|" + a in pair_set:
            reciprocal.append(a)
    reciprocal_series = pd.Series(reciprocal).value_counts()
    acc = acc.merge(
        reciprocal_series.rename("reciprocal_pairs").reset_index().rename(columns={"index": "account"}),
        on="account", how="left",
    )
    acc["reciprocal_pairs"] = acc["reciprocal_pairs"].fillna(0)

    # 24h burst (max txns in any 24h window per account)
    bursts = []
    for sender, group in sender_groups:
        times = group["timestamp"].sort_values().values
        if len(times) == 0:
            bursts.append((sender, 0))
            continue
        max_burst = 1
        left = 0
        for right in range(len(times)):
            while (times[right] - times[left]) > np.timedelta64(24, "h"):
                left += 1
            max_burst = max(max_burst, right - left + 1)
        bursts.append((sender, int(max_burst)))
    burst_df = pd.DataFrame(bursts, columns=["account", "max_burst_24h"])
    acc = acc.merge(burst_df, on="account", how="left")
    acc["max_burst_24h"] = acc["max_burst_24h"].fillna(1).astype(int)

    # Rename columns for ML matrix consistency
    acc = acc.rename(columns={
        "off_hours_sent": "off_hours_pct",
        "round_amount_sent": "round_amount_pct",
        "near_threshold_sent": "near_threshold_pct",
        "cash_out_sent": "cash_out_ratio",
    })
    acc["fan_out_ratio"] = acc["fan_out_ratio"].fillna(0)
    acc["fan_in_ratio"] = acc["fan_in_ratio"].fillna(0)

    return tx, acc


def save_features(tx_features: pd.DataFrame, account_features: pd.DataFrame, path: str | Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tx_features.to_parquet(path, index=False)
    # Save account features alongside
    acc_path = path.parent / "engineered_features_accounts.parquet"
    account_features.to_parquet(acc_path, index=False)


def load_features(path: str | Path) -> Tuple[pd.DataFrame, pd.DataFrame]:
    path = Path(path)
    tx_features = pd.read_parquet(path)
    acc_path = path.parent / "engineered_features_accounts.parquet"
    account_features = pd.read_parquet(acc_path)
    return tx_features, account_features


def summarize_for_explainability(acc_features: pd.DataFrame, account: str) -> dict:
    """Pull key features for one account for explanation tool."""
    row = acc_features[acc_features["account"] == account]
    if row.empty:
        return {"account": account, "found": False}
    r = row.iloc[0].to_dict()
    return {
        "account": account,
        "found": True,
        "n_txns_sent": int(r.get("n_txns_sent", 0)),
        "n_txns_recv": int(r.get("n_txns_recv", 0)),
        "total_sent_usd": float(r.get("total_sent_usd", 0)),
        "total_recv_usd": float(r.get("total_recv_usd", 0)),
        "n_unique_recipients": float(r.get("n_unique_recipients", 0)),
        "n_unique_senders": float(r.get("n_unique_senders", 0)),
        "fan_out_ratio": float(r.get("fan_out_ratio", 0)),
        "fan_in_ratio": float(r.get("fan_in_ratio", 0)),
        "sent_recv_ratio": float(r.get("sent_recv_ratio", 0)),
        "off_hours_pct": float(r.get("off_hours_pct", 0)),
        "round_amount_pct": float(r.get("round_amount_pct", 0)),
        "near_threshold_pct": float(r.get("near_threshold_pct", 0)),
        "cash_out_ratio": float(r.get("cash_out_ratio", 0)),
        "reciprocal_pairs": int(r.get("reciprocal_pairs", 0)),
        "max_burst_24h": int(r.get("max_burst_24h", 1)),
    }
