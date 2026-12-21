# IndoInvest Sentinel
### Indonesian Financial Market Analytics & Risk Intelligence

A **Data Analyst / BI portfolio case study**: ingest heterogeneous Indonesian market data, audit its provenance in SQLite, measure performance and risk, and explain what the available evidence can support. The dashboard supports the analysis; it is not an investment advisory product.

**Release candidate.** Core analytics and an offline synthetic case study are reproducible. Human sentiment evaluation, an approved ML comparison, public deployment and owner acceptance remain pending. No professional investment performance is claimed.

- **Questions:** Which assets had the highest observed return and deepest drawdown? How did banks compare with IHSG on common dates? How much news history is actually eligible for a strategy simulation?
- **Evidence:** [read-only SQL](sql/), [fixed demo report](reports/demo/README.md), [methodology](docs/methodology.md), [validation record](docs/validation/release.md).
- **Stack:** Python / pandas, SQLite / window SQL, FastAPI, TypeScript / Vite / Chart.js. Existing glass UI and four pages are preserved.
- **Model honesty:** a versioned financial lexicon is the default. [Human evaluation and classifier comparison are blocked](docs/sentiment/EVALUATION.md), with runnable evaluation tools rather than invented scores.

![Actual desktop application — SYNTHETIC DEMO](docs/screenshots/desktop-demo.png)

## Fixed synthetic case study

Seed 42, 756 weekday observations per instrument, 2023-02-08 through 2025-12-31. All prices and headlines in this example are intentionally generated, not retrieved market results. In this fixture, GC=F has the highest own-calendar return **49.68%**; BMRI.JK has the deepest drawdown **−42.49%**. These numbers demonstrate the analytical pipeline, not asset performance. The 1,260 generated headline examples are not a manually labeled evaluation dataset. See [derived CSV / JSON](reports/demo/).

The important analytical finding is methodological: union-calendar filling can contaminate risk statistics and execution dates; first-fetch timestamps prevent treating newly collected RSS as historical knowledge. Missing news is not neutral sentiment. Archive futures dates without a verified session close cannot authorize a backtest.

## Run a deterministic offline demo

Prerequisites: **Python 3.12**, **Node.js 22.12+**. Dependencies are pinned; install/build requires internet once. Runtime demo makes no provider requests.

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
cd frontend
npm.cmd ci
npm.cmd run build
cd ..
$env:INDOINVEST_DEMO='1'
$env:INDOINVEST_NETWORK='0'
$env:INDOINVEST_ALLOW_REFRESH='0'
.\.venv\Scripts\python.exe app.py
```

Linux/macOS:

```sh
python3.12 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
(cd frontend && npm ci && npm run build)
INDOINVEST_DEMO=1 INDOINVEST_NETWORK=0 INDOINVEST_ALLOW_REFRESH=0 python app.py
```

Open **http://127.0.0.1:8000**. `PORT=8010` can avoid an existing local server. FastAPI serves the compiled frontend and API together. See [mobile screenshot](docs/screenshots/mobile-demo.png) and [risk section](docs/screenshots/risk-demo.png), all captured from the actual app in labeled demo mode.

For market mode, set `INDOINVEST_DEMO=0` and `INDOINVEST_NETWORK=1` before starting. Downloads run in the background; unavailable providers produce partial/empty states, never automatic synthetic replacements. Quotes poll every 60 seconds; RSS and the history scheduler check every five minutes. On weekdays after 16:30 WIB, missing same-day IDX closes trigger a fetch, retried at most every 30 minutes while unavailable; otherwise history refreshes after six hours. Providers can publish late, holidays are not independently verified, and gold/FX use separate sessions and are not treated as same-day IDX closes. **Polling is not verified real-time exchange data.** Source timestamps and delay status remain visible. `.env.example` documents variables; the app reads the process environment, not `.env` automatically.

## Reproduce the analysis

```sh
python -m scripts.portfolio_report --demo --output reports/demo
python -m scripts.portfolio_report --db data/indoinvest.db --start 2025-01-01 --end 2025-12-31 --output reports/market
python -m unittest discover -s scripts -p 'test_*.py' -v
cd frontend
npm ci
npm run build
npx playwright install chromium
npm run test:e2e
```

The report runner opens a supplied SQLite database read-only; CSVs include mode, period and units. The five SQL files demonstrate CTEs, joins, aggregations, CASE, LAG and ROW_NUMBER without multiplying news/price rows. API CSV exports use exactly the active filters and sanitize spreadsheet formulas in external text. The Playwright server is offline/demo on port 8010, with provider/network simulations isolated from live verification.

## Pipeline and schema

```mermaid
flowchart LR
  P[Yahoo / alternate archives / FX reference] --> V[Validate values, dates and provenance]
  V --> O[(SQLite price_observations)]
  V --> C[Comparison-only forward fill]
  R[RSS: publication + first availability] --> L[Versioned lexicon] --> N[(news_sentiment)]
  O --> A[Observed-calendar Python + read-only SQL]
  N --> A
  A --> F[FastAPI / filtered CSV / report]
  F --> U[TypeScript glass dashboard]
  Q[Timestamped latest quotes] --> U
  D[Explicit fixed synthetic demo] --> A
```

```mermaid
erDiagram
  PRICE_OBSERVATIONS {
    TEXT ticker PK
    TEXT date PK
    REAL close
    TEXT source
    TEXT source_symbol
    TEXT price_basis
    TEXT unit
    TEXT observed_date
    TEXT fetched_at
    INTEGER session_verified
    TEXT session_close_at
    TEXT fx_date
    REAL fx_rate
  }
  NEWS_SENTIMENT {
    INTEGER id PK
    TEXT ticker
    TEXT url UK
    TEXT title UK
    TEXT published_at
    TEXT available_at
    TEXT fetched_at
    REAL score
    TEXT label
    TEXT model_version
  }
```

Ticker/date connects analytic aggregates; there is no many-to-many raw price/news join. `price_history` remains a compatibility comparison cache. Migration preserves its original rows in `price_history_legacy` and never relabels unknown legacy observations as verified native sessions. Back up the local database before upgrading.

## Interpretation and limitations

- Returns, sample volatility, effective-rate periodic Sharpe and negative drawdown use each asset's genuine provider observation dates. CAGR uses actual elapsed years. Short windows and missing sessions make annualization unstable.
- Bank adjusted prices, IHSG index levels and GC=F futures are different economic bases. Gold is **IDR per troy ounce**, not Antam/retail gold per gram. USD/IDR is reference conversion data, not a sixth investment asset.
- Correlations use matched return intervals, minimum 20; bank-minus-IHSG performance is a percentage-point difference, not alpha. Correlation is not causation.
- Fee/slippage simulation is a fractional all-in research proxy, with next-session execution, cash/position ledger, no forced liquidation, fixed sensitivity and chronological splits. Insufficient eligible RSS history is not evidence of efficacy. Gold executions remain blocked when session timestamps cannot be verified.
- [Sources, attribution and redistribution limits](docs/data-sources.md). Downloadability is not permission to republish data. No private database, restricted news archive or model weights are committed.
- [Deployment configuration](docs/deployment.md) is supplied; no public service has been deployed by this change. [Owner release checklist](docs/owner-review.md) remains open. This candidate must not be described as fully validated for public release.
