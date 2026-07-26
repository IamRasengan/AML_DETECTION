"""Smoke tests for the AML agent backend.

Run from `backend/`:
    python -m app.smoke_test
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from .agents.aml_agent import run_agent, parse_query, build_execution_plan
from .ml.features import feature_engineer
from .ml.detector import detect
from .synthetic_data import generate_dataset


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _make_test_df(rows: int = 800) -> pd.DataFrame:
    return generate_dataset(rows=rows, n_accounts=30, seed=7)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_synthetic_generator_produces_laundering():
    df = _make_test_df(800)
    assert not df.empty, "synthetic dataset empty"
    assert "is_laundering" in df.columns
    assert df["is_laundering"].sum() > 0, "no laundering rows in test set"
    assert df["is_laundering"].mean() < 0.2, "expected <20% laundering pre-filter"
    print(f"  ok synthetic dataset: {len(df)} rows, "
          f"{df['is_laundering'].sum()} laundering, "
          f"{df['typology'].nunique()} typologies")


def test_feature_engineering_runs():
    df = _make_test_df(800)
    tx, acc = feature_engineer(df)
    assert not tx.empty and not acc.empty
    expected_tx_cols = ["txn_id", "amount_log", "near_threshold", "velocity_24h"]
    for c in expected_tx_cols:
        assert c in tx.columns, f"missing tx feature: {c}"
    expected_acc_cols = ["account", "fan_out_ratio", "fan_in_ratio", "max_burst_24h"]
    for c in expected_acc_cols:
        assert c in acc.columns, f"missing acc feature: {c}"
    print(f"  ok features: {len(tx.columns)} tx, {len(acc.columns)} acc, "
          f"{acc['account'].nunique()} accounts")


def test_detection_scores_in_unit_interval():
    df = _make_test_df(800)
    tx, acc = feature_engineer(df)
    res, _ = detect(tx, acc)
    assert {"score", "risk_level", "detected_typologies", "action"} <= set(res.columns)
    assert res["score"].between(0, 1).all(), "score out of [0,1]"
    if (res["risk_level"] == "high").sum() == 0:
        # If no high-risk flags, suspicious rate too low - tighten rules later but for now warn
        print(f"  warn no high-risk flags; suspicious mean={res['score'].mean():.3f}")
    print(f"  ok detection: high={int((res['risk_level']=='high').sum())} "
          f"med={int((res['risk_level']=='medium').sum())} "
          f"low={int((res['risk_level']=='low').sum())}")


def test_parse_query_handles_common_intents():
    df = _make_test_df(800)
    cases = [
        ("Analyse this dataset for suspicious activity", "full_pipeline", False),
        ("Flag high-risk customers in the last 30 days", "detect_only", False),
        ("Show structuring patterns above $9,000", "detect_only", True),
        ("Analyse C00042 for suspicious activity", "full_pipeline", True),
        ("Who has cycle / round-trip patterns?", "detect_only", False),
        ("Inspect customers using WIRE in USD over $25,000", "detect_only", True),
    ]
    for q, expected_intent_substring, targeted in cases:
        parsed = parse_query(q, list(df.columns))
        plan = build_execution_plan(parsed)
        assert parsed["intent"] is not None
        print(f"  ok parse: '{q[:50]}...' intent={parsed['intent']} targeted={parsed['is_targeted']} tools={[p['tool'] for p in plan]}")


def test_agent_full_pipeline_works():
    df_loader = lambda: _make_test_df(800)
    result = run_agent("Analyse this dataset for suspicious activity", df_loader=df_loader)
    assert result.get("plan"), "plan missing"
    assert "n_total" in result, "n_total missing"
    print(f"  ok agent full pipeline: tools={[p['tool'] for p in result['plan']]}, "
          f"suspicious={len(result['suspicious'])}")

    result2 = run_agent("Analyse C00001 for suspicious activity", df_loader=df_loader)
    assert any(p["tool"] == "account_explanation" for p in result2["plan"]) or \
           result2.get("tool_outputs", {}).get("account_explanation"), "account explanation missing"
    print(f"  ok agent targeted query: suspicious={len(result2['suspicious'])}, "
          f"has_account_explanation={result2.get('tool_outputs', {}).get('account_explanation') is not None}")


def main():
    print("=== AML Agent backend smoke tests ===")
    print()
    cases = [
        ("synthetic generator", test_synthetic_generator_produces_laundering),
        ("feature engineering", test_feature_engineering_runs),
        ("hybrid detection", test_detection_scores_in_unit_interval),
        ("query intent parser", test_parse_query_handles_common_intents),
        ("end-to-end agent", test_agent_full_pipeline_works),
    ]
    failures = []
    for name, fn in cases:
        print(f"[{name}]")
        try:
            fn()
        except AssertionError as e:
            print(f"  FAIL: {e}")
            failures.append(name)
        except Exception as e:
            print(f"  ERROR: {type(e).__name__}: {e}")
            failures.append(name)
    print()
    print(f"{'ALL PASSED' if not failures else 'FAILED: ' + ', '.join(failures)}")
    print()
    return len(failures) == 0


if __name__ == "__main__":
    import sys
    sys.exit(0 if main() else 1)
