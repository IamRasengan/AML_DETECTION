"""Hybrid anomaly detection engine.

Combines:
1. Rule-based typology detectors for structuring, fan-out/in, cycle, off-hours,
   round-amount, rapid_cashout, and velocity bursts.
2. LightGBM classifier on engineered features (handles imbalance via
   scale_pos_weight).
3. Optional SHAP explanations for each flag.

Returns a DataFrame with columns:
  - txn_id, account, score (0-1), risk_level (low/medium/high), detected_typologies, shap_top
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd

try:
    import lightgbm as lgb
    _HAS_LGB = True
except ImportError:
    _HAS_LGB = False
try:
    import shap
    _HAS_SHAP = True
except ImportError:
    _HAS_SHAP = False


from .. import config

RISK_LOW = config.RISK_THRESHOLDS["low"]
RISK_MED = config.RISK_THRESHOLDS["medium"]
RISK_HIGH = config.RISK_THRESHOLDS["high"]

_CACHED_MODEL = None
_CACHED_EXPLAINER = None
_CACHED_DATASET_HASH = None


def _rule_typologies(tx_features: pd.DataFrame) -> pd.DataFrame:
    """Run typology-specific rule detectors per row.

    Returns a copy of tx_features with extra columns:
      rule_structuring, rule_fan_out, rule_fan_in, rule_cycle, rule_off_hours,
      rule_round_amounts, rule_velocity, rule_rapid_cashout, rule_smurfing
    (each 0/1) and `rule_typologies` (list of detected typology strings).
    """
    df = tx_features.copy()

    # Structuring: 9000-9999 within 24h window of multiple transactions of the
    # same sender.
    df["rule_structuring"] = df["near_threshold"].astype(int)
    # If a sender has 2+ near_threshold txns in the dataset (24h enforced loosely)
    sender_threshold_counts = df.groupby("from_account")["near_threshold"].transform("sum")
    df.loc[(df["rule_structuring"] == 1) & (sender_threshold_counts >= 1), "rule_structuring"] = 1
    df.loc[sender_threshold_counts < 1, "rule_structuring"] = 0

    # Off-hours
    df["rule_off_hours"] = df["txn_is_off_hours"].astype(int)

    # Round-amounts for large amounts
    df["rule_round_amounts"] = ((df["is_round_amount"] == 1) & (df["amount"] >= 5000)).astype(int)

    # Velocity: more than 3 txns in 24h for the same sender
    df["rule_velocity"] = (df["velocity_24h"] >= 3).astype(int)

    # Smurfing: small amounts ($800-$4500) sent by accounts with fan-out pattern
    df["rule_smurfing"] = ((df["amount"] >= 800) & (df["amount"] <= 4500) & (df["velocity_24h"] >= 2)).astype(int)

    # Rapid_cashout heuristic — large CASH_OUT within 24h inbound
    df["rule_rapid_cashout"] = ((df["payment_type"] == "CASH_OUT") & (df["amount"] >= 40000)).astype(int)

    # Fan-out + fan-in + cycle typologies are account-level (computed downstream)
    for col in ("rule_fan_out", "rule_fan_in", "rule_cycle"):
        df[col] = 0

    # Build rule_typologies per row
    rule_cols = [
        "rule_structuring", "rule_off_hours", "rule_round_amounts",
        "rule_velocity", "rule_smurfing", "rule_rapid_cashout",
        "rule_fan_out", "rule_fan_in", "rule_cycle",
    ]
    def _typs(row):
        name_map = {
            "rule_structuring": "structuring",
            "rule_off_hours": "off_hours",
            "rule_round_amounts": "round_amounts",
            "rule_velocity": "velocity",
            "rule_smurfing": "smurfing",
            "rule_rapid_cashout": "rapid_cashout",
            "rule_fan_out": "fan_out",
            "rule_fan_in": "fan_in",
            "rule_cycle": "cycle",
        }
        out = []
        for c in rule_cols:
            if row[c] == 1:
                out.append(name_map[c])
        return out
    df["rule_typologies"] = df.apply(_typs, axis=1)
    return df


def _account_rules(account_features: pd.DataFrame) -> pd.DataFrame:
    df = account_features.copy()
    # Fan-out: many recipients / high fan_out_ratio
    df["rule_fan_out"] = ((df["n_unique_recipients"] >= 15) & (df["fan_out_ratio"] >= 0.5)).astype(int)
    # Fan-in: many senders / high fan_in_ratio
    df["rule_fan_in"] = ((df["n_unique_senders"] >= 15) & (df["fan_in_ratio"] >= 0.5)).astype(int)
    # Cycle: nonzero reciprocal pairs and moderate size
    df["rule_cycle"] = ((df["reciprocal_pairs"] >= 2)).astype(int)
    # Velocity: max_burst_24h high
    df["rule_velocity_acc"] = (df["max_burst_24h"] >= 5).astype(int)
    return df


def _combine_rule_score(tx_with_rules: pd.DataFrame, account_typs: pd.DataFrame) -> pd.DataFrame:
    """Combine transaction-level and account-level rule signals into a rule_score."""
    by_account_typs = account_typs.set_index("account")[
        ["rule_fan_out", "rule_fan_in", "rule_cycle", "rule_velocity_acc"]
    ]
    # For each transaction, look up sender's account typology flags
    tx = tx_with_rules.copy()
    acc_typs_lookup = tx.merge(
        by_account_typs, left_on="from_account", right_index=True, how="left"
    )
    acc_typs_lookup["rule_fan_out_y"] = acc_typs_lookup["rule_fan_out_y"].fillna(0)
    acc_typs_lookup["rule_fan_in_y"] = acc_typs_lookup["rule_fan_in_y"].fillna(0)
    acc_typs_lookup["rule_cycle_y"] = acc_typs_lookup["rule_cycle_y"].fillna(0)
    acc_typs_lookup["rule_velocity_acc"] = acc_typs_lookup["rule_velocity_acc"].fillna(0)

    # Propagate account-level typologies to transactions from that account
    def _expand(row):
        typs = list(row["rule_typologies"])
        if row["rule_fan_out_y"] == 1 and "fan_out" not in typs:
            typs.append("fan_out")
        if row["rule_fan_in_y"] == 1 and "fan_in" not in typs:
            typs.append("fan_in")
        if row["rule_cycle_y"] == 1 and "cycle" not in typs:
            typs.append("cycle")
        if row["rule_velocity_acc"] == 1 and "velocity" not in typs:
            typs.append("velocity")
        return typs
    acc_typs_lookup["rule_typologies"] = acc_typs_lookup.apply(_expand, axis=1)
    # Reuse the tx-level columns
    acc_typs_lookup["rule_fan_out"] = acc_typs_lookup["rule_fan_out_y"]
    acc_typs_lookup["rule_fan_in"] = acc_typs_lookup["rule_fan_in_y"]
    acc_typs_lookup["rule_cycle"] = acc_typs_lookup["rule_cycle_y"]

    # Combine into rule_score: sum of (normalised) typology signals
    RULE_WEIGHTS = {
        "rule_structuring": 0.85,
        "rule_smurfing": 0.65,
        "rule_rapid_cashout": 0.80,
        "rule_off_hours": 0.35,
        "rule_round_amounts": 0.45,
        "rule_velocity": 0.50,
        "rule_fan_out": 0.70,
        "rule_fan_in": 0.70,
        "rule_cycle": 0.85,
        "rule_velocity_acc": 0.40,
    }
    rule_cols = list(RULE_WEIGHTS.keys())
    for c in rule_cols:
        if c not in acc_typs_lookup.columns:
            acc_typs_lookup[c] = 0
    acc_typs_lookup["rule_score"] = acc_typs_lookup[rule_cols].apply(
        lambda r: sum(r[c] * RULE_WEIGHTS[c] for c in rule_cols), axis=1
    )
    acc_typs_lookup["rule_score"] = acc_typs_lookup["rule_score"].clip(0.0, 1.0)
    return acc_typs_lookup.drop(columns=[
        "rule_fan_out_y", "rule_fan_in_y", "rule_cycle_y"
    ])


# ---------------------------------------------------------------------------
# LightGBM part
# ---------------------------------------------------------------------------

ML_FEATURES = [
    "amount", "amount_log", "txn_hour", "txn_is_off_hours",
    "near_threshold", "is_large", "is_round_amount", "amount_zscore",
    "velocity_24h", "txn_day_of_week",
]


def _prepare_ml_features(tx_features: pd.DataFrame) -> pd.DataFrame:
    X = tx_features[ML_FEATURES].copy()
    X = X.fillna(0)
    return X


def train_lightgbm(tx_features: pd.DataFrame) -> "lgb.LGBMClassifier" | None:
    """Train LightGBM if labelled data available, else return None."""
    if not _HAS_LGB or "is_laundering" not in tx_features.columns:
        return None
    X = _prepare_ml_features(tx_features)
    y = tx_features["is_laundering"].fillna(0).astype(int)
    # Skip training if no positive samples
    if y.sum() < 5:
        return None
    spw = (y == 0).sum() / max(1, (y == 1).sum())
    model = lgb.LGBMClassifier(
        n_estimators=80,
        max_depth=6,
        num_leaves=31,
        learning_rate=0.05,
        scale_pos_weight=float(spw),
        n_jobs=1,
        verbose=-1,
    )
    model.fit(X, y)
    return model


def predict_ml(model, tx_features: pd.DataFrame) -> np.ndarray:
    if model is None:
        return np.zeros(len(tx_features))
    X = _prepare_ml_features(tx_features)
    probs = model.predict_proba(X)
    if probs.shape[1] == 2:
        return probs[:, 1]
    return np.zeros(len(tx_features))


import hashlib

def get_dataset_hash(csv_path: str | Path | None = None) -> str:
    """Compute MD5 hash of the dataset file for cache validation."""
    if csv_path is None:
        csv_path = config.TRANSACTIONS_CSV
    p = Path(csv_path)
    if not p.exists():
        return ""
    hasher = hashlib.md5()
    with open(p, "rb") as f:
        hasher.update(f.read())
    return hasher.hexdigest()


def load_model_on_startup() -> bool:
    """Called from FastAPI lifespan startup to load or train LightGBM model once."""
    global _CACHED_MODEL, _CACHED_EXPLAINER, _CACHED_DATASET_HASH
    csv_hash = get_dataset_hash()
    hash_file = Path(config.DATA_DIR) / ".dataset_hash"
    
    if _HAS_LGB and Path(config.MODEL_PATH).exists():
        stored_hash = hash_file.read_text().strip() if hash_file.exists() else ""
        if stored_hash == csv_hash and csv_hash != "":
            _CACHED_MODEL = load_model(config.MODEL_PATH)
            _CACHED_DATASET_HASH = csv_hash
            if _HAS_SHAP and _CACHED_MODEL is not None:
                try:
                    _CACHED_EXPLAINER = shap.TreeExplainer(_CACHED_MODEL)
                except Exception:
                    _CACHED_EXPLAINER = None
            print("[startup] Loaded LightGBM model from cache.")
            return True
    return False


def explain_shap(model, tx_features: pd.DataFrame) -> List[Dict]:
    """Return top SHAP contributors per transaction using cached TreeExplainer."""
    global _CACHED_EXPLAINER
    if not _HAS_SHAP or model is None:
        return [{} for _ in range(len(tx_features))]
    X = _prepare_ml_features(tx_features)
    try:
        if _CACHED_EXPLAINER is None:
            _CACHED_EXPLAINER = shap.TreeExplainer(model)
        explainer = _CACHED_EXPLAINER
        shap_values = explainer.shap_values(X)
        if isinstance(shap_values, list) and len(shap_values) == 2:
            shap_arr = shap_values[1]
        elif isinstance(shap_values, np.ndarray) and shap_values.ndim == 3:
            shap_arr = shap_values[:, :, 1]
        else:
            shap_arr = shap_values
    except Exception:
        return [{} for _ in range(len(tx_features))]

    out = []
    for i in range(len(shap_arr)):
        vals = shap_arr[i]
        if np.allclose(vals, 0):
            out.append({})
            continue
        order = np.argsort(-np.abs(vals))[:5]
        out.append({ML_FEATURES[j]: float(vals[j]) for j in order})
    return out


def hybrid_score(ml_score: np.ndarray, rule_score: np.ndarray) -> np.ndarray:
    """Blended score using config weights ML_WEIGHT and RULE_WEIGHT."""
    blended = config.ML_WEIGHT * ml_score + config.RULE_WEIGHT * rule_score
    return np.clip(blended, 0.0, 1.0)


def risk_level(score: float) -> str:
    if score >= RISK_HIGH:
        return "high"
    if score >= RISK_MED:
        return "medium"
    return "low"


def recommend_action(risk: str, typologies: List[str]) -> str:
    """Recommend escalation action: monitor / review / report."""
    if risk == "high":
        return "report"
    if risk == "medium":
        return "review"
    severe_typologies = {"structuring", "cycle", "rapid_cashout", "layering"}
    if any(t in severe_typologies for t in typologies):
        return "review"
    return "monitor"


def detect(tx_features: pd.DataFrame, account_features: pd.DataFrame, train_now: bool = True):
    """Run the hybrid detection pipeline.

    Returns tuple (DataFrame with one row per transaction with score, risk, typologies, shap, action; model).
    """
    global _CACHED_MODEL, _CACHED_EXPLAINER, _CACHED_DATASET_HASH
    tx_with_rules = _rule_typologies(tx_features)
    acc_with_rules = _account_rules(account_features)
    tx_combined = _combine_rule_score(tx_with_rules, acc_with_rules)

    if _CACHED_MODEL is not None:
        model = _CACHED_MODEL
    elif train_now and "is_laundering" in tx_combined.columns:
        model = train_lightgbm(tx_combined)
        _CACHED_MODEL = model
        if _HAS_SHAP and model is not None:
            try:
                _CACHED_EXPLAINER = shap.TreeExplainer(model)
            except Exception:
                _CACHED_EXPLAINER = None
        # Save model and update dataset hash
        save_model(model, config.MODEL_PATH)
        csv_hash = get_dataset_hash()
        hash_file = Path(config.DATA_DIR) / ".dataset_hash"
        hash_file.parent.mkdir(parents=True, exist_ok=True)
        hash_file.write_text(csv_hash)
        _CACHED_DATASET_HASH = csv_hash
    else:
        model = None

    ml_score = predict_ml(model, tx_combined)
    shap_explanations = explain_shap(model, tx_combined)
    final = hybrid_score(ml_score, tx_combined["rule_score"].values)

    tx_combined["ml_score"] = ml_score
    tx_combined["rule_score_final"] = tx_combined["rule_score"]
    tx_combined["score"] = final
    tx_combined["risk_level"] = [risk_level(s) for s in final]
    tx_combined["detected_typologies"] = tx_combined["rule_typologies"]
    tx_combined["shap_top"] = shap_explanations
    tx_combined["action"] = tx_combined.apply(
        lambda r: recommend_action(r["risk_level"], r["detected_typologies"]), axis=1
    )

    keep = [
        "txn_id", "timestamp", "from_account", "to_account", "amount",
        "currency", "payment_type", "score", "ml_score", "rule_score_final",
        "risk_level", "detected_typologies", "shap_top", "action",
    ]
    extras = [c for c in ["is_laundering", "typology"] if c in tx_combined.columns]
    keep += extras
    return tx_combined[keep], model


def save_model(model, path: str | Path | None = None) -> None:
    if model is None:
        return
    if path is None:
        path = config.MODEL_PATH
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        model.booster_.save_model(str(p))
    except Exception:
        pass


def load_model(path: str | Path):
    if not _HAS_LGB:
        return None
    p = Path(path)
    if not p.exists():
        return None
    try:
        # Load as Booster and wrap in a callable that has predict_proba
        booster = lgb.Booster(model_file=str(p))
        
        class BoosterWrapper:
            def __init__(self, booster):
                self._booster = booster
                self._n_features = booster.num_feature()
            
            def predict_proba(self, X):
                # LightGBM Booster predict returns probabilities for binary classification
                probs = self._booster.predict(X)
                # For binary, return both classes: [1-p, p]
                return np.column_stack([1 - probs, probs])
        
        return BoosterWrapper(booster)
    except Exception:
        return None
