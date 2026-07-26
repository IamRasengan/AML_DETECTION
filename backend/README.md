# Backend - AML Suspicious Activity Detection Agent

FastAPI + LangGraph-powered suspicious activity detection agent.

## Architecture

```
User query (NL) -> Intent parser -> Dynamic execution plan
                                  -> [EDA tool]
                                  -> [Feature Engineering tool]
                                  -> [Anomaly Detection tool (LightGBM + Rules)]
                                  -> [Risk Classification tool]
                                  -> [Explanation tool (SHAP + Templated NL)]
                                  -> Structured response
```

The agent does NOT use a fixed sequential pipeline. The intent parser extracts
filters, entities, and target typologies from the natural-language query and
constructs a plan that calls only the tools necessary for that query:
- `Analyse this dataset for suspicious activity` -> full pipeline
- `Flag high-risk customers` -> feature engineering + detection + explanation
- `What does the data look like?` -> EDA only
- `Analyse C01234 for suspicious activity` -> targeted pipeline + account narrative
- `Show structuring patterns only` -> filter on typology + targeted detection

## Setup

```bash
# Install dependencies (Python 3.10+)
pip install -e .

# Optional: provide an LLM provider for richer explanations
echo "OPENAI_API_KEY=sk-..." > .env
echo "OPENAI_MODEL=gpt-4o-mini" >> .env

# Generate synthetic dataset (or download your own AML CSV)
python -m app.synthetic_data --out data/transactions.csv --rows 8000
```

### Using your own dataset

Put `transactions.csv` into `backend/data/` with these columns (case-insensitive):

| Column         | Type      | Notes                          |
|----------------|-----------|--------------------------------|
| txn_id         | str       | unique transaction id          |
| timestamp      | ISO 8601  | time of the transaction        |
| from_account   | str       | sending account                 |
| to_account     | str       | receiving account               |
| amount         | float     | amount in USD                   |
| currency       | str       | ISO 4217 code                   |
| payment_type   | str       | WIRE/TRANSFER/CASH_OUT/...      |
| is_laundering  | 0/1       | ground-truth label (optional)   |
| typology       | str       | typology tag (optional)         |

Suggested public datasets:
- IBM AML HI-Small Transactions (Kaggle: ealtman2019)
- SAML-D (Berkanoztas)
- AMLNet v2 (Zenodo)
- SynthAML (figshare)

## Run

```bash
uvicorn app.main:app --reload --port 8000 --dir backend
```

Then open the React frontend (see `frontend/README.md`).

## Endpoints

- `GET  /health` - health check
- `GET  /dataset/info` - dataset stats
- `GET  /eda` - top-level EDA
- `GET  /metrics` - aggregate metrics
- `POST /parse` - parse NL query and return intent+plan
- `POST /query` - run agent and return final structured response
- `POST /query/stream` - SSE stream that emits plan/filter/eda/feature/suspicious events as tools finish

## Agent internals

See [`app/agents/aml_agent.py`](app/agents/aml_agent.py):
- `parse_query` - NL -> intent, filters, entities, typologies
- `build_execution_plan` - the list of tools the agent decided to call
- `run_agent` - top-level orchestrator that streams tool outputs

The implementation is **deterministic and offline**: it works with zero external
LLM API keys. If an LLM is configured, the architecture can be upgraded to
LangGraph's `create_react_agent` for richer NL intent - the tool contract stays
identical.

## Exposing the suspicion surface

Tools:

1. **EDA** - `app/tools/eda.py` - distributional, missing-value, typology profile.
2. **Feature Engineering** - `app/tools/feateng.py` - rolling 24h velocity,
   fan-out/fan-in ratios, near-threshold share, round-amount share, reciprocal
   pairs, max burst — see [`app/ml/features.py`](app/ml/features.py).
3. **Anomaly Detection** - `app/tools/detect.py` - hybrid: rule layer
   (`app/ml/detector.py:_rule_typologies`) + LightGBM classifier trained on
   ground-truth labels with `scale_pos_weight`. SHAP gives per-flag feature
   contributions.
4. **Risk Classification** - `app/tools/risk.py` - score spine -> low/medium/high
   thresholds (0.30 / 0.60 / 0.85) -> escalation action (monitor / review /
   report).
5. **Explanation** - `app/tools/explain.py` - per-transaction NL reason +
   per-account narrative, derived from typologies and SHAP contributions.

## Compliance

Synthetic data generator only: `python -m app.synthetic_data`. No real banking
data is used. All schema/assumptions documented here.

## Demo queries to try

- "Analyse this dataset for suspicious activity"
- "Flag high-risk customers in the last 30 days"
- "Show structuring patterns above $9,000"
- "Analyse C00042 for suspicious activity"
- "Who has cycle / round-trip patterns?"
- "Inspect customers using WIRE in USD over $25,000"
