"""Feature engineering tool callable from the agent."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

import pandas as pd

from .. import config
from ..ml.features import feature_engineer, save_features, load_features, summarize_for_explainability


def run_feature_engineering(
    df: pd.DataFrame,
    persist_path: Optional[str | Path] = None,
) -> dict:
    """Compute AML features (transaction + account-level)."""
    tx, acc = feature_engineer(df)
    if persist_path is None:
        persist_path = config.FEATURES_PARQUET
    save_features(tx, acc, persist_path)

    summary = {
        "tx_features_n_rows": int(len(tx)),
        "account_features_n_rows": int(len(acc)),
        "tx_feature_columns": list(tx.columns),
        "account_feature_columns": list(acc.columns),
        "sample_account_features": acc.head(3).to_dict(orient="records"),
    }
    return summary


def load_engineered_features(path: Optional[str | Path] = None):
    """Safe loader for cached engineered features."""
    if path is None:
        path = config.FEATURES_PARQUET
    if not Path(path).exists():
        return None, None
    return load_features(path)
