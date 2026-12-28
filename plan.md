# Portfolio Intelligence | v0.2

Build an open-source, local-first, read-only website for Indian long-term investors. **Zerodha Kite CLI is the only financial data source.** No external feeds, direct APIs, file imports, manual financial inputs or cloud services. Analyse current holdings only.

## Investor experience

Use four pages. Default to the Review layout with INR amounts, Indian digit grouping, IST timestamps, clear labels and short metric explanations.

### 1. Overview

- Show current holdings value, cost of open holdings, unrealised gain/loss in ₹ and %, and last successful sync.
- Show allocation by listed holdings vs mutual funds and top five holdings by value with an Others bucket. Show weights alongside amounts.
- Review — Show top-one and top-five concentration, gainers/losers/unchanged by count and value, and largest positive/negative contributors to open P&L in ₹. Aggregate identical instruments across folios before ranking.
- Review — Show gross gains and losses, largest winner’s share of gross gains and the result excluding that winner. Compare holdings values over a selectable 7-, 30-, or 90-calendar-day window ending on the latest saved IST day. Use the earliest saved day within the window as the baseline. Show both dates and the actual span; require two distinct, fully priced snapshots. Reprice old quantities at current average unit values, then assign the residual to quantity changes. Count additions and removals entirely as quantity effects. Never label this a portfolio return.
- Deep dive — Plot value and cost from locally saved CLI snapshots since first sync. One point per observed IST day, no backfilling. Label as balances, since deposits and withdrawals affect the chart.

#### Portfolio intelligence

Combine identical instruments across folios before ranking or classifying gains. Use priced positions for concentration and rows with both cost and price for gain comparisons. Surface the coverage of each.

| Insight | Definition |
| --- | --- |
| Portfolio dependency | Compare current open return with return excluding up to three largest positive rupee contributors. Remove their cost as well as gain. Break equal gains by instrument ID. Leave the comparison unavailable if no positive cost remains. |
| Capital efficiency | Rank winners by rupee gain and take the smallest group reaching 80% of gross gains, including ties at the cutoff. Show their shares of total matched cost and gross gains. |
| Winner concentration | Largest winner’s gain divided by total positive gains, alongside open P&L excluding that winner. |
| Loss absorption | Absolute gross losses divided by gross gains. Allow values above 100%. |
| Portfolio breadth | Above-cost and below-cost percentages by count of matched instruments, with counts and current values for each group. Show the At cost row only when at least one matched instrument breaks even. |

Gross gains and gross losses are the sums of positive and negative instrument results respectively. Never divide by zero. With no winners, state that gross-gain comparisons are unavailable.

### 2. Holdings

- Review — Rank combined instruments by absolute open gain or loss. Show contribution to return (instrument gain / matched portfolio cost) and weight shift (share of matched value minus share of matched cost), both in percentage points. Keep individual position details available.
- Searchable, sortable table with listed/MF filter, name, quantity or units, average cost, latest price or NAV, value, weight and unrealised ₹/% change. Expand for cost, exchange or NAV date where available.
- Deep dive — Listed holdings only, show change from previous close at current quantity. Exclude MFs from this subtotal. Avoid calling this actual trading P&L.
- Deep dive — On expanding a listed instrument, fetch daily closes on demand for the last 90 calendar days. Show a price chart, close-to-close change and maximum peak-to-trough decline within the window. Require at least two valid closes. Label as instrument price history, independent of ownership dates.

### 3. Risk

Show effective holdings only on Risk. This is the reciprocal of the sum of squared instrument weights. It measures concentration by value and does not measure overlap or correlation.

- Show concentration immediately from the saved snapshot. Include listed holdings and mutual funds at instrument level. Show largest and top-five weights, effective holdings and the full exposure list. Flag missing prices.
- Price risk is an explicit action in both layouts. Opening the page reads only the local cache. Load missing histories sequentially with progress, stop and retry controls. Keep completed downloads on a partial failure. Check the snapshot revision, held token, account identity and IST day. Share daily caches with Holdings. Never fetch history for mutual funds or ambiguous tokens.
- Use the 90-calendar-day CLI window ending today IST and omit today’s potentially incomplete candle. Require positive priced exposure and at least 21 valid completed closes per listed instrument. Use the union of observed dates and retain only adjacent date pairs with both closes present for every included instrument. Require at least 20 shared returns. These are product thresholds. Show the actual date range, observation count, exclusions and fraction of total priced value covered. Do not fill gaps.
- Use simple close-to-close returns, fixed current value weights rescaled over the covered set, and daily sample covariance. Do not present a simulated account return, trade history or forecast. Disclose that corporate actions may affect observations.

| Analysis | Calculation and display |
| --- | --- |
| Concentration risk | Use the whole priced portfolio as specified above. Count each fund as one exposure. |
| Correlation matrix | Pearson correlations over the shared observations. Show extreme pairs and a labelled signed matrix with 12 columns per page. Allow ranking against one instrument. Zero-variance series have undefined correlations. |
| Risk contribution | For weights w and covariance matrix S, volatility is sqrt(wᵀSw). Component volatility is wᵢ(Sw)ᵢ divided by volatility. Show percentage points and share of combined volatility. Preserve negative contributions. Suppress contributions at or below 10⁻¹² of weighted individual volatility to avoid unstable ratios. |
| Downside volatility | Per instrument, take the square root of the average squared negative part of returns. Use a zero target and include all shared observations in the denominator. Highlight the largest downside deviation. |
| Diversification benefit | Compare combined daily volatility with the weighted average individual daily volatility. Show the difference in percentage points and relative reduction (one minus combined divided by weighted individual). Require two instruments and a positive baseline for the relative figure. |

### 4. Settings

- Review by default. Deep dive enables every section. Both layouts allow individual choices. Allow individual section overrides grouped by page, a live preview of enabled sections and reset to defaults. Preset changes reset overrides. Hidden sections trigger no extra CLI calls.
- Theme (system/light/dark), hide ₹ amounts, sync on launch toggle, refresh now, connection status, last sync/error, reconnect instructions and clear all local snapshots and cached closes for the verified account with confirmation. Keep preferences.
- Persist preferences per account. Always show freshness, missing-data and session warnings.

## Verified Kite CLI contract

Checked against [official source](https://github.com/zerodha/kite-cli/tree/edb07fcae41e7d6208751d9d8e4291e1bd72999a), including docs/CLI_REFERENCE.md, tests/fixtures/cli-output/json-{holdings,mf_holdings}.stdout and src/tui/data/calculations.rs. Use `kite --json` followed by an allowlisted command.

| Command | Inputs to analysis |
| --- | --- |
| `user profile` | Account identity for local isolation. Discard unrelated profile fields. |
| `portfolio holdings` | ISIN, symbol, exchange, instrument token, quantity, T1, collateral, MTF, average price, last price, previous close and discrepancy flag |
| `mf holdings` | Fund, symbol, folio, fractional units, average price, latest NAV and optional NAV date |
| `historical candles --instrument-token N --interval day --from START --to END` | Daily closes for a held listed instrument. Use CLI timestamp format YYYY-MM-DD HH:MM:SS. Cache by token and date. |

### Calculation rules

- Mirror CLI quantity handling. Separate MTF before summing regular quantity + T1 + collateral. Exclude MTF and disclose exclusions. Do not add pledged MF units twice. Match listed ISINs against positive-unit MF symbols to prevent duplicate exposure. Flag ambiguous matches.
- Use decimal arithmetic. Cost = units × average price. Value = units × latest price. Unrealised = value − cost. Return = unrealised / cost. Weight = value / covered value. Compute MF gains independently because the CLI sample has zero `pnl` despite different prices.
- Aggregate before rounding. Use matched valid rows for cost and gain comparisons. Flag discrepancies, missing prices, unknown NAV dates and zero denominators. Show coverage and partial totals explicitly. Never assume missing values are zero.
- No sector, market-cap, stock/ETF split or underlying overlap inferred from names. No XIRR, realised gains, benchmark comparisons or historical portfolio returns reconstructed from current positions.

## Build and run

1. After cloning, run `start.bat` on Windows or `./start.sh` on macOS/Linux. Require Python 3.11+ and document supported platforms. Shared bootstrap creates a venv, installs locked dependencies when changed, detects Kite CLI or installs a checksum-verified compatible official release locally, then opens localhost automatically. No Node, Docker, Make or environment file required.
2. Launch `kite auth login` interactively in the terminal when needed. CLI owns passwords, 2FA and tokens. Never read its config. On expiry, retain the last good view with a stale banner and offer launcher-based reconnect.
3. Use FastAPI, Jinja2, vanilla JS/CSS, bundled Chart.js and SQLite. Separate the CLI adapter, normalisation, pure analytics, snapshot storage and views. Bind to 127.0.0.1 only. Validate Host and origin, protect mutations against CSRF. Use fixed subprocess arguments without a shell, timeouts and sanitised errors. No trading routes, telemetry or remote assets.
4. Sync on launch or manual refresh. Validate both holdings responses and account identity before atomically replacing the snapshot. Keep previous data on failure. Never mix accounts. Render from cache. Ignore private data, logs and virtual environments in Git.

## Delivery order and acceptance

- Build launcher and CLI adapter first, then calculations, Overview and Holdings, then Settings and advanced sections. Ship README, open-source licence and pytest tests.
- Test clean startup, repeat launch, empty holdings, fractional MF units, T1/collateral, MTF exclusion, missing fields, expired sessions, partial sync, account changes and saved section preferences. Compare totals with Kite for a consenting test account before release.
- Test winner ties, unmatched rows, zero denominators, offsetting exposures, missing dates, constant prices, single holdings and negative risk contributions. Cross-check generated cases with an independent statistical implementation. Verify no CLI calls on navigation, cache reuse, account isolation, privacy, interrupted downloads and responsive tables.
- Defer screeners, market intelligence, recommendations, SIP planning, rebalancing, AI and execution.
