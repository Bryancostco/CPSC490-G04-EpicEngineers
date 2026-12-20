> Epic: #24 · Stories: #25, #26, #27 · Task: #59
> Owner: Justin Cox · Sprint: 2 · Status: draft
> Specification: [`../specs/pnl-calculation.md`](../specs/pnl-calculation.md)

# Design — Sequence of one PNL run

*This diagram shows how the different parts of the PNL pipeline work together during a single run. It follows the process from pulling trades and market resolutions from SonarX's Snowflake database to building positions, calculating realized and unrealized PNL, and saving the results.

The lifelines represent the components listed in architecture.md, while the step numbers match the pipeline steps in the specification. Every component and connection shown here reflects a decision the team has already made. Anything that hasn't been decided yet is covered in §4 and §5 rather than included in the diagram.*

## 1. The picture

Figure 1 follows a single pipeline run for a given as-of time T, starting with the first query and ending when the results are saved. The process moves from top to bottom. Solid arrows represent calls between components, dashed arrows show the responses, and arrows looping back to the same lifeline represent work handled internally by that component.

![The sequence diagram shows the flow of a single PNL run across five components. Pull trades first queries SonarX's Snowflake database for trades and market resolutions, then passes both sets of data to Build positions. That component creates the positions and FIFO lots, matches them against the market resolutions, and marks each position as open or closed before sending them to Compute PNL. Compute PNL then calculates realized and unrealized PNL, totals the results for each wallet, and saves everything to Results storage.](diagrams/pnl-run-sequence.png)

*Figure 1 — UML sequence diagram of one PNL run. It answers one question: in
what order do the components talk to each other, and what do they pass, when
the pipeline runs once? Source:
[`diagrams/pnl-run-sequence.mmd`](diagrams/pnl-run-sequence.mmd). Step numbers
and FR numbers are from [`pnl-calculation.md`](../specs/pnl-calculation.md).*

The diagram follows a single PNL run across five components. Pull trades starts by querying SonarX's Snowflake database for trades and market resolutions, then sends both to Build positions. Build positions creates the positions and FIFO lots, matches them against the market resolutions, and marks each position as open or closed before passing them to Compute PNL. From there, Compute PNL calculates realized and unrealized PNL, totals everything per wallet, and saves the results to Results storage.

## 2. Lifelines

One lifeline for each component in the high level architecture in
[`architecture.md`](architecture.md) that takes part in a run.

| Lifeline | Box in `architecture.md` | What it does in a run | Pipeline step |
|---|---|---|---|
| SonarX-owned Snowflake database | SonarX-owned Snowflake database | Answers the two queries; it is outside our system | none (data source) |
| Pull trades | Pull trades | Queries trades and market resolutions, and hands both on | 1 |
| Build positions | Build positions | Groups trades into positions and FIFO lots, then sets each position open or closed | 2 and 3 |
| Compute PnL | Compute PnL | Computes realized and unrealized PNL per position and per wallet | 4 |
| Results storage | Results storage (pending #52) | Receives the saved results | none (storage) |

## 3. Messages, in order

| Order | From → to | What is sent or done | Step | Specification |
|---|---|---|---|---|
| 1 | Pull trades → Snowflake | Query Polymarket trades within the 12-month window ending at T. | 1 | `docs/specs/data-sources.md` (#25) |
| 2 | Snowflake → Pull trades | Return the trades. | 1 | same |
| 3 | Pull trades → Snowflake | Query the market resolutions. | 1 | same |
| 4 | Snowflake → Pull trades | Return the market resolutions. | 1 | same |
| 5 | Pull trades → Build positions | Pass both the trades and market resolutions to Build positions. | 1 to 2 | |
| 6 | Build positions (itself) | Group trades into one position per wallet, market, and outcome token. Process trades in chain order, create a lot for each buy, and take shares from the oldest lot first when processing sales. Add the realized PNL from each sale and flag a position as incomplete if a sale exceeds the shares available in its lots. | 2 | FR-1 to FR-7 (#26, #27) |
| 7 | Build positions (itself) | Match each position to its market resolution and mark it as open or closed. | 3 | FR-8 to FR-10 (#26) |
| 8 | Build positions → Compute PnL | Pass the positions along with their remaining lots, status, incomplete flag, realized PNL from sales, and payout per share for resolved markets. | 3 to 4 | |
| 9 | Compute PnL (itself) | Realize the value of lots still held in resolved markets, mark open positions using the latest price, and set unrealized PNL to zero for closed positions. Then total the results for each wallet and carry over its incomplete flag. | 4 | FR-11 to FR-15 (#27) |
| 10 | Compute PnL → Results storage | Save the PNL results for each position and wallet. | none | |

Messages 1–4 all belong to step 1, which pnl-calculation.md describes as "Extract trades and market resolutions." The trades and resolutions are queried separately because they are two different types of data, so each gets its own pair of arrows in the diagram.

## 4. Choices to confirm in review

DIAGRAMS.md §5 explains that every arrow in a diagram represents a claim about how two components depend on each other. Figure 1 makes four claims that haven't been explicitly confirmed in any existing document. These are proposals for the first draft, so the team should review each one and decide whether to keep it or make changes when reviewing this pull request.

| Proposal | Why it is not already settled | Where it shows in Figure 1 |
|---|---|---|
| **Build positions handles steps 2 and 3.** There is no separate component for matching positions to market resolutions. | `architecture.md` shows a single component between Pull trades and Compute PnL, but the specification splits this work into steps 2 and 3. The data flow design (#58) also shows them as two separate processes (2.0 and 3.0). | Messages 6 and 7 both appear on the Build positions lifeline. |
| **Compute PnL writes directly to Results storage.** | `architecture.md` shows the flow as Compute PnL → Rank wallets → Data results → Results storage. However, this issue focuses on a run that ends with writing the PNL results. Ranking (step 5, specified in #54) is outside the scope of this run. | Message 10 goes directly from Compute PnL to Results storage. |
| **Positions and lots are passed between components but are not saved.** Only the PNL results are saved. | The data flow design (#58) shows stores between the pipeline steps (D1 trades and resolutions, D2 positions and lots, D3 wallet PNL). Which of these are actually saved is a storage decision that depends on #52. NFR-3 in the specification also requires results to be traceable back to their lots, which may mean positions and lots need to be saved as well. | Message 8 passes the positions between components. No message sends anything to Results storage until message 10. |
| **Pull trades retrieves market resolutions as well as trades.** | The component is named "Pull trades", even though step 1 includes both trades and market resolutions. | Messages 1 to 4. |

## 5. Left out on purpose

A box or arrow nobody has chosen would break `DIAGRAMS.md` §5, so these are
named here and not drawn.

- **What starts a run.** The team hasn't decided whether a run will be started by a scheduler, command, or button. The note at the top of Figure 1 says so. The data flow design (#58) also lists the refresh schedule as not yet designed.
- **Where the latest price comes from.** This is still an open question in Q3 of the specification. The data flow design (#58) suggests using the most recent trade, which would require Compute PnL to have access to the trades. Figure 1 leaves this out until Q3 is answered.
- **Failures and retries**, such as a query that fails or a write that does not go through. No behavior has been decided.
- **What happens when the same T is run again.** The team still needs to decide whether saved results should be replaced or added to. NFR-1 requires identical results for identical inputs, while the storage decision is still pending #52.
- **Ranking and trading metrics (step 5, #54), and serving the dashboard (step 6, #33).** Both happen after the pipeline run covered in this document.
- **Storage technology and the stack.** These decisions are being handled in #52.
- **Events other than buys and sells** (splits, merges, redemptions, transfers). This is still an open question under Q4 of the specification.
- **Phase 2:** linking proxy wallets to their owner wallets and supporting real-time data.

## 6. What was checked and what was not

Checked by comparing Figure 1 against the documents it references. Every lifeline matches a component in `architecture.md`, and messages 5 and 8 follow the existing arrows from Pull trades → Build positions and Build positions → Compute PnL. Messages 1–4 represent the requests and responses shown by the "Source data" arrow between the database and Pull trades. Message 10 does not match an existing arrow in `architecture.md`; it is the second proposal listed in §4. The step numbers and FR ranges also match the pipeline steps and functional requirements tables in [`pnl-calculation.md`](../specs/pnl-calculation.md).

Not checked: whether SonarX's data can actually be queried using two separate queries (the SonarX schema document has not been received yet; see #57 and #25); whether the team agrees with the proposals in §4; and whether the exported image still matches the Mermaid source after any later edits. Both should be re-exported together to make sure they stay in sync.