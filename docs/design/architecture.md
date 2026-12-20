# Design — Wallet analytics architecture

> Epic: #24, #29, #33 · Stories: #25, #26 · Feature: #85
> Owner: Kyle Quach · Sprint: 3 · Status: updated for the Final proposal (Dec 2026)
> Specifications: [`../specs/pnl-calculation.md`](../specs/pnl-calculation.md), [`../specs/trader-ranking.md`](../specs/trader-ranking.md), [`../specs/dashboard.md`](../specs/dashboard.md)

## 1. System context

What/who is outside of our system and what enters our system. Our system only reads from Snowflake which is owned by SonarX. SonarX clients do not interact with the system or the results file. Instead they will only interact with a dashboard.

![System context: SonarX's Snowflake database, outside our system, sends trades and resolutions to our PNL pipeline. The pipeline writes rankings and wallet summaries to a SQLite results file, the dashboard reads the precomputed results from that file, and SonarX clients view the leaderboard and wallet pages.](diagrams/architecture-context.png)
*Figure 1. System context. The database is external, and clients interact only with the dashboard. Source: [`diagrams/architecture-context.mmd`](diagrams/architecture-context.mmd).*

## 2. High level architecture

Our system currently runs as a batch job at a specific time T. Since each step uses the output from the previous step, each step can be individually tested using fixtures. At the end of a run, one snapshot is published to our results SQLite file. Both the dashboard and the results API use only this file (NFR-2 for the dashboard). While a client is waiting no PNL is recalculated on the pages.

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

The tables read from and written by our system are detailed in our [`data-model.md`](data-model.md). The data stores and processes between SonarX’s data and the dashboard are illustrated in our [`data-flow.md`](data-flow.md). These are not repeated in this document. The components mentioned above correspond to the level 1 data flow as such: 1.0 corresponds to Pull trades, 2.0 corresponds to Build positions, 3.0 corresponds to Match resolutions, 4.0 corresponds to Compute PNL, 5.0 corresponds to Rank wallets and Behavior metrics, and 6.0 corresponds to the dashboard and results API.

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

SonarX’s second component (mapping proxy wallets to their owner wallets and real time data) intentionally does not have any boxes on Figure 2. The source of the real time price for open positions is still unknown (Q3 in #107). For a live system, these prices would be inputted via the command line. Having the dashboard for SonarX’s use and periodically updating the results are to be completed by CPSC 491.