"""EDA tool: Loads a dataset, profiles distributions, missing values, typology counts.

Returns a structured dict the agent and frontend can both use.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from .. import config


def run_eda(df: pd.DataFrame, columns: list[str] | None = None) -> dict:
    """Return profiling stats for a transactions DataFrame."""
    df = df.copy()
    summary = {
        "n_rows": int(len(df)),
        "columns_in_query": columns or list(df.columns),
        "head_sample": df.head(5).to_dict(orient="records"),
    }
    # Missing values per column
    summary["missing_values"] = {
        col: int(df[col].isna().sum()) for col in df.columns if df[col].isna().sum() > 0
    }
    summary["missing_pct"] = {
        col: round(df[col].isna().mean() * 100, 4) for col in df.columns if df[col].isna().mean() > 0
    }
    # Numeric stats
    numeric = df.select_dtypes(include="number")
    summary["numeric_stats"] = numeric.describe().to_dict() if not numeric.empty else {}
    # Categorical
    summary["categorical_counts"] = {}
    for col in ["payment_type", "currency", "typology"]:
        if col in df.columns:
            vc = df[col].value_counts().head(8).to_dict()
            summary["categorical_counts"][col] = {str(k): int(v) for k, v in vc.items()}
    # Suspicious ratio baseline
    if "is_laundering" in df.columns:
        summary["is_laundering_pct"] = round(float(df["is_laundering"].mean() * 100), 3)
        summary["is_laundering_count"] = int(df["is_laundering"].sum())
    # Top 10 suspicious accounts (where is_laundering=1)
    if "from_account" in df.columns and "is_laundering" in df.columns:
        suspicious = df[df["is_laundering"] == 1]
        if not suspicious.empty:
            top_senders = suspicious["from_account"].value_counts().head(10).to_dict()
            summary["top_suspicious_senders"] = {str(k): int(v) for k, v in top_senders.items()}
    return summary
