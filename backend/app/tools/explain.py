"""Explanation tool: turns flags and SHAP outputs into natural-language reasons.

Two modes:
1. Per-transaction explanation: brief natural-language reason for the flag.
2. Per-Account narrative: a short paragraph summarising account features.

This module is deterministic and requires NO external LLM API — so the demo
works offline. If an LLM is configured in the env, the agent could optionally
augment these reasons.
"""
from __future__ import annotations

from typing import List

import pandas as pd

from .. import config


SHAP_FEATURE_LABELS = {
    "amount": "transaction amount (USD)",
    "amount_log": "log-sized transaction amount",
    "txn_hour": "time of day",
    "txn_is_off_hours": "off-banking-hours timing",
    "near_threshold": "amount just below $10,000 reporting threshold",
    "is_large": "large-amount flag (>= $10,000)",
    "is_round_amount": "round-dollar amount",
    "amount_zscore": "amount deviation vs customer's typical activity",
    "velocity_24h": "transaction velocity within 24 hours",
}


def _join_phrase(items: List[str]) -> str:
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    if len(items) == 2:
        return f"{items[0]} and {items[1]}"
    return ", ".join(items[:-1]) + ", and " + items[-1]


def explain_transaction(row: dict) -> str:
    """Build a human-readable explanation for a single flagged transaction.

    row dict keys (case-insensitive lookup): txn_id, from_account, to_account,
    amount, payment_type, detected_typologies, shap_top, risk_level, score.
    """
    def g(key, default=""):
        for k, v in row.items():
            if k.lower() == key.lower():
                return v
        return default

    typs = g("detected_typologies", [])
    typs = typs if isinstance(typs, list) else [typs]
    shap_top = g("shap_top", {})
    shap_top = shap_top if isinstance(shap_top, dict) else {}
    risk = g("risk_level", "low").lower()
    score = float(g("score", 0.0))
    amount = float(g("amount", 0.0))
    currency = g("currency", "USD")
    payment = g("payment_type", "")
    sender = g("from_account", "?")
    receiver = g("to_account", "?")
    txn_id = g("txn_id", "?")

    parts = []
    parts.append(f"Transaction {txn_id} from {sender} to {receiver} for {amount:,.2f} {currency} via {payment}.")

    if typs:
        typ_phrases = [config.TYPOLOGY_DESCRIPTIONS.get(t, t.replace("_", " ")) for t in typs]
        parts.append(
            f"The agent classified this as {risk.upper()} risk (score={score:.2f}) "
            f"because it matches: " + _join_phrase(typ_phrases) + "."
        )
    else:
        parts.append(
            f"This transaction carries a {risk} risk (score={score:.2f}). "
            "The detector flagged unusual amount or timing relative to the customer's baseline."
        )

    if shap_top:
        top_shap = sorted(shap_top.items(), key=lambda x: -abs(x[1]))[:3]
        bits = []
        for feat, val in top_shap:
            label = SHAP_FEATURE_LABELS.get(feat, feat.replace("_", " "))
            sign = "raised" if val >= 0 else "lowered"
            bits.append(f"{label} ({sign} the score by {abs(val):.3f})")
        if bits:
            parts.append("Top contributing factors: " + _join_phrase(bits) + ".")

    return " ".join(parts)


def explain_account(account: str, acc_features: pd.DataFrame) -> str:
    """Build a longer narrative for a single account."""
    matching = acc_features[acc_features["account"] == account]
    if matching.empty:
        return f"Account {account} has no derived features in the current run."
    r = matching.iloc[0].to_dict()
    n_sent = int(r.get("n_txns_sent", 0))
    n_recv = int(r.get("n_txns_recv", 0))
    total_sent = float(r.get("total_sent_usd", 0))
    total_recv = float(r.get("total_recv_usd", 0))
    uniq_recip = float(r.get("n_unique_recipients", 0))
    uniq_senders = float(r.get("n_unique_senders", 0))
    fan_out = float(r.get("fan_out_ratio", 0))
    fan_in = float(r.get("fan_in_ratio", 0))
    off_hours = float(r.get("off_hours_pct", 0))
    near_thr = float(r.get("near_threshold_pct", 0))
    burst = int(r.get("max_burst_24h", 1))

    bits = [
        f"Account {account} sent {n_sent} transactions totalling ${total_sent:,.2f} "
        f"to {uniq_recip:.0f} unique recipients, and received {n_recv} inbound "
        f"payments totalling ${total_recv:,.2f}.",
    ]
    if fan_out >= 0.5 and uniq_recip >= 10:
        bits.append(
            f"It disperses funds to many counterparties (fan_out ratio = {fan_out:.2f}), "
            "which is a layering signal."
        )
    if fan_in >= 0.5 and uniq_senders >= 10:
        bits.append(
            f"It receives funds from multiple senders (fan_in = {fan_in:.2f}), "
            "a funnel-account indicator."
        )
    if off_hours >= 0.20:
        bits.append(
            f"{off_hours*100:.1f}% of its activity occurs outside normal banking hours."
        )
    if near_thr >= 0.10:
        bits.append(
            f"{near_thr*100:.1f}% of its transactions are amounts in the $9,000-$9,999 band "
            "(structuring signal)."
        )
    if burst >= 5:
        bits.append(
            f"It showed a burst of {burst} transactions in a 24-hour window (velocity alert)."
        )
    if len(bits) == 1:
        bits.append("No strong typology signals were detected for this account.")
    return " ".join(bits)
