# Prepared draft integration PR

The branch is pushed, but PR creation is blocked by both available GitHub
integrations: T3 returned `Resource not accessible by personal access token`;
the GitHub connector returned HTTP 403 `Resource not accessible by integration`.
These are service permission errors, not failed tests. No PR was created or merged.

Owner can open the [prepared branch comparison](https://github.com/Abysmaa/indo-finance/compare/checkpoint%2Ftahap-1...feat%2Fportfolio-release?expand=1)
and choose **Create pull request → Draft**. Base: `checkpoint/tahap-1`; head:
`feat/portfolio-release`. This deliberately includes all six earlier application
checkpoint commits plus the portfolio work. No branch history was reset.

Suggested title: **Build a transparent financial analytics and BI portfolio release candidate**

Suggested body:

> Integrates the six preserved application checkpoints and adds observed-calendar
> analytics, conventional periodic Sharpe, availability-aware next-session proxy
> backtests with fees/slippage/ledgers, SQL evidence, matched performance/risk BI,
> safe CSV exports and deterministic labeled demo reports. Preserves TypeScript,
> FastAPI, SQLite, glass UI and automatic provider/news features.
>
> Verified locally: fresh pinned Python environment, 50 Python tests, frontend
> install/build, six Playwright scenarios, strict API JSON/health and 16 repeatable
> demo artifacts. Separate live ingestion returned 185 native reference/asset
> observations and 25 RSS items, latest observation 2026-12-18. See
> docs/validation/release.md for exact outcomes and untested providers.
>
> Release candidate only: permissioned human sentiment annotations, reviewed ML
> checkpoint/license, trusted gold session data, software/data rights review,
> hosted CI/container/deployment and owner acceptance remain pending. No release
> tag, default change, force push, verified real-time claim or public deployment.
