# Analytical methodology

## Observation and provenance contract

`price_observations` contains native provider observations only, unique on ticker/date, positive and finite, with observed date equal to session label, source URL/symbol, basis, unit and fetch timestamp. Invalid input fails validation. Ingestion keeps original GC=F close and FX rate/date/provider separately. FX must be on or before the gold observation and at most seven days old. Conversion retains the gold date, never manufactures a new gold session on an FX-only date. Gold unit is IDR/troy ounce (no division by 31.1035).

Native provider dates are not proof of a complete exchange calendar. IDX weekday observations use a conservative 16:30 Asia/Jakarta decision cutoff after closing processes. `session_verified` in this implementation means an eligible weekday provider observation under that explicit model, not independent exchange certification. Never fill missing dates for indicators or orders. GC=F archive labels include Sunday/ambiguous close dates: descriptive risk statistics use reported observations, but simulations are blocked until trusted session timestamps are available. FX is conversion/reference only.

`price_history` is a compatibility comparison cache. Its first migration snapshot is preserved as `price_history_legacy`; unknown legacy metadata are not silently upgraded. New ingestion writes canonical native rows separately. Only the normalized comparison visualization forward-fills on the union of dates and starts at the first shared nonmissing point. Latest quotes are separately timestamped and never enter close-based indicators or execution accounting.

Coverage shows observation counts, dates, unverified sessions, FX carry and missing instruments. It does not equate weekday count with exchange completeness. As-of timestamps are observations/fetches, not guarantees of live tradability.

## Metrics

For valid native prices P and observed-interval arithmetic returns r[t] = P[t]/P[t−1]−1:

- Total return = P[last]/P[first]−1.
- Elapsed years = calendar days/365.25; CAGR = (P[last]/P[first])^(1/years)−1.
- Annualized volatility = sample std(r, ddof=1) × sqrt(252).
- Daily effective risk-free rate rf = (1+annual_RF)^(1/252)−1. Conventional periodic Sharpe = mean(r−rf)/sample_std(r−rf) × sqrt(252). The former CAGR-based ratio is not reported as Sharpe.
- Drawdown[t] = P[t]/cumulative_max(P)[t]−1; maximum drawdown is its negative minimum. Episodes include peak, trough, recovery or still-open status.

The 252 observed periods/year assumption is documented rather than inferred from synthetic union-calendar returns. Missing exchange sessions can change interval duration; no claim of exact exchange-daily annualization is made. Empty/single/flat/insufficient series return null where a statistic is undefined; nonfinite values are never emitted as JSON numbers. Large annualized results over short spans are unstable. Adjusted bank close, index levels and futures cannot be interpreted as equivalent dividend-inclusive investable wealth.

Monthly/yearly returns compare last genuine available closes in consecutive calendar periods, within requested filters. The first period lacks a comparable prior period and returns null; missing intervening periods also return null. Boundary/current periods and fewer than two observations are flagged. A full requested month is not proof of complete session coverage.

Banks versus IHSG use common observation dates and identical start/end points: bank total return minus index total return in percentage points, not portfolio alpha. Each correlation pair first intersects price dates, then computes matched returns over identical intervals. Minimum 20 returns; missing/constant pairs are null. Pair sample counts/date spans are displayed; pairwise samples can differ. Correlation is descriptive, not causal.

## Backtest timing and accounting

Decision timezone is Asia/Jakarta. A headline is eligible only after BOTH publication and first recorded availability (max of those timestamps), before/equal to that session's cutoff. Legacy missing availability falls back conservatively to first fetch, never retrospectively to publication. Invalid/future timestamps are excluded. A rolling calendar news window averages eligible article scores; absence of news is null, not neutral zero. Minimum distinct eligible-news days is configurable (default five); it is a sufficiency guard, not scientific proof. Current RSS availability usually cannot support years of retrospective strategy history.

Full-window SMA uses native closes only. Entry requires sentiment above threshold and close above SMA. Exit requires negative threshold or close below SMA; without eligible news the strategy does not invent a sentiment signal; a price-below-SMA exit may still reduce an existing position. An order executes only at the NEXT genuine eligible observation close. Buy & Hold enters at the first eligible close. Both share capital (IDR 10m by default), instrument, valuation dates and costs. All-in fractional units, no leverage, no interest on cash, no lot/tick/margin mechanics: index/futures/adjusted prices are research proxies, not retail orders.

fee = quantity × fill_price × fee_bps/10000. Buy fill = reference_close × (1+slippage_bps/10000); sell fill = reference_close × (1−slippage_bps/10000). Buy quantity = cash/[buy_fill × (1+fee_rate)]. The ledger records signal/execute timestamps, fill/reference price, quantity, fee, slippage cost, remaining cash and position. Equity = cash + quantity × observed close; end holdings are marked to market with no forced liquidation. Net cost is fees plus modeled slippage. Strategy drawdown includes initial cash; periodic strategy metrics include the first entry-cost return. CAGR uses elapsed simulation time. Costs defaults 10bps fee and 5bps slippage per order.

Sensitivity uses three predefined cost scenarios, not parameter optimization. Chronological 60/20/20 train/validation/test windows restart cash and SMA warmup, and report insufficient history explicitly. Parameters are never fitted to test outcomes in code; repeated user exploration still makes results exploratory, not an untouched confirmatory test. Synthetic labels validate mechanics only.

The [Morningstar Sharpe definition](https://admainnew.morningstar.com/directhelp/Glossary/Risk_and_Rating/Sharpe_Ratio.htm) supports the periodic excess-return convention; annualization and observation limitations here are explicit modeling choices.
