# Design — Wallet analytics architecture

> Epic: #24, #29, #33 · Stories: #25, #26 · Feature: #85
> Owner: Kyle Quach · Sprint: 3 · Status: updated for the Final proposal (Dec 2026)
> Specifications: [`../specs/pnl-calculation.md`](../specs/pnl-calculation.md), [`../specs/trader-ranking.md`](../specs/trader-ranking.md), [`../specs/dashboard.md`](../specs/dashboard.md)

## 1. System context

Who and what is outside our boundary, and what crosses it. SonarX owns the
Snowflake database, and our system only reads from it. SonarX's clients never
touch the pipeline or the results file: they see only the dashboard.

![System context: SonarX's Snowflake database, outside our system, sends trades and resolutions to our PNL pipeline. The pipeline writes rankings and wallet summaries to a SQLite results file, the dashboard reads the precomputed results from that file, and SonarX clients view the leaderboard and wallet pages.](diagrams/architecture-context.png)
*Figure 1. System context. The database is external, and clients interact only with the dashboard. Source: [`diagrams/architecture-context.mmd`](diagrams/architecture-context.mmd).*

## 2. High level architecture

The pipeline runs as a batch job as of a chosen time T. Each step takes the
previous step's output, so every step can be tested on its own with fixtures.
A run ends by publishing one snapshot to the SQLite results file, and both the
results API and the dashboard pages only read that file (dashboard spec
NFR-2), so a page never recomputes PNL while a client waits.

![High level architecture, top to bottom: SonarX Snowflake feeds the extract step, then building positions and FIFO lots, matching resolutions, realized and unrealized PNL, and ranking wallets with their metrics. The run publishes one snapshot to the SQLite results file, which the results API and the dashboard pages read.](diagrams/architecture.png)
*Figure 2. High level architecture. Every arrow is built in the prototype. Source: [`diagrams/architecture.mmd`](diagrams/architecture.mmd).*

## 3. Components

| Component | Responsibility | Interface | Where |
|---|---|---|---|
| Pull trades | reads trades and market resolutions from SonarX's Snowflake tables as of T | `extract_trades_and_resolutions(connection, as_of)` returns rows, turned into records by `rows_to_trades` and `rows_to_resolutions` | `prototype/src/database/extract.py`, `records.py`, `snowflake_client.py` |
| Build positions | groups trades by wallet, market and outcome token and keeps one FIFO lot per purchase | `build_positions(trades, as_of)` returns positions keyed by wallet, market and token | `prototype/src/services/positions.py` |
| Match resolutions | marks each position open or closed as of T and attaches its market's payout | `set_status(positions, resolutions, as_of)` | `prototype/src/services/resolutions.py` |
| Compute PNL | realized PNL from sales and payouts, unrealized PNL from the latest price | `compute_realized_pnl(positions, statuses)`, `compute_unrealized_pnl(positions, statuses, latest_prices)` | `prototype/src/services/realized_pnl.py`, `unrealized_pnl.py` |
| Rank wallets | totals per wallet, the PNL ranking and the ROI ranking with minimum activity rules | `build_wallet_summaries`, `build_pnl_rankings`, `build_roi_rankings` | `prototype/src/services/pnl_ranking.py` |
| Behavior metrics | win rate, average entry price, holding period and market categories | `compute_trading_metrics`, `compute_entry_and_categories`, `build_wallet_behavior` | `prototype/src/services/trading_metrics.py`, `entry_categories.py`, `wallet_behavior.py` |
| Results storage | keeps each run's rankings and wallet summaries as one snapshot, figures stored as text | `publish_snapshot` writes, repository functions read | `prototype/src/database/sqlite_client.py`, `rankings_repository.py`, `summaries_repository.py` |
| Results API | serves the stored rankings and wallet summaries as JSON | `GET /rankings/pnl`, `GET /rankings/roi`, `GET /wallets/{address}` | `prototype/src/app/main.py`, `app/routes/` |
| Dashboard | leaderboard and wallet lookup pages for SonarX clients | `GET /leaderboard`, `GET /wallet/{address}` | `prototype/src/app/leaderboard.py` and its Jinja templates |

## 4. Data model and data flow

The tables the pipeline reads and writes are designed in
[`data-model.md`](data-model.md), and the processes and data stores between
SonarX's data and the dashboard are drawn in [`data-flow.md`](data-flow.md).
This document does not repeat those diagrams. The components above map onto
the level 1 data flow as follows: Pull trades is process 1.0, Build positions
is 2.0, Match resolutions is 3.0, Compute PNL is 4.0, Rank wallets and
Behavior metrics are 5.0, and the results API and the dashboard are 6.0.

## 5. Key decisions

| Decision | Options considered | Chosen | Why |
|---|---|---|---|
| Source of trade data | SonarX Snowflake database | SonarX Snowflake database | it is the sponsor's own data and the single source of truth for Phase 1 |
| Where PNL is computed | SQL inside Snowflake · Python inside Snowflake · Python outside Snowflake | Python 3.12 outside Snowflake (#52, Nov 5, 2026) | FIFO lot matching is easier to write and test in Python, and the tests run without credentials |
| Money arithmetic | binary floating point · `decimal.Decimal` | `decimal.Decimal`, rounded only for display | floating point cannot hold most cent values exactly, so sums drift (pnl-calculation NFR-2) |
| Results storage | tables in Snowflake · a hosted database such as PostgreSQL · SQLite | SQLite through the standard library (#177, Nov 28, 2026) | one file, no server or password, milliseconds per read, and SonarX shares its data read only |
| Dashboard framework | Flask · FastAPI | FastAPI with Jinja templates (Leila De Belen, Nov 29, 2026) | the same framework as the results API (#130), so one server, and `TestClient` tests in pytest |
| Ranking metric | total PNL only · ROI only · both | both: total PNL, and ROI for wallets that pass the minimum activity rules | total PNL alone favors large wallets and ROI alone rewards small lucky wallets (trader-ranking spec) |

## 6. What is NOT designed yet

Mapping proxy wallets to their owners' wallets and real time data are SonarX's
second phase, so they have no boxes in Figure 2 on purpose. The source of the
latest price for open positions is still an open question (Q3 in #107), so a
live run takes the prices on the command line. Hosting the dashboard for
SonarX's clients, and refreshing the results on a schedule, are left for
CPSC 491.
