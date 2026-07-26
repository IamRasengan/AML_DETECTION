# AML Suspicious Activity Detection Agent

> **Enterprise Financial Compliance & Anomaly Intelligence Platform**

An AI-powered autonomous agent that accepts natural-language queries or custom transaction CSV uploads and dynamically orchestrates a pipeline of tools — EDA, feature engineering, hybrid anomaly detection, risk classification, and SHAP explainability — to flag money-laundering behaviour in banking transactions.

---

## 1. Platform Architecture

The system is built as a decoupled full-stack compliance platform comprising a FastAPI ASGI backend server and a React 18 / TypeScript single-page application.

The core architecture follows a dynamic agentic pattern rather than a static sequential pipeline. When a compliance analyst inputs a query, the intent parser extracts target accounts, date windows, currency filters, payment types, and candidate typologies using exact regex and fuzzy string matching. The plan builder translates the parsed intent into a minimal execution plan containing only the necessary analytical tools.

For system resilience and low-latency interaction, the backend implements dataset caching with modification-time validation, preloaded LightGBM model and SHAP TreeExplainer instances on startup, and unique request ID headers on all HTTP interactions. The server streams execution steps to the browser via Server-Sent Events (SSE) with exponential backoff auto-reconnection.

```
User Query (Chat UI) OR Custom CSV Upload
                |
                v
  +---------------------------+
  |    FastAPI Backend        |
  |  - Request ID Middleware  |
  |  - Dataset Cache (mtime)  |
  +---------------------------+
                |
                v
  +---------------------------+
  |   Intent Parser & Plan    | -> Extracts accounts, date, amount, fuzzy typologies
  +---------------------------+
                |
                v
  +---------------------------+
  |  Dynamic Tool Dispatcher  | -> Dispatches only required tools for the query
  +---------------------------+
      |        |        |        |
      v        v        v        v
   [EDA]   [Feature] [Hybrid] [SHAP]
   Tool     Engine   Detector Tool
                |
                v
  +---------------------------+
  |    React 18 Frontend      |
  |  - Glassmorphism Console  |
  |  - Live Telemetry Ticker  |
  |  - Interactive Plan Graph |
  |  - Sortable Table & Export|
  +---------------------------+
```

---

## 2. Analysis Algorithms

The core detection engine combines rule-based heuristic filters with a gradient-boosted decision tree classifier and game-theoretic explainability.

Feature engineering runs per query in `backend/app/ml/features.py`, computing 21 transaction-level metrics and 19 account-level metrics. Transaction features include transaction hour, off-hours indicator (hours 23-05), structuring band flag ($9,000 to $9,999), round amount flag, log-transformed amount, sender amount z-score, and rolling 24-hour transaction velocity. Account-level features capture counterparty diversity (fan-out and fan-in ratios), net transaction direction (sent-to-received ratio), reciprocal counterparty round-tripping counts, near-threshold transaction shares, cash-out usage ratios, and maximum 24-hour activity bursts.

Anomaly detection uses a hybrid scoring function defined as `score = 0.6 * ml_prob + 0.4 * rule_score`. The rule layer evaluates ten distinct AML typologies including structuring, smurfing, layering, fan-out, fan-in, cycle round-tripping, rapid cashout, round amounts, velocity bursts, and off-hours activity. The ML layer uses a LightGBM binary classifier trained with positive class re-weighting to handle severe class imbalance.

For regulatory explainability, every flagged transaction is analyzed using SHAP (SHapley Additive exPlanations) TreeExplainer. The top feature contributions are extracted to generate transaction-level explanations and per-account narrative dossiers.

Risk level classification maps scores into standardized tiers: High (score >= 0.85), Medium (score >= 0.60), and Low (score >= 0.30). Escalation actions are assigned based on risk level and typology severity: Report for high risk or severe typologies, Review for medium risk, and Monitor for low risk.

---

## 3. User Interface Design

The user interface is designed as an enterprise compliance console using React 18, Vite, TypeScript, Tailwind CSS, and Recharts.

The layout features a header with live backend telemetry monitoring and a one-click **Upload Transactions CSV** button, allowing analysts to upload custom transaction files for instant analysis. The sidebar provides a telemetry panel displaying total transactions, active accounts, currency counts, laundering percentages, and quick-launch query templates.

The central workspace contains an interactive chat panel that renders the agent's execution plan graph before streaming tool outputs. Results are displayed through risk distribution charts, typology bar charts, and a financial terminal table.

The results table includes full keyboard navigation (arrow keys for row selection, Enter or Space to toggle dossiers), visual focus rings, single-click copy-to-clipboard functionality on transaction IDs, and a one-click CSV export button. UI exceptions are safely caught by a top-level React ErrorBoundary component.

---

## 4. Quick Start

### Backend
```powershell
cd backend
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

### Frontend
```powershell
cd frontend
npm run dev
```
