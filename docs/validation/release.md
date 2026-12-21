# Release candidate validation — 21 December 2026

The original 33-test checkpoint baseline is recorded separately in `baseline.md`.
The following results were actually executed locally, on Windows with Python
3.12 and a fresh `.venv-release`. Earlier unverified review results were not
converted into success claims.

| Command / check | Actual outcome |
|---|---|
| `python -m pip install -r requirements.txt` in fresh venv | Success, all pinned core requirements installed |
| `python -m pip check` | No broken requirements found |
| `python -m unittest discover -s scripts -p 'test_*.py' -v` | **50 passed, 12.996s**; see `python-tests.txt` |
| `npm ci` in frontend | Success, 21 packages installed; npm audit reported zero vulnerabilities |
| `npm run build` | TypeScript/Vite passed; final JS 259.26kB, gzip 89.94kB |
| `npm run test:e2e` | **6 passed, 31.0s** against running offline demo backend; see `browser-tests.txt` |
| `python -m scripts.portfolio_report --demo --output reports/demo` | 3,780 synthetic observations; 16 artifacts; repeated generation byte-identical |
| `python -m scripts.smoke_test` | Separate LIVE ingestion success, 185 native rows across six symbols (154 asset rows plus 31 FX references), 186 comparison-cache rows, 25 RSS items, deduplication passed, SQLite integrity `ok` |
| `/api/health`, strict JSON parse `/api/dashboard` | Passed; five metric assets, 25 correlation cells, no nonstandard NaN/Infinity; `runtime.json` |
| `git diff --check` | Passed (line-ending normalization warnings only) |
| Docker container build/run | **Not run**: Docker executable unavailable in this environment |
| Linux / hosted GitHub Actions | **Not run locally**; workflow supplied, remote result not claimed |
| Human sentiment benchmark / optional ML inference | **Not run, blocked**: permissioned adjudicated data, reviewed immutable checkpoint/license and optional compute/dependencies unavailable |
| Public deployment, release tag, default-branch change | **Not performed**, requires owner review/approval |
| Push `feat/portfolio-release` | Succeeded; remote SHA matched local after initial push |
| Draft PR creation targeting `checkpoint/tahap-1` | **Blocked**: T3 token denied `Resource not accessible by personal access token`; GitHub connector returned HTTP 403 `Resource not accessible by integration`. No PR URL exists. See `docs/pull-request.md`. |

Tests cover independent hand calculations for conventional periodic Sharpe,
costs/cash/position, missing/invalid prices, empty/single/flat series, native
versus comparison calendars, late-news eligibility, no holiday execution,
blocked unknown futures sessions, monthly gaps/current/incomplete boundaries,
yearly returns, matched benchmarks/correlations, drawdown episodes, SQL/Python
parity, no multiplied price/news joins, safe CSV and API/export agreement,
strict empty-state JSON, refresh authorization/rate limits, and grouped temporal
evaluation split leakage. Authored engineering fixtures are not human labels.

E2E covers four pages, monthly/yearly display, correlation, currency/unit/demo
badges, CSV download, costs, mobile overflow, empty/partial/error states, mocked
refresh, automatic updates and preservation of draft filters/strategy settings.
External page requests are blocked; refresh/failure scenarios use mocked routes.
No frontend page errors were observed in the dashboard scenario.

## Live provider evidence

See `live-smoke.json`, which contains aggregate counts/provenance only, no raw
headlines or private database. Aethereal archives supplied the asset series and
FX fallback; Google RSS supplied five items per instrument. Archive cache can be
reused within six hours: this does not claim each archive was downloaded again.
Frankfurter was not the selected FX source and direct Yahoo was not exercised.
Those are **not** reported as live successes. Latest quote endpoints were not
part of this ingestion smoke. Latest observed source date was **2026-12-18**,
not the fetch date; all 30 gold observations remained execution-unverified.

## Screenshots and limits

`docs/screenshots/desktop-demo.png`, `mobile-demo.png` and `risk-demo.png` are
actual running app captures, explicitly synthetic, not mockups or market proof.
The shared-browser resize later failed to draw the requested viewport and a
capture was blank. Final evidence was therefore recaptured from running Chromium
with `cd frontend && node scripts/capture.mjs`, including 390x844 mobile.
Automated mobile E2E passed separately. No blank capture was retained.

This candidate is **not approved for public release**. No human/ML performance
score, verified real-time feed, retail-executable futures strategy, public
deployment or hosted CI success is claimed. See `docs/owner-review.md` for
remaining acceptance and rights checks.
