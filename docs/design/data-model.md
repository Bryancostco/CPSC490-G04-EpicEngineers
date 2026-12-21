> Epic: #24, #29 · Stories: #26, #27, #30, #31 · Task: #57
> Owner: Justin Cox · Sprint: 2 · Status: draft
> Specifications: [`../specs/pnl-calculation.md`](../specs/pnl-calculation.md), [`../specs/trader-ranking.md`](../specs/trader-ranking.md)

# Design — Data model for the SonarX tables we read and the tables we create

*This section covers what the PNL pipeline gets from SonarX and how we use that data to build our own tables. It focuses on the four main tables: positions, lots, wallet PNL and wallet metrics.*

**Heads up: we don't have the SonarX tables yet.** We have had access to SonarX’s Console since November 19, 2026. However, we have not compared the SonarX tables to our requirements. For this reason, the two SonarX tables in Figure 1 are based on our interpretation of what we need from the tables. Their names, columns and keys are still guesses for now which is why they're marked inferred. The four tables on our side come straight from the two specifications and don't depend on how SonarX names or structures its data.

## 1. The picture

Figure 1 shows how all the tables fit together. The pipeline pulls trades and market resolutions from SonarX then groups the trades into positions and lots which are used to calculate the wallet totals and trading metrics.

![The ER diagram shows the two inferred SonarX tables (trades and resolutions) feeding into our own tables. Multiple trades can belong to one position and each buy trade can create at most one lot. A position can have zero or more lots and link to at most one resolution. Each wallet PNL row combines the results from one or more positions and can have at most one wallet metrics row.](diagrams/data-model.png)

*Figure 1 — ER diagram showing the SonarX source tables (still inferred and based on our assumptions) alongside the tables we create. It shows what data we read and store and how the tables relate to each other. Editable source: `diagrams/data-model.mmd`.*

Comments on our columns point to the requirements that need them. FR numbers refer to the position spec unless marked "ranking".

Figure 1 starts with the two types of data we get from SonarX: the trades each wallet makes and the results of the markets those trades belong to. These two boxes have also not been compared to the tables in SonarX’s Console. Therefore, they represent what the pipeline needs based on what we think is needed and are inferred. We use the trades to build a position for each wallet, market and outcome (YES or NO) then create a lot for each buy so sales can be matched against the oldest purchase first. A position closes when the market resolves or when the wallet runs out of shares and each position keeps track of its own PNL.

The wallet PNL table adds up all of a wallet's positions into one total. The wallet metrics table stores the numbers we use to rank and describe traders like ROI, win rate and average entry price. The tables we create come directly from requirements in the PNL and ranking specs. We left out anything that hasn't been decided yet such as tracking exactly which lots each sale uses up. Those details are covered in the design document. Once we receive SonarX's schema documents we'll check the two source tables against them and record which document and date we used.

## 2. The tables we create

| Table | One row for each | Key | Why it exists |
|---|---|---|---|
| `POSITION` | proxy wallet, market, outcome token and as of time | `position_id` | FR-1 groups trades into one position per wallet, market and outcome token. It holds open or closed status, the incomplete flag, and realized and unrealized PNL. |
| `LOT` | buy added to a position | `lot_id` | FR-3 adds a lot for every buy. FIFO (FR-6) shrinks `shares_remaining` as sales come in. |
| `WALLET_PNL` | wallet and as of time | `wallet_address` + `as_of_time` | FR-14 sums a wallet's positions into realized, unrealized and total PNL. |
| `WALLET_METRICS` | ranked wallet and as of time | `wallet_address` + `as_of_time` | The ranking spec's amount spent, ROI, ranks, win rate, average entry price, holding period, open and incomplete counts and primary category. |

## 3. How the tables connect

| Link | Cardinality | In plain words |
|---|---|---|
| Trade → position | many trades to exactly one position | every trade lands in one wallet, market and outcome token position (FR-1) |
| Buy trade → lot | one buy to at most one lot | a buy makes a lot; a sell makes none (FR-3, FR-4) |
| Position → lot | one position to zero or more lots | zero when the first trade is a sell we cannot match (FR-5) |
| Resolution → position | one resolution to zero or more positions | a position has at most one resolution at or before T (FR-8 to FR-10); a market with no resolution yet has none |
| Wallet PNL → position | one wallet row to one or more positions | the totals add up the wallet's positions (FR-14) |
| Wallet PNL → wallet metrics | one to zero or one | metrics are built for ranked wallets (ranking FR-11) |

## 4. SonarX source tables: inferred until checked

| Drawn as | What our specs need from it | Status |
|---|---|---|
| SonarX trades (inferred) | wallet, market, outcome token, buy or sell, price per share, shares, chain order (block, then position in block) and time | inferred: Console access received Nov 19, 2026; columns to be checked in spring Objective 1.1 |
| SonarX resolutions (inferred) | resolved outcome, payout per share, resolution time | inferred: same as trades |

The column names in these two boxes are just based on what the specs need and are not actual SonarX column names. Figuring out which SonarX tables and columns contain each field is part of `docs/specs/data-sources.md` (#25). Task #57 also asks us to compare these fields against the SonarX schema documents. We haven't done that check yet:

| SonarX schema source | Access received on | Checked against Figure 1 on |
|---|---|---|
| SonarX Console: Data Catalog and Data Dictionary | 2026-11-19 | scheduled for spring week 1 (Objective 1.1) |


## 5. Choices to confirm and things left out

These are just proposals for the first draft so please confirm or change them during review since the data model will likely stick around longer than the sprint.

- **Rows are keyed by `as_of_time`**, so running the pipeline again for a different T won't overwrite the results from the first run.
- **Per position PNL is stored on `POSITION`.** `data-flow.md` (#58) says the PNL store holds PNL per position and per wallet so one of these two documents will need to change.
- **Rank, ROI and amount spent live in `WALLET_METRICS`** instead of having a separate ranking table.
- **Keys like `position_id` and `lot_id` are generated ids** that we chose so each lot can reference its position using one column.

We also left out a few things on purpose because the specs haven't decided how to handle them yet. Adding something that hasn't been agreed on would go against `DIAGRAMS.md` §5:

- **Which lots each sale used up.** The position spec (NFR-3) requires every result to be traceable back to its trades and lots but right now we only store `shares_remaining`. Whether we need another table to track this is something the team needs to decide.
- **Per category breakdown.** Ranking FR-15 reports how much was spent in each category and the PNL for each one. For now we only store `primary_category` because we still don't know which SonarX column holds a market's category (ranking Q3).
- **Fees and events other than buys and sells** such as splits, merges and redemptions (position spec open questions).
- **First buy time, close time and open position age.** The ranking spec calculates these from trades so we don't store them separately.
- **Owner (EOA) wallet links and real-time data:** Phase 2.

## 6. What was checked and what was not

We checked the two specs against the diagram and every column in our four tables points to a requirement. The same goes for the relationships listed in §3. What we haven't checked yet is whether the SonarX columns in §4 are correct, whether each SonarX trade has a single column key and whether the exported image still matches the Mermaid source after future edits. Both should be re-exported together whenever the diagram changes.
