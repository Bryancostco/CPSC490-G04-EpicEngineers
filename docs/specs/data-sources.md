# Specification — Data sources: Polymarket trades and market resolutions

> Epic: #24 · Stories: #25 · Feature: #83 · Task: #104
> Owner: Justin Cox · Sprint: 4 · Status: draft; SonarX table and column names not yet checked (#103)

How the pipeline acquires data from SonarX's Snowflake database, what window, in what format, and what the extract stage must ensure before position matching can begin. This is the first step in the pipeline. Questions regarding columns and tables are handled by this document regarding the PNL and ranking requirements.

The objective it serves, quoted from proposal §2:

> Objective 1.1: Collect all Polymarket market resolutions and trades from
> SonarX's Polygon blockchain data stored in Snowflake over a historical
> period agreed upon with SonarX.

## Scope

In scope: SonarX's Polygon data on Polymarket trades and resolution of those trades is pulled by us at a point in time T. The window used is 12 months prior to T. Our mentor defined the Phase 1 window on Oct 20, 2026 ([#20](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/20#issuecomment-6330393347)) and this window can be expanded later. We pull trades by the proxy wallet (the wallet that holds a user's shares on chain). What are the two only queries, what data do they return, what is the order of the rows, and what checks are performed on each row.

Out of scope: Matching a proxy wallet to its owner (EOA) wallet (phase 2). Real time data. The current price of open positions. This is open question Q3 in `pnl-calculation.md`. What is done with the rows after the extract step, found in `pnl-calculation.md` (#26, #27) and `trader-ranking.md` (#54). Writing to SonarX's database. We do not do this.

## Definitions

| Term | Meaning in this project |
|---|---|
| As of time T | The moment a run describes. Every query only sees trades and resolutions before T. |
| Window | The 12 months that end at T: block time at or after T minus 12 months, and before T. |
| Chain order | The order trades happened on Polygon: by block number, then by position in the block (log index). |
| SonarX Console | SonarX's web console, which holds its data catalog and data dictionaries. The team received access on Nov 19, 2026 (#153). |
| Source schema | The table and column names the queries use, kept in one place (`SourceSchema` in `prototype/src/database/extract.py`) so they can be changed without touching the queries. |

## Fields the pipeline needs

Each row has one field, what uses that field, and what is currently used in the prototype. The SonarX field is populated by #103 using the SonarX Console. Until then, currently the prototype uses placeholder names.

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

These are the acceptance criteria of #25, quoted verbatim:

- [ ] The historical time window is written in docs/specs/data-sources.md and confirmed by our SonarX mentor (linked meeting notes or comment).
- [ ] When the trade query runs in Snowflake, the system shall return each Polymarket trade in the window with proxy wallet address, market, outcome, side, price, share amount, and timestamp.
- [ ] When the resolution query runs, the system shall return the resolved outcome and resolution time for every market that appears in the trade results.
- [ ] A teammate who did not write the queries reruns them and gets the same row counts.

The first is detailed in Scope above and links to Erel's comment from Oct 20. The second and third are satisfied by the current prototype using the fixture data: `prototype/tests/unit/test_extract.py` ensures the window, order, and fields are correct (14 tests) and `test_records.py` ensures the row checks from DS-FR-5 and DS-FR-6 are satisfied (18 tests). For all four, tests are performed on the actual SonarX data in the spring once #103 is completed.

## Current status

The queries are implemented and tested (`prototype/src/database/extract.py`) and the row translation is found in `records.py`. In the `SourceSchema` the table and column names are all currently placeholders, denoted as PROVISIONAL in the code. The team has had access to the SonarX Console (with data dictionaries and a data catalog) since November 2026. Access was confirmed on Nov 28, 2026 (#153). Finding the actual names (via #103) will be Objective 1.1 in the spring. For now, we use the fake dataset and the worked example.

## Open questions

| Question | Owner | Needed by |
|---|---|---|
| DS-Q1. Which SonarX tables hold Polymarket trades and market resolutions, and which column holds each field in the table above? (SonarX Console, then Sergio) | Justin Cox | spring week 1 (#103) |
| DS-Q2. Does one fill appear once, or once for each side of the trade? If both sides appear, which column says which proxy wallet bought and which sold? (ask Sergio) | Justin Cox | before the first live run |
| DS-Q3. Are SonarX's block times stored in UTC, and with a time zone? DS-FR-6 stops the run on a time without one. (ask Sergio) | Justin Cox | before the first live run |
| DS-Q4. Is a resolution's payout stored per outcome token, or only as a winning outcome? The prototype expects a payout for each token. (ask Sergio) | Justin Cox | before the first live run |
| Trading fees, the latest price, events other than buys and sells, and payouts other than 1.00 or 0.00 are open questions Q2 to Q5 in `pnl-calculation.md`, and their answers come from the same tables. | Bryan Orozco | as listed there |
