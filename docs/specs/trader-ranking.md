# Specification — Trader ranking and trading behavior metrics

> Epic: #29 · Stories: #30, #31 · Task: #54
> Owner: Justin Cox · Sprint: 2 · Status: draft

*This document explains how the system ranks proxy wallets based on profitability and describes their trading behavior. It uses the results from the position matching and PNL specification (#55) to create two rankings (#30) and four metrics (#31) that show how each wallet trades. The team defined these rules and metrics specifically for this project.*

The two objectives it serves, quoted from proposal §2:

> Objective 2.1: Compute the PNL and return on investment for each proxy
> wallet and produce a leaderboard of the most profitable traders.

> Objective 2.2: Analyze the trading behaviors of each ranked wallet,
> including win rate, average entry price, market categories traded, and
> position holding period.

## Scope

**In scope.** Phase 1 focuses only on proxy wallets and uses the same 12-month time period as the position specification, which was set by our mentor on October 20, 2026 (#20).

The document defines how to calculate each wallet's total PNL and return on investment (ROI), along with the minimum activity required to be included. It also explains two rankings: one based on total PNL and another based on ROI, including how ties are handled. Finally, it defines four metrics used to describe trading behavior: win rate, average entry price, market categories traded, and how long positions are held.

**Out of scope.** This document does not cover how positions, lots, or PNL are calculated, since those are explained in the position specification (#55). It also does not cover linking proxy wallets to their owner (EOA) wallets, which is planned for Phase 2. Real-time data is also outside the scope of this document.

The document does not specify which database tables or columns store each piece of information, as that is covered in docs/specs/data-sources.md (#25). Finally, it does not explain how the dashboard displays the rankings or metrics, which is covered in #33.

### Pipeline steps

This document defines step 5. The numbering is the one used in the position
spec and in the data flow diagrams in `docs/design/data-flow.md` (#58): a
process in a diagram and a step here always mean the same thing.

| Step | Name | Defined in |
|---|---|---|
| 1 | Extract trades and market resolutions | `docs/specs/data-sources.md` (#25) |
| 2 | Build positions and cost basis lots | Position spec (#55), FR-1 to FR-7 |
| 3 | Match positions to resolutions and set status | Position spec (#55), FR-8 to FR-10 |
| 4 | Calculate realized and unrealized PNL | Position spec (#55), FR-11 to FR-15 |
| 5 | Rank wallets and calculate trading metrics | This document, FR-1 to FR-18 |
| 6 | Send results to the dashboard | Dashboard documents (#33) |

Step 5 reads only the output of step 4 (each position's status, realized PNL,
unrealized PNL and incomplete flag) plus the trades behind it. It does not
recompute PNL.

## Definitions

The terms already defined in the position specification, such as proxy wallet, outcome token, trade, position, lot, closed and open, realized PNL, and unrealized PNL, keep the same meaning in this document.

The table below introduces the new terms used throughout this document and explains what each one means in the context of this project.

| Term | Meaning in this project |
|---|---|
| Incomplete position | A position flagged under position spec FR-5 because it sold more shares than its lots held. This means some of its PNL could not be matched. |
| Incomplete wallet | A wallet flagged under position spec FR-15 because at least one of its positions is incomplete. |
| Window | The 12-month period ending at T. Only trades that fall within this period are included. |
| Total PNL | The wallet's realized and unrealized PNL added together across all its positions. |
| Total amount spent | The total amount a wallet spent on buys during the window, calculated by multiplying shares by price per share. This includes shares that were later sold as well as shares still held. |
| Return on investment (ROI) | The wallet's total PNL divided by its total amount spent. |
| PNL ranking | A ranking of all wallets based on total PNL, with the highest PNL ranked first (FR-4, FR-5). |
| ROI ranking | A ranking of eligible wallets based on ROI, with the highest ROI ranked first (FR-7, FR-8). |
| Eligible wallet | A wallet that meets all the minimum activity requirements (FR-6). Only eligible wallets are included in the ROI ranking. |
| Ranked wallet | A wallet that appears in the top N of either the PNL or ROI ranking. Trading metrics are calculated for every ranked wallet (FR-11). |
| Winning position | A closed position with a realized PNL greater than zero. |
| Entry price | The price paid per share when buying. Each share is priced between 0.00 and 1.00, reflecting the market's estimated probability of that outcome [3]. |
| Category | A label used to group markets by topic, taken from the market data (Q3 asks where this information comes from). |
| Holding period | The amount of time, in days, between a position's first buy and when it is closed. |

### Minimum activity thresholds

Starting values, kept in configuration and printed with every ranking
(FR-9). Q2 asks our mentor to confirm them.

| Threshold | Starting value |
|---|---|
| Distinct markets traded in the window | at least 10 |
| Trades (buys and sells) in the window | at least 30 |
| Total amount spent | at least 1,000 USD |
| Ranking size N (each ranking) | 100 |

## Functional requirements

The following values are the initial thresholds used by the system. They are stored in the configuration and displayed alongside every ranking (FR-9). These values may change after our mentor reviews and confirms them in Q2.

| ID | Requirement | Story |
|---|---|---|
| FR-1 | When the ranking runs for as of time T, the system shall calculate each wallet's total PNL by adding its realized and unrealized PNL across all positions, using the results from the position specification. | #30 |
| FR-2 | When the ranking runs, the system shall calculate each wallet's total amount spent by adding the shares multiplied by the price per share for every buy made during the 12-month window. | #30 |
| FR-3 | If a wallet's total amount spent is greater than zero, the system shall calculate its ROI by dividing total PNL by total amount spent. If the amount spent is zero, ROI will be left empty. | #30 |
| FR-4 | The PNL ranking shall order all wallets from highest to lowest total PNL. Rank 1 goes to the wallet with the highest PNL. Wallets with negative PNL will rank below wallets with positive PNL. | #30 |
| FR-5 | If two wallets have the same total PNL (to the nearest cent), the system shall use the following tie-breakers in order: higher ROI (empty ROI ranks below a wallet with a value), higher total amount spent, earlier first trade in the window, and then wallet address in alphabetical order. This ensures every wallet has a unique rank. | #30 |
| FR-6 | The ROI ranking shall only include wallets that meet the minimum requirements for distinct markets traded, number of trades, and total amount spent. The PNL ranking will still include all wallets, regardless of these requirements. | #30 |
| FR-7 | The ROI ranking shall order eligible wallets from highest to lowest ROI. | #30 |
| FR-8 | If two eligible wallets have the same ROI (to four decimal places), the system shall use the following tie-breakers in order: higher total PNL, higher total amount spent, earlier first trade in the window, and then wallet address in alphabetical order. This ensures every wallet has a unique rank. | #30 |
| FR-9 | Each ranking shall return the top N wallets and display the thresholds and ranking size used to generate it. | #30 |
| FR-10 | If a wallet is flagged as incomplete, that flag shall also appear on its row in every ranking where it is included. | #30 |
| FR-11 | The metrics process shall calculate win rate, average entry price, market categories traded, and holding period for every ranked wallet. | #31 |
| FR-12 | The win rate shall be calculated by dividing the number of winning positions by the total number of closed positions that are not incomplete. | #31 |
| FR-13 | Open and incomplete positions shall be excluded from win rate and holding period calculations. The system shall also report the number of open and incomplete positions for each wallet. | #31 |
| FR-14 | The average entry price shall be calculated by adding the shares multiplied by their price per share for every buy in the window, then dividing that amount by the total number of shares bought. Sells are ignored. | #31 |
| FR-15 | For each wallet, the system shall report every market category it has traded, the percentage of its total amount spent in each category, and the total PNL for each category. It shall also identify the primary category, which is the category where the wallet spent the most. Markets without a category shall be labeled `Uncategorized`. | #31 |
| FR-16 | The holding period for each closed position shall be calculated using the time between its first buy and its closing time. The closing time is either the trade that reduces the position to zero shares or the market resolution time, if the market resolves first. The system shall report the average and median holding periods in days. | #31 |
| FR-17 | For open positions, the system shall report their age separately from the holding period of closed positions. Age is calculated by subtracting the first buy time from T. | #31 |
| FR-18 | If a metric cannot be calculated because there is nothing to divide or average (such as no closed positions or no buys), the system shall leave it empty instead of reporting zero. | #31 |
FR-6 exists so that one lucky bet on a nearly empty wallet cannot take the top
of the ROI ranking: ROI is a ratio, and a ratio over a tiny amount spent is
easy to inflate. Total PNL is a dollar amount, so FR-4 leaves the PNL ranking
unfiltered; Q2 asks whether that is right. FR-13 leaves incomplete positions
out of the win rate and the holding period because their PNL and first buy
time are partly unknown when the window starts after the wallet began
trading, the same reason position spec FR-5 flags them. Q1 asks whether
incomplete wallets should be ranked at all.

FR-14 will always produce a value between 0 and 1 because every share is priced between 0.00 and 1.00. This price represents the market's estimated probability of an outcome [3]. In other words, the average entry price shows the average probability assigned to the outcomes the wallet bought, weighted by the number of shares purchased.

FR-18 is important because an empty value and a 0% win rate mean two different things. An empty win rate means there were no closed positions to calculate it from, while a 0% win rate means the wallet had closed positions but none of them were profitable.

### Formulas

For each wallet, the system calculates the following values using trades from the 12-month window ending at T:

```
total PNL          = sum of realized PNL and unrealized PNL across all positions
total amount spent = sum of shares × price per share across all buys
ROI                = total PNL ÷ total amount spent (if total amount spent > 0)

win rate           = winning positions ÷ closed positions that are not incomplete
avg entry price    = total cost of buys ÷ total shares bought
category share     = amount spent in a category ÷ total amount spent
holding period     = close time − first buy time (for each closed position)
```

The rankings use the following order to determine each wallet's position. If two wallets have the same value, the next rule is used to break the tie.

```
PNL ranking (all wallets)          ROI ranking (eligible wallets only)
1. total PNL, highest first        1. ROI, highest first
2. ROI, highest first              2. total PNL, highest first
3. total amount spent, highest     3. total amount spent, highest
4. first trade, earliest first     4. first trade, earliest first
5. wallet address, alphabetical    5. wallet address, alphabetical
```

### Worked example, computed by hand

**Ranking.** The example uses five fictional wallets, all evaluated at the same point in time (T) and using the starting thresholds.

Wallet W comes from the worked example in the position specification. In that example, market M1 resolved YES, leaving the wallet with a total PNL of -6.00 and total spending of 120.00 (70.00 + 50.00). It made 4 trades across 2 different markets.

| Wallet | Markets | Trades | Total amount spent | Total PNL | ROI | PNL rank | Eligible | ROI rank |
|---|---|---|---|---|---|---|---|---|
| X | 12 | 40 | 5,000.00 | 1,000.00 | 20.0% | 2 | yes | 2 |
| Y | 15 | 60 | 2,000.00 | 1,000.00 | 50.0% | 1 | yes | 1 |
| Z | 3 | 8 | 400.00 | 900.00 | 225.0% | 3 | no | none |
| W | 2 | 4 | 120.00 | −6.00 | −5.0% | 4 | no | none |
| V | 20 | 100 | 8,000.00 | −200.00 | −2.5% | 5 | yes | 3 |

- X and Y both have a total PNL of 1,000.00, so FR-5 uses ROI to break the tie. Y comes out ahead with a 50% ROI (1,000 ÷ 2,000), compared to X's 20% ROI (1,000 ÷ 5,000).

- Z has the highest ROI out of all five wallets, but it doesn't meet any of the three minimum requirements. It only traded in 3 markets instead of 10, made 8 trades instead of 30, and spent 400 instead of the required 1,000. Because of FR-6, Z is left out of the ROI ranking. However, it still places 3rd in the PNL ranking since those minimum requirements don't apply there. W is excluded from the ROI ranking for the same reason.

- W has a PNL of -6.00, which puts it above V at -200.00. Even though both wallets lost money, W had the smaller loss, so it ranks higher.

**Metrics for wallet W.** Position A comes from the position specification and represents a YES position in M1. The wallet bought 100 shares at 0.40 and another 50 shares at 0.60, then sold 120 shares at 0.70. Position B is a NO position in M2, where the wallet bought 200 shares at 0.25 before the market resolved YES.

For this example, I also made up the market categories and dates. M1 falls under Politics, while M2 falls under Crypto. The first buy for position A was on 2026-01-10, and M1 resolved on 2026-03-01. Position B's buy was on 2026-02-01, and M2 resolved on 2026-02-21. The evaluation time (T) is 2026-04-01.

| Metric | Calculation | Result |
|---|---|---|
| Total amount spent | (100 × 0.40) + (50 × 0.60) + (200 × 0.25) = 40 + 30 + 50 | 120.00 |
| Total PNL (M1 resolved) | 44.00 + (−50.00) | −6.00 |
| ROI | −6.00 ÷ 120.00 | −5.0% |
| Win rate | A wins (44.00 > 0), B loses (−50.00); 1 ÷ 2 | 50% |
| Average entry price | 120.00 ÷ (100 + 50 + 200) = 120 ÷ 350 | 0.3429 |
| Category share of total amount spent | Politics 70 ÷ 120, Crypto 50 ÷ 120 | 58.3%, 41.7% |
| PNL by category | Politics 44.00, Crypto −50.00 | primary: Politics |
| Holding period | A: 2026-01-10 to 2026-03-01 = 50 days; B: 2026-02-01 to 2026-02-21 = 20 days | average 35, median 35 days |

The average entry price checks out: the three buys cost 120.00 for a total of 350 shares. Dividing 120 by 350 gives 0.342857, which rounds to 0.3429.

If M1 had not resolved by T and its latest YES price was 0.55, position A would still be open under position spec FR-10. This would change the metrics as follows:

| Metric | Result | Why |
|---|---|---|
| Total PNL | −19.50 | 32.00 − 1.50 − 50.00 |
| ROI | −16.25% | −19.50 ÷ 120.00 |
| Win rate | 0% (0 of 1) | A is open and leaves the win rate (FR-13); only B counts, and it lost |
| Holding period | average 20, median 20 days | only B counts (FR-13) |
| Open positions | 1 | A, reported separately with its age at T (FR-17) |
| Average entry price | 0.3429 | unchanged: it uses buys only (FR-14) |

## Non-functional requirements

| ID | Requirement | Why it matters here |
|---|---|---|
| NFR-1 | Running the ranking again with the same positions, trades, and T must produce the exact same ranks and ordering. | FR-5 and FR-8 use the wallet address as the final tie-breaker, so the order should never come down to chance. This also matters for #28, where we compare our rankings against outside sources. If the order changes between runs, it becomes harder to tell whether there are actual differences. |
| NFR-2 | PNL, shares, prices, and ratios must be stored as exact decimals, not binary floating-point values. Rounding should only happen when displaying results or making the tie comparisons required by FR-5 and FR-8. | ROI and win rate are calculated using divisions of sums. Rounding values too early could change the order of two wallets with very similar results. |
| NFR-3 | Every ranking row and metric must be traceable back to the positions and trades used to calculate it. | For #28, we need to be able to explain differences between our rankings and outside leaderboards. That means being able to show which positions and trades contributed to each wallet's results. |
| NFR-4 | Every ranking output must include the as-of time, time window, thresholds, and value of N used for that run. | Without these details, it would be difficult to compare rankings from different runs or reproduce the same results later. |


## Sources

[3] Polymarket. Polymarket 101. Polymarket Documentation.
https://docs.polymarket.com/polymarket-101 (accessed Oct. 26, 2026).
