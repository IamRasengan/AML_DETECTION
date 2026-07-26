# AML Guard · Frontend

React + Vite + TypeScript + Tailwind + Recharts UI for the AML Suspicious
Activity Detection Agent.

## Run

```bash
npm install
npm run dev          # http://localhost:5173
npm run build        # production bundle in dist/
npm run preview      # serve the production bundle
```

The frontend calls the FastAPI backend at `http://localhost:8000` by default.
Override with `VITE_BACKEND_URL` in `.env` if you forked the backend.

## How the demo flow works

1. User types a query or clicks an example in the sidebar.
2. The frontend calls `POST /parse` first and renders the agent's execution
   plan (which tools, in what order, with reasoning) — this is the
   agentic-decision moment judges care about.
3. Then it calls `POST /query` to actually run the tools and renders:
   - Intent + filter chips (date range, payment type, currency, accounts,
     typologies)
   - Tool output summary cards (rows analysed, high/med/low counts)
   - Risk distribution bar chart + escalation-action donut (Recharts)
   - Typology breakdown bar chart
   - Per-account narrative (when the query names an account)
   - Sortable results table with per-row "Explain" expandable panel that
     shows the natural-language explanation + SHAP contributor bar chart
4. Header shows a live backend health badge (green/red).

## Layout

```
src/
├── App.tsx                  # top-level state + layout
├── main.tsx                 # React root
├── index.css                # tailwind directives + scrollbar
├── lib/
│   ├── api.ts               # axios client + typed response interfaces
│   ├── api-aux.ts           # re-export ChatMessage type (no circular import)
│   └── utils.ts             # cn(), risk/action/typology color maps, fmt*
├── components/
│   ├── Header.tsx           # sticky top bar + backend health
│   ├── Sidebar.tsx          # dataset stats, metrics, example query clicker
│   ├── ChatPanel.tsx        # chat UI + agent plan + result body
│   ├── ResultsTable.tsx     # sortable flagged-transaction table + explain rows
│   ├── RiskBreakdown.tsx    # risk-level bars + action donut
│   ├── TypologyBreakdown.tsx # typology bar chart
│   └── AcknowledgementsBar.tsx
└── vite-env.d.ts
```

## Example queries

- `Analyse this dataset for suspicious activity` — full pipeline (EDA + Feature + Detect + Risk + Explanation)
- `Flag high-risk customers in the last 30 days` — detect path with a date filter
- `Show structuring patterns above $9,000` — detect-only filtered on a typology
- `Analyse C00042 for suspicious activity` — targeted query with per-account narrative
- `Who has cycle or round-trip patterns?` — typology-filtered detect
- `Inspect customers using WIRE in USD over $25,000` — detect only with two filters

You can also type free-form queries — the agent parses them at `POST /parse`.

## Notes

- All data is fully synthetic (see `backend/app/synthetic_data.py`).
- The frontend never stores anything; the backend regenerates the dataset
  on first request if `data/transactions.csv` is missing.
- `npm run build` requires `tsc` to compile cleanly under `strict: true`. We
  never use `any`, `@ts-ignore`, or `eslint-disable`.

Built for VIT Campus Hackathon 2026 · Société Générale · Problem Statement 1.
