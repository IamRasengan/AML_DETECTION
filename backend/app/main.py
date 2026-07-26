"""FastAPI backend for the AML agent."""
from __future__ import annotations

import json
import logging
import re
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, Optional

import io
import pandas as pd
from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, field_validator
from starlette.middleware.base import BaseHTTPMiddleware

from . import config
from .agents.aml_agent import run_agent, parse_query, build_execution_plan, apply_filters
from .ml.features import feature_engineer
from .ml.detector import detect, load_model_on_startup
from .tools.eda import run_eda


logger = logging.getLogger("aml_agent.api")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

# ---------------------------------------------------------------------------
# Dataset Caching State
# ---------------------------------------------------------------------------
_CACHED_DF: pd.DataFrame | None = None
_LAST_MTIME: float = 0.0


def _get_dataset() -> pd.DataFrame:
    """Return cached DataFrame or refresh if file mtime changed."""
    global _CACHED_DF, _LAST_MTIME
    csv_path = Path(config.TRANSACTIONS_CSV)
    
    if not csv_path.exists():
        from .synthetic_data import generate_dataset
        df = generate_dataset(rows=8000, n_accounts=200)
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(csv_path, index=False)
        _CACHED_DF = df
        _LAST_MTIME = csv_path.stat().st_mtime if csv_path.exists() else 0.0
        return df

    current_mtime = csv_path.stat().st_mtime
    if _CACHED_DF is None or current_mtime != _LAST_MTIME:
        _CACHED_DF = pd.read_csv(csv_path)
        _LAST_MTIME = current_mtime
        logger.info(f"Loaded/Refreshed dataset cache ({len(_CACHED_DF)} rows)")
    
    return _CACHED_DF


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: preload dataset and model
    try:
        _get_dataset()
        loaded = load_model_on_startup()
        if loaded:
            logger.info("Loaded LightGBM model from startup cache.")
        else:
            logger.info("No cached model found; will train on first query.")
    except Exception as e:
        logger.warning(f"Startup initialization error: {e}")
    yield


app = FastAPI(
    title="AML Suspicious Activity Detection Agent",
    description="AI-powered agent that orchestrates EDA, feature engineering, "
                "anomaly detection, risk classification and explanation.",
    version="1.0.0",
    lifespan=lifespan,
)


class RequestIDMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4())[:8])
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response


app.add_middleware(RequestIDMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Models & Validation
# ---------------------------------------------------------------------------

class QueryRequest(BaseModel):
    text: str

    @field_validator("text")
    def validate_text(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Query text cannot be empty.")
        if len(s) > 2000:
            s = s[:2000]
        # Strip unprintable control characters
        s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", s)
        return s


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.get("/health")
def health() -> dict:
    return {"status": "ok", "version": "1.0.0"}


@app.get("/dataset/info")
def dataset_info() -> dict:
    """Return basic info about the dataset."""
    df = _get_dataset()
    nrows = len(df)
    typology_counts = (df.get("typology").value_counts().to_dict() if "typology" in df.columns else {})
    suspicious_pct = float(df["is_laundering"].mean()) if "is_laundering" in df.columns else None
    return {
        "n_rows": nrows,
        "n_columns": len(df.columns),
        "columns": list(df.columns),
        "typology_counts": typology_counts if isinstance(typology_counts, dict) else dict(typology_counts),
        "suspicious_pct": suspicious_pct,
    }


@app.post("/dataset/upload")
async def upload_dataset(file: UploadFile = File(...)) -> dict:
    """Upload custom transactions CSV dataset for AML analysis."""
    global _CACHED_DF, _LAST_MTIME
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only .csv files are supported.")
    
    contents = await file.read()
    try:
        df = pd.read_csv(io.BytesIO(contents))
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to parse CSV file: {str(e)}")

    # Ensure required columns exist
    req_cols = {"timestamp", "from_account", "to_account", "amount"}
    missing = req_cols - set(df.columns)
    if missing:
        raise HTTPException(
            status_code=400,
            detail=f"CSV missing required columns: {', '.join(missing)}. Required columns: timestamp, from_account, to_account, amount."
        )

    csv_path = Path(config.TRANSACTIONS_CSV)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(csv_path, index=False)

    _CACHED_DF = df
    _LAST_MTIME = csv_path.stat().st_mtime
    
    import app.ml.detector as det
    det._CACHED_MODEL = None
    det._CACHED_EXPLAINER = None

    return {
        "status": "success",
        "filename": file.filename,
        "n_rows": len(df),
        "n_accounts": int(df["from_account"].nunique()) if "from_account" in df.columns else 0,
        "columns": list(df.columns),
    }


@app.post("/parse")
def parse_endpoint(req: QueryRequest) -> dict:
    """Parse the NL query and return intent+plan without running tools."""
    parsed = parse_query(req.text, list(_get_dataset().columns))
    plan = build_execution_plan(parsed)
    return {"parsed": parsed, "plan": plan}


@app.get("/eda")
def eda_endpoint() -> dict:
    df = _get_dataset()
    return run_eda(df)


@app.post("/query")
def query_endpoint(req: QueryRequest) -> dict:
    """Run the agent and return the final structured result."""
    try:
        result = run_agent(req.text, df_loader=_get_dataset)
        return result
    except Exception as e:
        logger.exception("agent failure")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/query/stream")
def query_stream(req: QueryRequest) -> StreamingResponse:
    """Server-sent events: stream the agent's plan + per-tool outputs as they complete."""

    def gen():
        try:
            from datetime import datetime
            yield f"data: {json.dumps({'event':'start','ts': datetime.utcnow().isoformat()})}\n\n"

            # Parse + plan first
            parsed = parse_query(req.text, list(_get_dataset().columns))
            plan = build_execution_plan(parsed)
            yield f"data: {json.dumps({'event':'plan','plan': plan,'parsed': parsed})}\n\n"

            # Filter dataset
            df = _get_dataset()
            filtered = apply_filters(df, parsed)
            yield f"data: {json.dumps({'event':'filter','n_rows': int(len(filtered))})}\n\n"

            if filtered.empty:
                yield f"data: {json.dumps({'event':'warning','msg':'filters eliminated all rows'})}\n\n"
                yield f"data: {json.dumps({'event':'done'})}\n\n"
                return

            if any(p["tool"] == "eda" for p in plan):
                eda_out = run_eda(filtered)
                yield f"data: {json.dumps({'event':'tool','tool':'eda','output': eda_out})}\n\n"

            tx, acc = feature_engineer(filtered)
            yield f"data: {json.dumps({'event':'tool','tool':'feature_engineer','n_tx': len(tx), 'n_acc': len(acc)})}\n\n"

            if any(p["tool"] == "anomaly_detection" for p in plan):
                det, _ = detect(tx, acc)
                top = det[det["score"] >= 0.05].head(50).reset_index(drop=True)
                yield f"data: {json.dumps({'event':'tool','tool':'anomaly_detection','n_high': int((det['risk_level']=='high').sum()), 'n_medium': int((det['risk_level']=='medium').sum()), 'n_low': int((det['risk_level']=='low').sum())})}\n\n"

                rows = []
                for _, r in top.iterrows():
                    row_dict = {
                        "txn_id": str(r.get("txn_id", "")),
                        "timestamp": str(r.get("timestamp", "")),
                        "from_account": str(r.get("from_account", "")),
                        "to_account": str(r.get("to_account", "")),
                        "amount": float(r.get("amount", 0.0)),
                        "currency": str(r.get("currency", "")),
                        "payment_type": str(r.get("payment_type", "")),
                        "score": float(r.get("score", 0.0)),
                        "ml_score": float(r.get("ml_score", 0.0)) if "ml_score" in r else 0.0,
                        "rule_score": float(r.get("rule_score_final", 0.0)),
                        "risk_level": str(r.get("risk_level", "low")),
                        "detected_typologies": list(r.get("detected_typologies", [])),
                        "shap_top": dict(r.get("shap_top", {}) or {}),
                        "action": str(r.get("action", "monitor")),
                        "original_typology": str(r.get("typology", "")) if "typology" in r else "",
                        "is_laundering": int(r.get("is_laundering", 0)) if "is_laundering" in r else 0,
                    }
                    rows.append(row_dict)
                yield f"data: {json.dumps({'event':'suspicious','rows': rows})}\n\n"

            yield f"data: {json.dumps({'event':'done'})}\n\n"
        except Exception as e:
            logger.exception("stream failure")
            yield f"data: {json.dumps({'event':'error','detail': str(e)})}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream")


@app.get("/metrics")
def metrics_endpoint():
    """Repo metrics: counts, etc."""
    df = _get_dataset()
    res = {
        "n_transactions": int(len(df)),
        "n_accounts": int(df["from_account"].nunique()) if "from_account" in df.columns else 0,
        "n_currencies": int(df["currency"].nunique()) if "currency" in df.columns else 0,
        "suspicious_pct": float(df["is_laundering"].mean()) if "is_laundering" in df.columns else 0,
    }
    return res
