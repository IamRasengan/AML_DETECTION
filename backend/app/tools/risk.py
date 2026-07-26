"""Risk classification tool: scorable thresholds + escalation recommendation."""
from __future__ import annotations

from typing import List

import pandas as pd


THRESHOLDS = {"low": 0.30, "medium": 0.60, "high": 0.85}


def classify(df: pd.DataFrame, score_col: str = "score") -> pd.DataFrame:
    """Annotate risk_level and recommended action in place."""
    cats = []
    actions = []
    for s in df[score_col]:
        if s >= THRESHOLDS["high"]:
            cats.append("high")
            actions.append("report")
        elif s >= THRESHOLDS["medium"]:
            cats.append("medium")
            actions.append("review")
        else:
            cats.append("low")
            actions.append("monitor")
    df = df.copy()
    df["risk_level"] = cats
    df["action"] = actions
    return df


def distribution(df: pd.DataFrame, score_col: str = "score") -> dict:
    """Risk level distribution for a flagged dataframe."""
    if score_col not in df.columns:
        return {"low": 0, "medium": 0, "high": 0, "n_total": 0}
    out = classify(df, score_col)
    return {
        "low": int((out["risk_level"] == "low").sum()),
        "medium": int((out["risk_level"] == "medium").sum()),
        "high": int((out["risk_level"] == "high").sum()),
        "n_total": int(len(out)),
        "actions": {
            "monitor": int((out["action"] == "monitor").sum()),
            "review": int((out["action"] == "review").sum()),
            "report": int((out["action"] == "report").sum()),
        },
    }
