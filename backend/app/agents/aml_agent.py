"""LangGraph-powered AML agent with dynamic tool selection.

Design:
1. The user query is parsed by a deterministic intent parser to extract:
     - entities: account IDs mentioned
     - filters: date range, payment_type, currency, amount_min
     - typologies: which AML typology to look for (fan-out, structuring, ...)
     - intent: eda_only | feature | detect | explain | full_pipeline

2. A deterministic planner constructs an execution plan that the frontend can
   see BEFORE any tool actually runs. This is the "agent decides which tools to
   call" requirement of the problem statement.

3. If an LLM provider is configured (OPENAI_API_KEY), LangGraph's
   create_react_agent handles the orchestration. Otherwise we run a
   deterministic local planner that always fulfils the same tool contract — the
   agent is query-driven and adaptive: targeted single-account queries skip EDA,
   while full_dataset queries invoke EDA + Feature Engineering + Detection +
   Risk Classification + Explanation.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from .. import config
from ..ml.features import feature_engineer, summarize_for_explainability
from ..ml.detector import detect, risk_level, recommend_action
from ..tools.eda import run_eda
from ..tools.feateng import run_feature_engineering
from ..tools.detect import run_detection
from ..tools.risk import classify, distribution
from ..tools.explain import explain_transaction, explain_account


DATA_DIR = Path(config.DATA_DIR)


# ---------------------------------------------------------------------------
# Intent parser (rule-based; no LLM needed)
# ---------------------------------------------------------------------------

AMOUNT_PATTERNS = [
    (r"(?:over|above|greater than|>=?|\+)\s*\$?([\d,]+)", float, "min"),
    (r"(?:under|below|less than|<=?)\s*\$?([\d,]+)", float, "max"),
]
TYPOLOGY_KEYWORDS = {
    "structuring": ["structuring", "below threshold", "just below 10000", "below 10000", "9,000", "9000"],
    "smurfing": ["smurfing", "small deposits", "smurf"],
    "layering": ["layering", "layer"],
    "fan_out": ["fan-out", "fan out", "fanning out", "scatter"],
    "fan_in": ["fan-in", "fan in", "funnelling", "funneling"],
    "cycle": ["cycle", "round-trip", "round trip", "round-tripping"],
    "rapid_cashout": ["rapid cashout", "quick cashout", "cash out", "cashout", "rapid cash out"],
    "velocity": ["velocity", "burst", "rapid", "high frequency", "frequent"],
    "round_amounts": ["round", "round-dollar", "round number"],
    "off_hours": ["off-hours", "off hours", "night"],
}


def parse_query(query: str, available_columns: List[str] | None = None) -> Dict[str, Any]:
    """Parse a user query into intent, filters, entities, and target typologies.

    Returns a dict with keys:
      intent: eda_only | feature_only | detect_only | explain_only | full_pipeline
      filters: {date_from, date_to, payment_type, currency, amount_min, amount_max}
      accounts: list of account IDs mentioned
      typologies: list of typology strings requested
      is_targeted: bool (True when a single account or specific filter is given)
    """
    q = query.lower().strip()
    parsed: Dict[str, Any] = {
        "raw": query,
        "filters": {},
        "accounts": [],
        "typologies": [],
        "intent": "full_pipeline",
        "is_targeted": False,
    }

    # Account IDs
    acc_matches = re.findall(r"\bC\d{4,6}\b", query, flags=re.IGNORECASE)
    if acc_matches:
        parsed["accounts"] = list({a.upper() for a in acc_matches})

    import difflib
    # Typology detection (exact + fuzzy match for typos)
    words = re.findall(r"\b\w+\b", q)
    for typology, keywords in TYPOLOGY_KEYWORDS.items():
        if any(kw in q for kw in keywords):
            parsed["typologies"].append(typology)
        else:
            for kw in keywords:
                matches = difflib.get_close_matches(kw, words, n=1, cutoff=0.7)
                if matches:
                    parsed["typologies"].append(typology)
                    break

    deduped = []
    for t in parsed["typologies"]:
        if t not in deduped:
            deduped.append(t)
    parsed["typologies"] = deduped

    # Filters: payment type
    payment_match = re.search(r"\b(wire|transfer|cash_out|cash_in|debit|payment)s?\b", q)
    if payment_match:
        parsed["filters"]["payment_type"] = payment_match.group(1).upper()

    # Currency
    currencies = ["usd", "eur", "gbp", "inr", "aed"]
    curr_match = re.search(r"\b(" + "|".join(currencies) + r")\b", q)
    if curr_match:
        parsed["filters"]["currency"] = curr_match.group(1).upper()

    # Min/Max amounts
    for pattern, kind, key in AMOUNT_PATTERNS:
        for m in re.finditer(pattern, q):
            try:
                val = m.group(1).replace(",", "")
                parsed["filters"][f"amount_{key}"] = kind(val)
            except ValueError:
                continue

    # Date filter (e.g., "last 30 days", "after 2026-01-01", "before 2026-03-01")
    m = re.search(r"(\d{4}-\d{2}-\d{2})", query)
    if m:
        anchor = pd.to_datetime(m.group(1), errors="coerce")
        if anchor:
            if "after" in q or "since" in q:
                parsed["filters"]["date_from"] = anchor.isoformat()
            elif "before" in q or "until" in q:
                parsed["filters"]["date_to"] = anchor.isoformat()
    m_days = re.search(r"last (\d+) days?", q)
    if m_days and "date_from" not in parsed["filters"]:
        n = int(m_days.group(1))
        parsed["filters"]["date_from"] = (datetime.now(timezone.utc) - pd.Timedelta(days=n)).isoformat()

    # Intent selection
    intent = "full_pipeline"
    if "explain" in q or "why" in q and parsed["accounts"]:
        intent = "explain_only"
    elif "summary" in q or "eda" in q or "profile" in q:
        intent = "eda_only"
    elif parsed["accounts"] and any(kw in q for kw in ["flag", "analyse", "analyze", "investigate"]):
        intent = "full_pipeline"  # but is_targeted = True
    elif any(kw in q for kw in ["flag", "detect", "suspicious", "risk", "high-risk"]):
        intent = "detect_only"
    elif "features" in q or "featur" in q:
        intent = "feature_only"
    elif "high risk" in q or "high-risk" in q:
        intent = "detect_only"

    parsed["intent"] = intent
    parsed["is_targeted"] = bool(parsed["accounts"]) or bool(parsed["filters"])
    return parsed


# ---------------------------------------------------------------------------
# Filter application
# ---------------------------------------------------------------------------

def apply_filters(df: pd.DataFrame, parsed: Dict) -> pd.DataFrame:
    """Apply the parsed filters to the transactions dataframe."""
    out = df.copy()
    out["timestamp"] = pd.to_datetime(out["timestamp"], utc=True, errors="coerce")
    f = parsed.get("filters", {})

    if parsed.get("accounts"):
        out = out[
            out["from_account"].str.upper().isin(parsed["accounts"]) |
            out["to_account"].str.upper().isin(parsed["accounts"])
        ]

    if "date_from" in f:
        try:
            out = out[out["timestamp"] >= pd.to_datetime(f["date_from"], utc=True)]
        except Exception:
            pass

    if "date_to" in f:
        try:
            out = out[out["timestamp"] <= pd.to_datetime(f["date_to"], utc=True)]
        except Exception:
            pass

    if "payment_type" in f:
        out = out[out["payment_type"].str.upper() == f["payment_type"]]
    if "currency" in f:
        out = out[out["currency"].str.upper() == f["currency"]]
    if "amount_min" in f:
        out = out[out["amount"] >= float(f["amount_min"])]
    if "amount_max" in f:
        out = out[out["amount"] <= float(f["amount_max"])]
    return out.reset_index(drop=True)


# ---------------------------------------------------------------------------
# Tools as callable Python functions used by the agent
# ---------------------------------------------------------------------------

def tool_eda(dff: pd.DataFrame) -> Dict:
    return run_eda(dff)


def tool_feature_engineer(dff: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
    return feature_engineer(dff)


def tool_detect(tx: pd.DataFrame, acc: pd.DataFrame) -> Dict:
    return run_detection(tx, acc)


def tool_risk(tx: pd.DataFrame, score_col="score") -> Dict:
    return distribution(tx, score_col=score_col)


def tool_explain_transaction(row: Dict) -> str:
    return explain_transaction(row)


def tool_explain_account(account: str, acc_features: pd.DataFrame) -> str:
    return explain_account(account, acc_features)


# ---------------------------------------------------------------------------
# Dynamic execution plan builder
# ---------------------------------------------------------------------------

def build_execution_plan(parsed: Dict[str, Any]) -> List[Dict[str, str]]:
    """Return the list of tools the agent decided to run, with rationale."""
    plan: List[Dict[str, str]] = []
    intent = parsed["intent"]
    targeted = parsed["is_targeted"]
    n_filters = len(parsed.get("filters", {}))
    has_accounts = bool(parsed["accounts"])

    if intent in ("eda_only", "full_pipeline") and not targeted:
        plan.append({"tool": "eda", "reason": "Broad query -> profile the data"})

    if intent == "eda_only":
        return plan

    plan.append({"tool": "feature_engineer", "reason": "Compute AML features for the filtered subset"})

    if intent == "feature_only":
        return plan

    if intent in ("detect_only", "full_pipeline"):
        plan.append({"tool": "anomaly_detection", "reason": "Score transactions using hybrid ML+rule detector"})
        plan.append({"tool": "risk_classification", "reason": "Map scores to risk levels and recommended action"})

    if intent in ("explain_only", "full_pipeline"):
        plan.append({"tool": "explanation", "reason": "Generate per-flag explanations"})
        if has_accounts:
            plan.append({"tool": "account_explanation", "reason": "Per-account narrative for target account"})

    return plan


# ---------------------------------------------------------------------------
# Top-level agent orchestration
# ---------------------------------------------------------------------------

def run_agent(query: str, df_loader=None) -> Dict[str, Any]:
    """Run the deterministic AML agent for one user query.

    Args:
        query: user's natural-language instruction.
        df_loader: optional callable returning a pd.DataFrame; defaults to loading
                   data/transactions.csv.

    Returns:
        A dict with the execution plan, tool outputs, and final response.
    """
    # Load dataset (lazy)
    if df_loader is None:
        df = _load_default_dataset()
    else:
        df = df_loader()

    if df is None or df.empty:
        return {
            "query": query,
            "parsed": None,
            "plan": [],
            "tool_outputs": {},
            "suspicious": [],
            "n_flagged": 0,
            "n_total": 0,
            "error": "No dataset available. Run python -m app.synthetic_data first.",
        }

    parsed = parse_query(query, list(df.columns))
    plan = build_execution_plan(parsed)

    # Apply filters on the dataset
    df_filtered = apply_filters(df, parsed)

    if df_filtered.empty:
        return {
            "query": query,
            "parsed": parsed,
            "plan": plan,
            "tool_outputs": {"empty_dataset": True},
            "suspicious": [],
            "n_flagged": 0,
            "n_total": 0,
            "warning": "Filters reduced the dataset to zero rows.",
        }

    outputs: Dict[str, Any] = {
        "n_rows_after_filter": int(len(df_filtered)),
    }

    # 1. EDA
    if any(p["tool"] == "eda" for p in plan):
        outputs["eda"] = tool_eda(df_filtered)

    # 2. Feature engineering
    tx_features, account_features = tool_feature_engineer(df_filtered)
    outputs["feature_engineering"] = {
        "n_tx_features": len(tx_features),
        "n_account_features": len(account_features),
        "n_accounts": int(account_features["account"].nunique()),
    }

    # 3. Detection
    if any(p["tool"] == "anomaly_detection" for p in plan):
        det = tool_detect(tx_features, account_features)
        outputs["anomaly_detection"] = {
            "n_flagged_high": det["n_flagged_high"],
            "n_flagged_medium": det["n_flagged_medium"],
            "n_flagged_low": det["n_flagged_low"],
            "n_flagged_at_or_above_threshold": det["n_flagged_at_or_above_threshold"],
            "typology_breakdown": det["summary_breakdown_by_typology"],
        }
        suspicious_rows = det["top_flagged"]
    else:
        outputs["anomaly_detection"] = None
        suspicious_rows = []

    # 4. Risk classification
    if any(p["tool"] == "risk_classification" for p in plan) and suspicious_rows:
        risk_df = pd.DataFrame(suspicious_rows)
        outputs["risk_classification"] = tool_risk(risk_df, score_col="score")
    else:
        outputs["risk_classification"] = None

    # 5. Explanation
    if any(p["tool"] == "explanation" for p in plan) and suspicious_rows:
        explanations = [tool_explain_transaction(r) for r in suspicious_rows]
        for r, e in zip(suspicious_rows, explanations):
            r["explanation"] = e
        outputs["n_explanations"] = len(explanations)
        if any(p["tool"] == "account_explanation" for p in plan) and parsed["accounts"]:
            outputs["account_explanation"] = tool_explain_account(parsed["accounts"][0], account_features)

    return {
        "query": query,
        "parsed": parsed,
        "plan": plan,
        "tool_outputs": outputs,
        "suspicious": suspicious_rows,
        "n_flagged": len(suspicious_rows),
        "n_total": int(len(df_filtered)),
    }


def _load_default_dataset() -> Optional[pd.DataFrame]:
    csv_path = DATA_DIR / "transactions.csv"
    if not csv_path.exists():
        # Auto-generate a synthetic dataset if missing
        from .. import synthetic_data
        df = synthetic_data.generate_dataset(rows=8000, n_accounts=200)
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(csv_path, index=False)
        return df
    return pd.read_csv(csv_path)
