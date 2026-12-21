# Specification — Data sources: Polymarket trades and market resolutions

> Epic: #24 · Stories: #25 · Feature: #83 · Task: #104
> Owner: Justin Cox · Sprint: 4 · Status: draft; SonarX table and column names not yet checked (#103)

This covers how the pipeline gets data from SonarX's Snowflake database including the time window, format and what needs to be checked before position matching can start. This is the first step in the pipeline. The PNL and ranking specs cover what the pipeline needs to do with that data and the requirements for the tables and columns.

The objective it serves, quoted from proposal §2:

> Objective 1.1: Collect all Polymarket market resolutions and trades from
> SonarX's Polygon blockchain data stored in Snowflake over a historical
> period agreed upon with SonarX.

## Scope

**In scope:** We pull SonarX's Polygon data for Polymarket trades and market resolutions at a specific point in time T. The time window covers the 12 months leading up to T. Our mentor set this window for Phase 1 on Oct 20, 2026 ([#20](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/20#issuecomment-6330393347)) but we can expand it later. Trades are pulled using the proxy wallet which is the wallet that holds a user's shares on chain. This document covers the two queries we run, what data they return, how the rows are ordered and what checks we perform on each row.

**Out of scope:** Matching a proxy wallet to its owner (EOA) wallet is part of Phase 2. We also aren't covering real-time data or the current price of open positions. The current price is still an open question under Q3 in `pnl-calculation.md`. What happens to the rows after extraction is covered in `pnl-calculation.md` (#26, #27) and `trader-ranking.md` (#54). We only read from SonarX and do not write anything back to its database.
## Definitions

| Term | Meaning in this project |
|---|---|
| As of time T | The moment a run describes. Every query only sees trades and resolutions before T. |
| Window | The 12 months that end at T: block time at or after T minus 12 months, and before T. |
| Chain order | The order trades happened on Polygon: by block number, then by position in the block (log index). |
| SonarX Console | SonarX's web console, which holds its data catalog and data dictionaries. The team received access on Nov 19, 2026 (#153). |
| Source schema | The table and column names the queries use, kept in one place (`SourceSchema` in `prototype/src/database/extract.py`) so they can be changed without touching the queries. |

## Fields the pipeline needs

Each row shows the field we need, what uses it and what the prototype currently uses. Task #103 will fill in the actual SonarX field names using the SonarX Console. Until then the prototype uses placeholder names.

| Field | Used by | Type | Prototype column (placeholder) | SonarX table and column |
|---|---|---|---|---|
| Proxy wallet address | positions (pnl FR-1) | text | `WALLET_ADDRESS` | to map in #103 |
| Market | positions, resolutions | text | `MARKET_ID` | to map in #103 |
| Outcome token | positions (pnl FR-1) | text | `OUTCOME_TOKEN` | to map in #103 |
| Side, buy or sell | lots (pnl FR-3, FR-6) | text | `SIDE` | to map in #103 |
| Shares | lots, PNL | exact decimal | `SHARES` | to map in #103 |
| Price per share | cost basis, ROI | exact decimal, 0.00 to 1.00 | `PRICE` | to map in #103 |
| Block number | chain order | integer | `BLOCK_NUMBER` | to map in #103 |
| Position in block | chain order | integer | `LOG_INDEX` | to map in #103 |
| Block time | window, holding period | time with time zone | `BLOCK_TIME` | to map in #103 |
| Resolution time | open or closed status (pnl FR-8) | time with time zone | `RESOLVED_AT` | to map in #103 |
| Payout per share for each outcome token | realized PNL (pnl FR-11) | exact decimal per token | `PAYOUT_PER_SHARE` | to map in #103 |

## Functional requirements

| ID | Requirement |
|---|---|
| DS-FR-1 | When a run starts for an as of time T, the system shall read every Polymarket trade whose block time is at or after T minus 12 months and before T. |
| DS-FR-2 | When the trade query runs, the system shall return each trade with its proxy wallet address, market, outcome token, side, shares, price per share, block number, position in block and block time. |
| DS-FR-3 | When the trade query runs, the system shall return the trades in chain order: by block number, then by position in the block. |
| DS-FR-4 | When the resolution query runs, the system shall return the resolution time and the payout per share of each outcome token for every market that appears in the trade results and resolved at or before T. |
| DS-FR-5 | The system shall read shares, price and payout as exact decimal values, never as binary floating point arithmetic (pnl NFR-2). |
| DS-FR-6 | If a row is missing a field, has a side other than buy or sell, has a time without a time zone, or has a number that cannot be read, then the system shall stop the run and name the field, rather than skip the row. |
| DS-FR-7 | The system shall only run read only `SELECT` queries against SonarX's database. |
| DS-FR-8 | The system shall take table and column names only from the source schema, and shall refuse a name that is not a plain Snowflake identifier. |
| DS-FR-9 | If a query fails, then the system shall stop with an error that names the kind of failure and shall not print the connection settings or the password. |

## Non-functional requirements

| ID | Requirement |
|---|---|
| DS-NFR-1 | Reproducible: running both queries twice for the same T returns the same rows, so a teammate who reruns them gets the same row counts. |
| DS-NFR-2 | Credentials come only from the `SNOWFLAKE_` environment variables and never appear in code, logs or documents (implementation design §3). |
| DS-NFR-3 | The queries and the row checks are tested without a live connection, on fixtures and a fake connection that records the SQL it was given. |
| DS-NFR-4 | Changing a SonarX table or column name changes only the source schema, not the queries or the code after extraction. |

## Acceptance criteria (epic level)

These are the acceptance criteria for #25 copied directly from the issue:

- [ ] The historical time window is written in docs/specs/data-sources.md and confirmed by our SonarX mentor (linked meeting notes or comment).
- [ ] When the trade query runs in Snowflake, the system shall return each Polymarket trade in the window with proxy wallet address, market, outcome, side, price, share amount, and timestamp.
- [ ] When the resolution query runs, the system shall return the resolved outcome and resolution time for every market that appears in the trade results.
- [ ] A teammate who did not write the queries reruns them and gets the same row counts.

The first criterion is covered in the Scope section above and links to Erel's comment from Oct 20. The second and third are covered by the current prototype using fixture data. `prototype/tests/unit/test_extract.py` checks that the time window, row order and required fields are correct (14 tests) while `test_records.py` checks the row validation rules from DS-FR-5 and DS-FR-6 (18 tests). All four criteria will be tested again using actual SonarX data in the spring once #103 is completed.

## Current status

The queries are already implemented and tested in `prototype/src/database/extract.py` and the row translation is handled in `records.py`. The table and column names in `SourceSchema` are still placeholders and are marked as PROVISIONAL in the code. The team has had access to the SonarX Console, including its data dictionaries and data catalog, since November 2026. Access was confirmed on Nov 28, 2026 (#153). Finding the actual table and column names through #103 will be Objective 1.1 in the spring. Until then we're using the fake dataset and the worked example.

## Open questions

| Question | Owner | Needed by |
|---|---|---|
| DS-Q1. Which SonarX tables hold Polymarket trades and market resolutions, and which column holds each field in the table above? (SonarX Console, then Sergio) | Justin Cox | spring week 1 (#103) |
| DS-Q2. Does one fill appear once, or once for each side of the trade? If both sides appear, which column says which proxy wallet bought and which sold? (ask Sergio) | Justin Cox | before the first live run |
| DS-Q3. Are SonarX's block times stored in UTC, and with a time zone? DS-FR-6 stops the run on a time without one. (ask Sergio) | Justin Cox | before the first live run |
| DS-Q4. Is a resolution's payout stored per outcome token, or only as a winning outcome? The prototype expects a payout for each token. (ask Sergio) | Justin Cox | before the first live run |
| Trading fees, the latest price, events other than buys and sells, and payouts other than 1.00 or 0.00 are open questions Q2 to Q5 in `pnl-calculation.md`, and their answers come from the same tables. | Bryan Orozco | as listed there |
