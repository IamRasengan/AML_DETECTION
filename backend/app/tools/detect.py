"""Anomaly detection tool: runs the hybrid detector + ML model."""
from __future__ import annotations

from typing import Dict, List, Optional

import pandas as pd

from ..ml.detector import detect, risk_level, recommend_action, save_model, load_model
from .feateng import load_engineered_features


def run_detection(
    tx_features: pd.DataFrame,
    account_features: pd.DataFrame,
    min_score: float = 0.0,
    top_n: int = 50,
) -> dict:
    """Run hybrid ML+rule detection and return suspicious rows.

    Returns:
      {
        "n_flagged_high": int,
        "n_flagged_medium": int,
        "n_flagged_low": int,
        "n_flagged_total": int,
        "top_flagged": [ ... ],  # up to top_n suspicious transactions
        "model_trained": bool,
      }
    """
    from .. import config
    df, model = detect(tx_features, account_features)
    save_model(model, config.MODEL_PATH)
    full = df.copy()
    flagged_df = df[df["score"] >= max(0.05, min_score)].head(top_n).reset_index(drop=True)

    # Build serialisable top-suspicious list
    top_rows = []
    for _, row in flagged_df.iterrows():
        top_rows.append({
            "txn_id": str(row.get("txn_id", "")),
            "timestamp": str(row.get("timestamp", "")),
            "from_account": str(row.get("from_account", "")),
            "to_account": str(row.get("to_account", "")),
            "amount": float(row.get("amount", 0.0)),
            "currency": str(row.get("currency", "")),
            "payment_type": str(row.get("payment_type", "")),
            "score": float(row.get("score", 0.0)),
            "ml_score": float(row.get("ml_score", 0.0) if "ml_score" in row else 0.0),
            "rule_score": float(row.get("rule_score_final", 0.0)),
            "risk_level": str(row.get("risk_level", "low")),
            "detected_typologies": list(row.get("detected_typologies", [])),
            "shap_top": dict(row.get("shap_top", {})),
            "action": str(row.get("action", "monitor")),
            "typology_label": str(row.get("typology", "")) if "typology" in row else "",
            "is_laundering": int(row.get("is_laundering", 0)) if "is_laundering" in row else 0,
        })

    summary = {
        "n_total": int(len(full)),
        "n_flagged_high": int((full["risk_level"] == "high").sum()),
        "n_flagged_medium": int((full["risk_level"] == "medium").sum()),
        "n_flagged_low": int((full["risk_level"] == "low").sum()),
        "n_flagged_at_or_above_threshold": int(len(flagged_df)),
        "summary_breakdown_by_typology": _typology_breakdown(full),
        "top_flagged": top_rows,
    }
    return summary


def _typology_breakdown(df: pd.DataFrame) -> dict:
    out = {}
    for typs in df["detected_typologies"]:
        if not typs:
            continue
        for t in typs:
            out[t] = out.get(t, 0) + 1
    return {k: int(v) for k, v in out.items()}
