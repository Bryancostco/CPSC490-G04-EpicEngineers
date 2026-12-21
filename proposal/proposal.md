# Project Proposal — Polygon Prediction Market PNL and Trader Profitability Analytics

Department of Computer Science
CPSC 490 Undergraduate Seminar in Computer Science — Proposal for Capstone Project

**Group 04 — Epic Engineers** · Sponsor: SonarX
Authors: Orozco, Bryan (Bryancostco), Cox, Justin (justincox8), De Belen, Leila (leiladb), Quach, Kyle (kyquach)
Repository: https://github.com/Bryancostco/CPSC490-G04-EpicEngineers
Date: December 20, 2026

## 0. Abstract  
Polymarket is a prediction market on the Polygon blockchain where users trade shares in the outcomes of real world events [1]. Every trade is public on chain, but the raw records show what a wallet bought and sold, not how much it gained or lost, and the sites that rank Polymarket traders show who profits most without explaining what drives a trader's results. In this project, sponsored by SonarX, we build a profit and loss (PNL) accounting tool for Polymarket on SonarX's Polygon blockchain data in Snowflake. A Python pipeline reads Polymarket trades and market resolutions, groups each proxy wallet's trades into positions, matches every sale against the oldest shares bought first, and computes realized and unrealized PNL with exact decimal arithmetic. We check the computed PNL for a sample of at least 25 wallets against Predicts.guru and Polymarket Analytics, rank wallets by total PNL and by return on investment, and measure the trading behaviors that separate the top 100 traders from all other wallets. A client facing dashboard, with a leaderboard and a wallet lookup page, is built to answer the questions our SonarX mentor approved, with every page loading in under 3 seconds on our demo data. This semester we created a specification for each of our goals, designed the architecture, data model, data flow and pipeline, and created a prototype that implements the entire pipeline, both dashboard pages, the behavior metrics and the rankings on our example data. There is a hand solved example verified within the 276 passing tests and all pages load in under 6 milliseconds using our example data. Next semester, in CPSC 491, we complete the pipeline on SonarX's data, validate it, and build and demonstrate the dashboard. The sections below cover related work and the problems we address, our goals and approach, the environment, specifications and designs, the expected outcomes, the spring timeline, and our use of AI tools.

## 1. Introduction  
Polymarket is a prediction market that involves trading shares in the results of real world events [1]. Unlike normal gambling, users trade with one another rather than against a house. The value of a contract will change according to what people believe [1]. Each market has a "Yes" and a "No" result to a question. If a user believes an event will occur they will purchase "Yes" shares. If a user believes an event will not occur they will purchase "No" shares [1]. Shares range from $0.00 to $1.00. If an event does occur then each share for the occurring result will receive $1.00 and each share for the not occurring result will receive $0 [1], [3].

For instance, if a user believes that an event will occur and purchases a $0.70 "Yes" share, another user can purchase the opposite side of this trade (perhaps because they believe the event will not occur). If the event does occur then the first user will receive $1.00 for their share and will make a $0.30 profit. If the event does not occur then the first user will receive $0 for their share and will have lost their $0.70 paid. Additionally, before the event occurs, the first user can sell their share to another user for the current price. This will cause any profit or loss to be realized earlier. Most users will do all of these actions across multiple markets by purchasing in several parts, selling some shares early and holding others until the event occurs. This is the reason it is difficult to determine a user's actual profit and loss based off of their transactions.

Polymarket operates on Polygon, which is "a global network of aggregated blockchains" [2]. Polymarket operates on this because anyone can join with just an internet connection, users have control over their money, all transactions are publicly visible on the blockchain, and transactions are fast and cheap [3]. Since all transactions are on the blockchain, every user's transaction history is visible. Our sponsor, SonarX, gathers this data from Polygon and provides it to their customers in Snowflake. For our project, we use SonarX's Polygon data to create a profit and loss tracking system for Polymarket as well as a system to identify the top users and what gives these users an advantage.

There are currently multiple systems that track Polymarket users. In section §1.1 we will compare four of these systems. For instance, Predicts.guru and Polymarket Analytics already allow a user to find the profit and loss of a user [4], [5]. However, our system gets its data from SonarX and does not get its data from these systems. Additionally, these two systems are used as references to ensure the accuracy of our system. Our system is different from these because it provides information on how profit and loss is calculated. Also, our system was made to serve institutional users from SonarX rather than individual users. Our system provides the profit and loss for both open and closed positions as well as what gives the top users their advantage over all other users.

We solve two issues regarding the data and current systems. Currently, the Polygon blockchain provides information on what transactions a user has made, but does not provide the profit and loss of a user. Current systems provide information on which users make the most profit, but do not provide information on what causes this. Solving the first issue will allow us to rank users using numbers that can be explained. Solving the second issue will provide information on what causes a user to be successful. Additionally, we solve two business issues for SonarX. SonarX needs to be able to provide information on the profit and loss of Polymarket users to potential customers. Not all customers are technical so providing a visual system will allow these customers to utilize this information. Finally, SonarX’s competitors are also creating these types of systems due to the increasing demand for analytics on prediction markets for institutional use. Thus, SonarX needs a system using their own data to remain competitive.

### 1.1 Related Work
| Existing approach | What it does | Pros | Cons | Why ours differs |
|---|---|---|---|---|
| Polymarket Analytics  |“Real-time analytics for Polymarket prediction markets. Track whale wallets and insider-sized trades, follow the traders with the best P&L, pull historical price data on any market, and see open interest and volume across every event” [4].  | Has a whale tracker that allows people to see large trades, and allows them to understand its positioning, and detects unusual activity [4]. People can look up other user’s positions and their own portfolio [4]. Market data is updated regularly [4].  | “The data is pulled from third-party APIs and blockchain sources”, meaning data can be delayed or not completely accurate. Tracking the whale wallets does not guarantee users land a successful trade as well [4].   | We compute PNL from SonarX's own Polygon data with a stated method (first in, first out cost basis, defined in §4), and we use this site as one of our two benchmarks for checking our numbers. |
| Predicts.guru  | “Predicts.guru provides free wallet analytics based on public Polymarket trading data. Review profit and loss, win rate, markets traded, and open positions” [5]. | Users can use website for free with no sign-up needed [5]. Users can compare wallets side-by-side for easier access [5].  | “Only public Polymarket activity is covered. A trader using several addresses appears as separate wallets, transfers between addresses are not linked, and trading on other venues is out of scope” [5].  | Like this site we report PNL, win rate and positions per wallet, but we also rank wallets and measure the behaviors behind their results. It is our second benchmark. We share its limit of treating each address as its own wallet; linking addresses to their owner is SonarX's Phase 2. |
| Polycopy   | “Mirror traders and strategies on the best copy trading platform for Polymarket” [6].  | No experience is needed, which is useful for first time users of Polymarket [6]. Has bots to make it easier to copy traders, and strategies [6]. Also has paper bots to simulate trade [6].  | If the bot is mirroring a trader that is losing money, the user will also lose money [6]. | We do not place or copy trades. We explain past results, so a reader can judge a trader's record before deciding to follow anyone. |
| Polytrackhq.app  | “The #1 Polymarket whale tracker. Follow smart money traders with proven 60%+ win rates. Real-time wallet tracking, P&L analytics, and instant alerts when whales make moves” [7]. | Allows for whale tracking and the ability to mirror traders on the same platform [7]. Users are able to monitor the market  in real time [7]. | Mirroring successful traders does not guarantee users make a profit [7]. Users are dependent on trades of other Polymarket users [7].  | Instead of real time alerts on large trades, we analyze a 12 month history to show which behaviors separate the top 100 traders from all other wallets. |

The four tools in the table fall into two groups. Polymarket Analytics and Predicts.guru are lookup tools: they show a wallet's profit and loss, its open positions and how it ranks [4], [5]. Polycopy and PolyTrack are following tools: they track large or successful traders and let users copy their trades, often in real time [6], [7]. Both groups answer the question of who is making money. None of the descriptions quoted in the table says how a wallet's profit and loss is calculated or why the top traders do better than everyone else, and with the following tools, copying a trader who starts losing means losing money too [6], [7].

Our project differs from each of them in three ways. First, the method is stated. Our PNL comes from SonarX's Polygon data through rules we publish in §4, so a client can see how every number was reached. The lookup tools note limits in their own data: figures pulled from third party sources that can be delayed [4], and addresses of one trader that are never linked [5]. Second, we treat the lookup tools as benchmarks rather than rivals: Objective 1.4 compares our PNL for at least 25 wallets with Predicts.guru and Polymarket Analytics and explains every difference. Third, we go past the leaderboard. Goal 2 measures win rate, average entry price, market categories and holding period for every ranked wallet and compares the top 100 traders with all others, which is the question the following tools leave to the user when they ask them to copy a trader. All of this is shown in a dashboard built for SonarX's clients, so the tool serves SonarX's business rather than individual bettors.

### 1.2 Problem Statements
| Problem | Addressed by |
|---|---|
| P1 - Polymarket’s blockchain data displays a trader’s wallet transactions, but it does not explain how there is profit and loss. | Goal 1 |
| P2 - Our competitors show who is profiting the most, but not the drive behind traders.  | Goal 2 |
| P3 - SonarX needs to visualize trader PNL for potential clients. | Goal 3 |
| P4 - Competitors of SonarX are building similar dashboards, we want SonarX to stay competitive.  | Goal 1,2,3 |

**P1.** Polymarket's blockchain data records each wallet's trades, but it does not say how much the wallet gained or lost. A position can be bought in several parts, partly sold, and held until its market resolves, so profit and loss has to be reconstructed from many records before it means anything. Goal 1 addresses this problem.

**P2.** The tools that exist rank traders by profit but do not show what drives that profit. A reader can see who is at the top of a leaderboard but not whether the result comes from many good trades, one lucky bet, early entry or a particular kind of market. Goal 2 addresses this problem.

**P3.** SonarX needs to show trader profit and loss to its clients, and not every client works with raw data or SQL. Without a visual way to read the results, the data is hard for those clients to use. Goal 3 addresses this problem.

**P4.** SonarX's competitors are building similar prediction market dashboards, and demand for prediction market analytics from institutions is growing. SonarX needs a comparable product built on its own data to stay competitive. All three goals address this problem together.

## 2. Goals and Objectives

We have determined three goals for our project. All relate to the issues discussed in the introduction. Our goals also correspond to the discussion we had at the initial meeting with SonarX. Phase 1 of our project deals with calculating the profit and loss of each proxy wallet using historical data. Phase 2 associates proxy wallets with their owner (EOA) wallets and uses real time data. We will leave Phase 2 as future work. Each goal is listed as an epic in the GitHub repository used by our team, and each objective is listed as a user story in the same repository.

**Goal 1: Compute the profit and loss of each Polymarket proxy wallet** [[epic:#24]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/24 "Goal 1: Compute the profit and loss of each Polymarket proxy wallet")

Objective 1.1: Collect all Polymarket market resolutions and trades from SonarX's Polygon blockchain data stored in Snowflake over a historical period agreed upon with SonarX. [[story:#25]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/25 "Objective 1.1: Collect all Polymarket market resolutions and trades from SonarX's Polygon blockchain data stored in Snowflake over a historical period agreed upon with SonarX")

Objective 1.2: Associate each wallet's transactions with their market resolution in order to determine whether each position is open or closed. [[story:#26]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/26 "Objective 1.2: Associate each wallet's transactions with their market resolution in order to determine whether each position is open or closed")

Objective 1.3: Compute the realized PNL for closed positions and the unrealized PNL for open positions for each proxy wallet. [[story:#27]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/27 "Objective 1.3: Compute the realized PNL for closed positions and the unrealized PNL for open positions for each proxy wallet")

Objective 1.4: Test the accuracy of the computed PNL by comparing a sample of at least 25 wallets, including both highly profitable and ordinary wallets, to data from Predicts.guru and Polymarket Analytics and note any discrepancies. [[story:#28]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/28 "Objective 1.4: Test the accuracy of the computed PNL by comparing a sample of at least 25 wallets, including both highly profitable and ordinary wallets, to data from Predicts.guru and Polymarket Analytics and note any discrepancies")

**Goal 2: Determine the most profitable traders and the factors that contribute to that profitability** [[epic:#29]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/29 "Goal 2: Determine the most profitable traders and the factors that contribute to that profitability")

Objective 2.1: Compute the PNL and return on investment for each proxy wallet and produce a leaderboard of the most profitable traders. [[story:#30]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/30 "Objective 2.1: Compute the PNL and return on investment for each proxy wallet and produce a leaderboard of the most profitable traders")

Objective 2.2: Analyze the trading behaviors of each ranked wallet, including win rate, average entry price, market categories traded, and position holding period. [[story:#31]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/31 "Objective 2.2: Analyze the trading behaviors of each ranked wallet, including win rate, average entry price, market categories traded, and position holding period")

Objective 2.3: Determine how the top 100 traders differ from the remaining wallets by comparing their trading behaviors to all other wallets, and note at least three observations regarding the differences between profitable and unprofitable traders. [[story:#32]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/32 "Objective 2.3: Determine how the top 100 traders differ from the remaining wallets by comparing their trading behaviors to all other wallets, and note at least three observations regarding the differences between profitable and unprofitable traders")

**Goal 3: Create a client-facing dashboard that allows for an easy interpretation of PNL data** [[epic:#33]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/33 "Goal 3: Create a client-facing dashboard that allows for an easy interpretation of PNL data")

Objective 3.1: Determine a list of questions that SonarX clients would like answered by the dashboard, and have this list approved by our SonarX mentor, prior to creating any aspect of the dashboard. [[story:#34]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/34 "Objective 3.1: Determine a list of questions that SonarX clients would like answered by the dashboard, and have this list approved by our SonarX mentor, prior to creating any aspect of the dashboard")

Objective 3.2: Create a leaderboard page to display the top traders and allow filtering and sorting of these traders. [[story:#35]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/35 "Objective 3.2: Create a leaderboard page to display the top traders and allow filtering and sorting of these traders")

Objective 3.3: Create a wallet lookup page to display a wallet's open and closed positions, realized and unrealized PNL, and trading behaviors. [[story:#36]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/36 "Objective 3.3: Create a wallet lookup page to display a wallet's open and closed positions, realized and unrealized PNL, and trading behaviors")

Objective 3.4: Create a fast dashboard where all pages load in under 3 seconds on our demo data. [[story:#37]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/37 "Objective 3.4: Create a fast dashboard where all pages load in under 3 seconds on our demo data")

Objective 3.5: Show a functional version of our dashboard to SonarX and note their feedback. [[story:#38]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/38 "Objective 3.5: Show a functional version of our dashboard to SonarX and note their feedback")

## 3. Proposed Approaches

How traders are ranked. We decided to use both total PNL and return on investment (ROI) to rank traders instead of relying on just one (Objective 2.1). Total PNL shows how much money a trader has made or lost, but it usually favors wallets with more capital. ROI shows profit as a percentage of the amount invested, making it easier to compare wallets of different sizes. However, smaller wallets could rank too highly because of a few lucky trades. To prevent this, we only include wallets that meet the minimum activity requirements in the ROI ranking. Having both metrics also allows clients to sort traders by either total PNL or ROI on the dashboard (Objective 3.2), giving them a better way to compare their performance.

How accuracy is validated. We decided to compare at least 25 wallets against Predicts.guru and Polymarket Analytics rather than relying only on internal checks (Objective 1.4). Comparing our results with these platforms helps us see whether our PNL calculations and trader rankings match their data. Internal checks are still useful during development because they help us find mistakes in our calculations, but they do not show whether our results match actual trading activity. By using both methods, we can check our calculations internally and make sure they also line up with external sources.

Scope. Our initial scope involves using historical proxy rather than owner wallets and real time data. This will allow us to compare the performance of our wallet rankings, PNL and ROI with external data (Polymarket Analytics) before incorporating real time data. This comparison will be done between weeks 5 and 7 in the spring after we map SonarX's tables. Real time data is constantly updating making errors and verification more difficult. Using historical proxy wallets allows for more steady data to analyze and easier verification. For phase 2, we will link proxy wallets to their owner wallets and then incorporate real time data.

Dashboard. Before building the dashboard, we worked with our mentor to decide what questions it should answer (Objective 3.1). We put together a document listing the questions clients would want answered, which Erel approved on November 5, 2026. We then used this list to decide what information to include on each page and how clients would navigate the dashboard. This helped us stay focused on what clients actually wanted instead of building pages first and having to make major changes later.
 

The implementation stack and tooling are detailed in §4.

## 4. Required Environment, Resources, and Planned Activities

### Environment and resources

This part lists every tool and resource the project depends on and why we chose it. Most of the environment was fixed by our sponsor or by the course; the rest follows from how the PNL pipeline is built, decided on November 5, 2026, and from where results are stored, decided on November 28, 2026. The dashboard framework, FastAPI, was chosen on November 29, 2026. [[task:#52]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/52 "Record the chosen prototype stack in CLAUDE.md and proposal §4")

#### Data: SonarX's Polygon blockchain data in Snowflake

All of our input data comes from SonarX's Polygon blockchain data, which holds Polymarket's trades and market resolutions. SonarX keeps this data in Snowflake, its main data warehouse, and our mentor confirmed at the kickoff meeting that our queries run there. Using SonarX's warehouse is a requirement of the project rather than a choice: the point of the tool is to show what SonarX's own data can answer for its clients. Phase 1 covers the last 12 months of Polygon data, a window our mentor set on October 20 and said could be extended later. [[task:#20]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/20 "SNX-1 Kickoff Meeting Notes (Oct 6, 2026)")

#### Access: SonarX's Slack channel and Snowflake credentials

Questions about tables and columns go to SonarX's data owner in the SonarX Slack channel, and SonarX issues Snowflake credentials and the schema documents for the Polymarket tables through that channel. We were given access to SonarX’s Console (which contains the data dictionaries and catalog containing the data) in November 2026. We verified this access on November 28. For Objective 1.1, we will map the fields in the Polymarket tables within this catalog to the fields required by our specifications. Until such a mapping exists, we will develop and test the prototype both on fixtures and on an artificial test dataset excluding the test requiring a live connection. [[task:#153]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/153 "Get SonarX console access and Snowflake credentials for all four members")

#### Language: Python 3.12, running outside Snowflake

The PNL pipeline is written in Python 3.12 and runs on our own machines, not inside Snowflake. We considered three options. Computing PNL in SQL inside Snowflake was rejected because matching sales against the oldest shares bought first, across partial sales, is hard to express and harder to test in SQL. Running Python inside Snowflake was rejected because it depends on what SonarX's account allows us to deploy. Python outside Snowflake reads the data once and keeps every rule in ordinary code, where the worked examples in our specifications become automated tests directly. SonarX allows open source tools and libraries, so nothing here needs a license.

#### Libraries: the Snowflake connector, exact decimals and local settings

The pipeline reads trades and resolutions through `snowflake-connector-python`, the connector Snowflake publishes for Python, pinned to version 5.2.0 in `prototype/requirements.txt` so every member and CI install the same build. Prices, share counts and profit and loss are held in Python's built in `decimal.Decimal` type and never in floating point, because binary floating point cannot represent most cent amounts exactly [11], [12], and small rounding errors summed over thousands of trades would make our totals disagree with the benchmarks we validate against. `python-dotenv` loads a local, untracked `.env` file so each member can supply Snowflake settings without putting them in the code. [[task:#62]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/62 "Wire prototype v0 infrastructure: project skeleton and Snowflake connection")

#### Configuration and secrets

Snowflake connection settings, including the password, are supplied only through environment variables, and the repository holds only `.env.example` with placeholder values. The implementation design forbids hardcoding a password or writing it to logs, screenshots, error messages or documentation, and the repository harness, which runs on every pull request, fails if a secret is committed. This keeps SonarX's credentials out of a repository that our instructor and classmates can read. [[task:#61]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/61 "Write docs/design/implementation.md (module layout, configuration, build order)")

#### Testing: pytest on fixtures

Tests are written with `pytest`, pinned to version 9.2.0, and live in `prototype/tests/`. Unit tests run on small fixtures, including the worked example in the PNL specification, whose expected results were computed by hand, so each functional requirement has a test that fails if its rule is removed. An integration test runs a smoke query against Snowflake when credentials are present and is skipped otherwise. We chose pytest because it is the standard test runner for Python and needs no extra setup to collect plain test functions.

#### Repository, board and continuous integration: GitHub

The code, specifications, designs and this proposal live in one GitHub repository, and our work is tracked as GitHub issues on a project board, with goals as epics and objectives as user stories, as the course requires. GitHub Actions runs three required checks on every pull request into our integration branch and our main branch: the repository harness, the prototype build and tests on Python 3.12, and a check that the pull request links its issue and discloses AI use. Branch protection requires those checks to pass, the branch to be up to date, and one approval from a teammate who did not write the change before anything merges. A workflow we added also closes the linked issues when a pull request merges into our integration branch, which GitHub does not do on its own. [[task:#82]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/82 "Bring repo in line with Sprint 3 instructions: auto close, issue chain, §4 prose")

#### Documents and the Word export: Markdown, Mermaid and pandoc

Every specification and design is a Markdown document in `docs/`, and most diagrams are written in Mermaid, as text files in `docs/design/diagrams/`, so they are versioned and reviewed like code. This proposal is written in Markdown as well and converted to the course Word template with pandoc and the course's filter, which is how it is submitted.

#### AI assistant: Claude

The team uses Claude, from Anthropic, through Claude Code and the Claude app, to draft documents, code and tests. Every commit an assistant helped write carries an `Assisted-by` trailer, and every change still passes the same review and checks as any other. §7 describes what the assistant did for each artifact and how we verified it.

#### Result storage: SQLite

The pipeline writes its computed rankings and wallet summaries to a SQLite database file, through `sqlite3` in Python's standard library, and the dashboard reads only from that file. We decided this on November 28, 2026, because the dashboard specification requires every page to load in under 3 seconds and to read results computed ahead of time rather than recomputing them. A SQLite read of a few hundred precomputed rows takes milliseconds on the same machine, needs no server, password or network connection, costs nothing, and runs in continuous integration with an in memory database, so the storage code is tested like the rest of the pipeline. Figures are stored as text and read back as `decimal.Decimal`, so the value on a page is exactly the value the calculation produced. We rejected writing results back into Snowflake for the prototype: SonarX shares its data read only, so it would need a Snowflake account of our own, every page load would spend warehouse compute, and resuming a suspended warehouse adds its startup time to the first page load. A hosted database such as PostgreSQL remains an option for CPSC 491 if the dashboard is deployed for several users; because the dashboard will read results through a small set of read functions, changing the store would not change the pages. [[task:#177]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/177 "Record the result storage decision (SQLite)") [[task:#131]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/131 "Precompute rankings and wallet summaries so pages read stored results")

#### Dashboard framework: FastAPI

The dashboard pages are built using FastAPI, a Python web framework. They use Jinja templates to display the pages and run through the uvicorn server. On November 28, 2026, Leila De Belen narrowed the choices down to Flask and FastAPI before deciding on FastAPI the next day. One reason for this choice was that the results API in #130 already uses FastAPI. This means we can eventually run the dashboard and API within the same application without needing another framework or server. It also allows us to use Python for both the dashboard and data pipeline. FastAPI also has a test client that lets us check individual pages using pytest during continuous integration without needing a browser or login credentials. Flask was another option and would have been slightly simpler for building pages, but it would mean maintaining two different web frameworks. Either way, the dashboard needs to display the leaderboard and wallet lookup pages described in the dashboard specification and page flow design. Both pages must use results that have already been calculated instead of running the calculations again, and each page must load in under 3 seconds using our demo data. The pages have been built with FastAPI, but they have not yet been connected to the results API. [[feature:#100]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/100 "Results API that serves the dashboard pages") [[task:#130]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/130 "Serve leaderboard and wallet results from precomputed tables") [[task:#132]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/132 "Measure every page's load time on the demo data and record the results")

### Specification and design documents

Each specification and design document is listed here with the objectives it serves, as it is added to `docs/specs/` or `docs/design/`.

The position matching and PNL specification, [`docs/specs/pnl-calculation.md`](../docs/specs/pnl-calculation.md), defines how trades become positions, how FIFO cost basis works, when a position is open or closed, and the realized and unrealized PNL formulas, with a worked example computed by hand. It serves Objective 1.2 and Objective 1.3. [[task:#55]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/55 "Draft docs/specs/pnl-calculation.md (Goal 1 definitions)")

<!-- inline:begin docs/specs/pnl-calculation.md (copied by scripts/inline_docs.py: edit docs/specs/pnl-calculation.md, then rerun the script) -->

### Specification — Position matching and PNL calculation

Epic: #24 · Stories: #26, #27 · Task: #55
Owner: Bryan Orozco · Sprint: 2 · Status: draft

*How the system turns a proxy wallet's Polymarket trades into positions,
decides whether each position is open or closed, and computes realized and
unrealized profit and loss (PNL). The prototype code for #26 and #27 is
tested against this document, and the validation in #28 checks it.*

The two objectives it serves, quoted from proposal §2:

Objective 1.2: Associate each wallet's transactions with their market
resolution in order to determine whether each position is open or closed.

Objective 1.3: Compute the realized PNL for closed positions and the
unrealized PNL for open positions for each proxy wallet.

**Scope**

**In scope.** Proxy wallets only (Phase 1). Trades and market resolutions
from SonarX's Polygon data in Snowflake over the last 12 months, the Phase 1
window our mentor set on Oct 20, 2026
([#20](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/20#issuecomment-6330393347)).
Grouping trades into positions, FIFO cost basis, open or closed status,
realized PNL, unrealized PNL, and wallet totals.

**Out of scope.** Linking proxy wallets to their owner (EOA) wallets, which is
Phase 2 and future work. Real time data. Ranking, return on investment and
trading behavior metrics, which belong to `docs/specs/trader-ranking.md`
(#54). Which tables and columns hold each field, which belongs to
`docs/specs/data-sources.md` (#25). How the dashboard shows any of this (#33).

***Pipeline steps***

The pipeline has six numbered steps. The data flow diagrams in
`docs/design/data-flow.md` (#58) number their processes the same way
(process 1.0 is step 1), so a process in a diagram and a step here always
mean the same thing.

| Step | Name | Defined in |
|---|---|---|
| 1 | Extract trades and market resolutions | `docs/specs/data-sources.md` (#25) |
| 2 | Build positions and cost basis lots | this document, FR-1 to FR-7 |
| 3 | Match positions to resolutions and set status | this document, FR-8 to FR-10 |
| 4 | Compute realized and unrealized PNL | this document, FR-11 to FR-15 |
| 5 | Rank wallets and compute trading metrics | `docs/specs/trader-ranking.md` (#54) |
| 6 | Serve results to the dashboard | dashboard documents (#33) |

**Definitions**

| Term | Meaning in this project |
|---|---|
| Proxy wallet | The wallet address that holds a Polymarket user's shares and appears on chain as the trader. Phase 1 computes PNL per proxy wallet. |
| EOA | Externally owned account: the owner wallet behind one or more proxy wallets. Phase 2 only. |
| Outcome token | One side of a market, such as YES or NO. Each outcome token is traded separately. |
| Trade | One fill in which a proxy wallet buys or sells shares of one outcome token at one price per share. |
| Position | All of one proxy wallet's shares in one outcome token of one market. |
| Lot | The shares from one buy, with the price per share paid. FIFO consumes lots oldest first. |
| Cost basis | What the shares still held cost, taken from the lots that remain. |
| FIFO cost basis | First in, first out: a sale is matched against the oldest lot first, at the price paid for it (FR-6). |
| Payout per share | What one share of an outcome token is worth once its market resolves, taken from the resolution data. A winning share pays 1.00 and a losing share 0.00 [3]. |
| Latest price | The price of the most recent trade in an outcome token at or before the as of time. |
| As of time (T) | The moment the calculation describes. Everything after T is ignored. |
| Realized PNL | Profit or loss that is locked in, from a sale or from the market resolving. |
| Unrealized PNL | Profit or loss on shares still held in a market that has not resolved, marked at the latest price. |

**Functional requirements**

Written in EARS form ("when a trigger happens, the system shall respond") so each
one becomes a test almost verbatim. FR-6 and FR-7 apply FIFO, the cost basis
our mentor set as the default on Oct 20, 2026
([#20](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/20#issuecomment-6330393347)).
FIFO is also the accepted method used by U.S. tax rules for when the specific shares sold cannot be determined individually [10]. This is also the cost method most people and systems are already familiar with.

| ID | Requirement | Story |
|---|---|---|
| FR-1 | When trades are loaded, the system shall group them into one position per proxy wallet, market and outcome token, so a wallet holding both YES and NO in one market has two positions. | #26 |
| FR-2 | When the system processes a position, it shall apply that position's trades in chain order: earlier block first, and within a block, earlier position in the block first. | #26 |
| FR-3 | When a trade is a buy, the system shall add a lot with the shares bought and the price per share paid. | #26 |
| FR-4 | When a trade is a sell, the system shall remove the sold shares from the position's lots under FR-6. | #26 |
| FR-5 | When a sell is for more shares than the position's lots hold, the system shall match only the shares that are held, mark the position as incomplete, and record how many shares were unmatched. | #26 |
| FR-6 | When a sale is matched, the system shall take shares from the oldest remaining lot first, and move to the next oldest lot only when the current one is empty. | #27 |
| FR-7 | When shares from a lot are sold, the system shall add (sale price − lot price) × shares sold from that lot to the position's realized PNL. | #27 |
| FR-8 | When a position's market has a resolution at or before T, the system shall mark the position closed. | #26 |
| FR-9 | When a position's market has no resolution at or before T and its lots hold zero shares, the system shall mark the position closed. | #26 |
| FR-10 | When a position's market has no resolution at or before T and its lots hold more than zero shares, the system shall mark the position open. | #26 |
| FR-11 | When a position's market resolves at or before T, the system shall add (payout per share − lot price) × shares for every lot still held to the position's realized PNL, using the payout per share from the resolution data. | #27 |
| FR-12 | When a position is open, the system shall set its unrealized PNL to the sum over its remaining lots of (latest price − lot price) × shares. | #27 |
| FR-13 | When a position is closed, the system shall set its unrealized PNL to zero. | #27 |
| FR-14 | When wallet totals are requested, the system shall report the sum of realized PNL, the sum of unrealized PNL, and their total, across all of the wallet's positions. | #27 |
| FR-15 | When any position in a wallet is incomplete under FR-5, the system shall flag the wallet's totals as incomplete. | #27 |

FR-5 exists because the window starts 12 months back. A wallet that bought
before the window and sold inside it has no lot to match against, and
inventing a cost for those shares would make its PNL look certain when it is
not.

FR-8 closes a position when its market resolves, whether or not the wallet
has redeemed its winning shares yet. Redemption turns shares into cash; it
does not change what the position earned. Polymarket describes winning
shares as redeemable for 1.00 each once the outcome is final [3].

***PNL formulas***

For a position, with lots *i* still held after all sales:

```
realized PNL   = Σ over sales  (sale price − lot price) × shares taken from that lot
               + Σ over lots i (payout per share − price_i) × shares_i      if resolved by T
unrealized PNL = Σ over lots i (latest price − price_i) × shares_i          if open at T
               = 0                                                          if closed at T
total PNL      = realized PNL + unrealized PNL
```

Unrealized PNL is marked at the latest market price, as our mentor set
([#20](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/20#issuecomment-6330393347)).

***Worked example, computed by hand***

A made up proxy wallet **W** with two positions. Prices are per share.

**Position A: W holds YES in market M1.**

| Time | Trade | Shares | Price | Lots after the trade |
|---|---|---|---|---|
| t1 | buy | 100 | 0.40 | L1: 100 @ 0.40 |
| t2 | buy | 50 | 0.60 | L1: 100 @ 0.40, L2: 50 @ 0.60 |
| t3 | sell | 120 | 0.70 | L2: 30 @ 0.60 |

The sale at t3 takes all 100 shares of L1, then 20 shares of L2 (FR-6):

| From | Shares | Calculation | Realized |
|---|---|---|---|
| L1 | 100 | (0.70 − 0.40) × 100 | 30.00 |
| L2 | 20 | (0.70 − 0.60) × 20 | 2.00 |
| **Sale total** | 120 | | **32.00** |

The cost basis method changes the answer: an average cost method prices all
150 shares at 70.00 ÷ 150 = 0.4667, so the same sale would realize
(0.70 − 0.4667) × 120 = 28.00 instead of 32.00.

What happens next depends on M1 at the as of time T:

| Case at T | Status | Realized | Unrealized | Total |
|---|---|---|---|---|
| M1 unresolved, latest YES price 0.55 | open (FR-10) | 32.00 | (0.55 − 0.60) × 30 = −1.50 | 30.50 |
| M1 resolved YES, payout 1.00 | closed (FR-8) | 32.00 + (1.00 − 0.60) × 30 = 44.00 | 0.00 | 44.00 |

Cash check for the resolved case: W paid 40.00 + 30.00 = 70.00, received
84.00 from the sale and 30 × 1.00 = 30.00 at resolution, so it ends 44.00
ahead, which matches.

**Position B: W holds NO in market M2.** W buys 200 NO shares at 0.25 (cost
50.00). M2 resolves YES, so NO pays 0.00: realized PNL is
(0.00 − 0.25) × 200 = −50.00, unrealized is 0.00, and the position is closed.

**Wallet W totals (FR-14):**

| Case for M1 | Realized | Unrealized | Total |
|---|---|---|---|
| M1 unresolved | 32.00 − 50.00 = −18.00 | −1.50 | −19.50 |
| M1 resolved YES | 44.00 − 50.00 = −6.00 | 0.00 | −6.00 |

**Non-functional requirements**

| ID | Requirement | Why it matters here |
|---|---|---|
| NFR-1 | Running the calculation twice on the same trades, resolutions and T gives identical results. | #25 asks a teammate to rerun our work and match it, and #28 compares our numbers against outside sources; neither works if results drift. |
| NFR-2 | Prices, shares and PNL are held as exact decimals, never binary floating point, and are rounded only when displayed. | PNL sums thousands of small differences such as 0.70 − 0.60; floating point error adds up across a 12 month window, because most decimal fractions have no exact binary form [11]. Python's `decimal` module does exact decimal arithmetic [12]. |
| NFR-3 | Every realized or unrealized figure can be traced back to the trades and lots that produced it. | #28 must explain any discrepancy with an outside source, which means showing the trades behind a number. |

**Acceptance criteria (epic level)**

- [ ] The prototype reproduces the worked example exactly, as tests that
      each fail if FR-6, FR-7, FR-8, FR-10, FR-11 or FR-12 is removed.
- [ ] A position with a sell larger than its lots is marked incomplete
      (FR-5), with a test.
- [ ] Every functional requirement cites #26 or #27, and every open
      question below has an owner.
- [ ] This document is listed in proposal §4 under Specification and design
      documents.

**Open questions**

| Question | Owner | Needed by |
|---|---|---|
| Q1. Should positions marked incomplete (FR-5) be left out of the leaderboard, shown with a warning, or fixed by loading earlier trades for those wallets only? (ask Erel) | Bryan Orozco | before ranking work in #30 |
| Q2. Do SonarX's Polymarket tables record trading fees per trade? If they do, realized PNL subtracts them; if not, we report PNL before fees and say so. (ask Sergio) | Bryan Orozco | before #27 is implemented |
| Q3. Which table and column give the latest price for an outcome token, and how fresh is it? (ask Sergio) | Bryan Orozco | before #27 is implemented |
| Q4. Besides buys and sells, which events change a wallet's shares in the data (for example splitting collateral into a YES and NO pair, merging a pair back, redeeming after resolution, or transfers between wallets), and how does each appear? Each needs its own requirement before #26 is built. (ask Sergio) | Bryan Orozco | before #26 is implemented |
| Q5. Can a market resolve with a payout per share other than 1.00 or 0.00? FR-11 already reads the payout from the data, so this only changes the test cases. (ask Sergio) | Bryan Orozco | before #27 tests |
| Q6. What tolerance between our PNL and the Polymarket leaderboard counts as a match? Our mentor said to set it together after a first pass. (ask Erel) | Bryan Orozco | before #28 |

**Sources**

Numbered as in proposal §8 References, so a citation means the same source everywhere.

[3] Polymarket. Polymarket 101. Polymarket Documentation.
https://docs.polymarket.com/polymarket-101 (accessed Oct. 24, 2026).

[10] Internal Revenue Service. Publication 550, Investment Income and Expenses,
chapter 4, "Basis of Investment Property" (first in first out rule for shares
that cannot be identified). https://www.irs.gov/publications/p550 (accessed Dec. 20, 2026).

[11] D. Goldberg. What every computer scientist should know about floating point
arithmetic. ACM Computing Surveys, vol. 23, no. 1, pp. 5 to 48, Mar. 1991.

[12] Python Software Foundation. decimal: Decimal fixed point and floating point
arithmetic. Python 3.12 documentation.
https://docs.python.org/3.12/library/decimal.html (accessed Dec. 20, 2026).

<!-- inline:end docs/specs/pnl-calculation.md -->

The trader ranking and behavior specification, [`docs/specs/trader-ranking.md`](../docs/specs/trader-ranking.md), defines how proxy wallets are ranked by total PNL and by return on investment (including the minimum activity rule and the tie breaks), and how win rate, average entry price, market categories traded, and position holding period are calculated, with a worked example computed by hand. It serves Objective 2.1 and Objective 2.2. [[task:#54]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/54 "Draft docs/specs/trader-ranking.md (Goal 2 definitions)")

<!-- inline:begin docs/specs/trader-ranking.md (copied by scripts/inline_docs.py: edit docs/specs/trader-ranking.md, then rerun the script) -->

### Specification — Trader ranking and trading behavior metrics

Epic: #29 · Stories: #30, #31 · Task: #54
Owner: Justin Cox · Sprint: 2 · Status: draft

*This document explains how the system ranks proxy wallets based on profitability and describes their trading behavior. It uses the results from the position matching and PNL specification (#55) to create two rankings (#30) and four metrics (#31) that show how each wallet trades. The team defined these rules and metrics specifically for this project.*

The two objectives it serves, quoted from proposal §2:

Objective 2.1: Compute the PNL and return on investment for each proxy
wallet and produce a leaderboard of the most profitable traders.

Objective 2.2: Analyze the trading behaviors of each ranked wallet,
including win rate, average entry price, market categories traded, and
position holding period.

**Scope**

**In scope.** Phase 1 focuses only on proxy wallets and uses the same 12-month time period as the position specification, which was set by our mentor on October 20, 2026 ([#20](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/20#issuecomment-6330393347)).

The document defines how to calculate each wallet's total PNL and return on investment (ROI), along with the minimum activity required to be included. It also explains two rankings: one based on total PNL and another based on ROI, including how ties are handled. Finally, it defines four metrics used to describe trading behavior: win rate, average entry price, market categories traded, and how long positions are held.

**Out of scope.** This document does not cover how positions, lots, or PNL are calculated, since those are explained in the position specification (#55). It also does not cover linking proxy wallets to their owner (EOA) wallets, which is planned for Phase 2. Real-time data is also outside the scope of this document.

The document does not specify which database tables or columns store each piece of information, as that is covered in docs/specs/data-sources.md (#25). Finally, it does not explain how the dashboard displays the rankings or metrics, which is covered in #33.

***Pipeline steps***

This document defines step 5. The numbering is the one used in the position
spec and in the data flow diagrams in `docs/design/data-flow.md` (#58): a
process in a diagram and a step here always mean the same thing.

| Step | Name | Defined in |
|---|---|---|
| 1 | Extract trades and market resolutions | `docs/specs/data-sources.md` (#25) |
| 2 | Build positions and cost basis lots | position spec (#55), FR-1 to FR-7 |
| 3 | Match positions to resolutions and set status | position spec (#55), FR-8 to FR-10 |
| 4 | Compute realized and unrealized PNL | position spec (#55), FR-11 to FR-15 |
| 5 | Rank wallets and compute trading metrics | this document, FR-1 to FR-18 |
| 6 | Serve results to the dashboard | dashboard documents (#33) |

Step 5 reads only the output of step 4 (each position's status, realized PNL,
unrealized PNL and incomplete flag) plus the trades behind it. It does not
recompute PNL.

**Definitions**

The terms already defined in the position specification, such as proxy wallet, outcome token, trade, position, lot, closed and open, realized PNL, and unrealized PNL, keep the same meaning in this document.

The table below introduces the new terms used throughout this document and explains what each one means in the context of this project.

| Term | Meaning in this project |
|---|---|
| Incomplete position | A position flagged under position spec FR-5: it sold more shares than its lots held, so part of its PNL could not be matched. |
| Incomplete wallet | A wallet flagged under position spec FR-15: at least one of its positions is incomplete. |
| Window | The 12 month period ending at T. Only trades inside it are used. |
| Total PNL | A wallet's realized PNL plus its unrealized PNL, summed across all its positions. |
| Total amount spent | What the wallet spent on every buy in the window: Σ shares × price per share. It counts buys whose shares were later sold or are still held. |
| Return on investment (ROI) | Total PNL divided by total amount spent. |
| PNL ranking | All wallets ordered by total PNL, highest first (FR-4, FR-5). |
| ROI ranking | Eligible wallets ordered by ROI, highest first (FR-7, FR-8). |
| Eligible wallet | A wallet that meets every threshold of the minimum activity rule (FR-6). Only eligible wallets appear in the ROI ranking. |
| Ranked wallet | A wallet in the top N of the PNL ranking or the ROI ranking. The metrics are computed for every ranked wallet (FR-11). |
| Winning position | A closed position whose realized PNL is greater than zero. |
| Entry price | The price per share paid on a buy. Every share is priced between 0.00 and 1.00, and the price reflects the market's belief in the probability of that outcome [3]. |
| Category | The label that groups markets by topic, taken from the market data (Q3 asks where it comes from). |
| Holding period | The time from a position's first buy to the moment it closes, in days. |

***Minimum activity thresholds***

Starting values, kept in configuration and printed with every ranking
(FR-9). Q2 asks our mentor to confirm them.

| Threshold | Starting value |
|---|---|
| Distinct markets traded in the window | at least 10 |
| Trades (buys and sells) in the window | at least 30 |
| Total amount spent | at least 1,000 USD |
| Ranking size N (each ranking) | 100 |

**Functional requirements**

The following values are the initial thresholds used by the system. They are stored in the configuration and displayed alongside every ranking (FR-9). These values may change after our mentor reviews and confirms them in Q2.

| ID | Requirement | Story |
|---|---|---|
| FR-1 | When the ranking runs for as of time T, the system shall set each wallet's total PNL to the sum of realized PNL and unrealized PNL across all of the wallet's positions, as computed by the position spec. | #30 |
| FR-2 | When the ranking runs, the system shall set each wallet's total amount spent to the sum of shares × price per share over every buy by the wallet in the window. | #30 |
| FR-3 | When a wallet's total amount spent is greater than zero, the system shall set its ROI to total PNL ÷ total amount spent; when it is zero, the system shall leave ROI empty. | #30 |
| FR-4 | When the PNL ranking is built, the system shall order all wallets by total PNL from highest to lowest, so rank 1 is the highest total PNL and wallets with negative total PNL rank below all wallets with positive total PNL. | #30 |
| FR-5 | When two wallets have the same total PNL, compared to the cent (0.01 USD), the system shall order them by higher ROI (a wallet with empty ROI after one with a value), then higher total amount spent, then earlier first trade in the window, then lower wallet address in alphabetical order, so every wallet gets a distinct rank. | #30 |
| FR-6 | When the ROI ranking is built, the system shall leave out any wallet that has fewer than the threshold number of distinct markets, trades or total amount spent. The PNL ranking is not filtered by this rule. | #30 |
| FR-7 | When the ROI ranking is built, the system shall order the eligible wallets by ROI from highest to lowest. | #30 |
| FR-8 | When two eligible wallets have the same ROI, compared to four decimal places (0.01 percentage points), the system shall order them by higher total PNL, then higher total amount spent, then earlier first trade in the window, then lower wallet address in alphabetical order, so every wallet gets a distinct rank. | #30 |
| FR-9 | When the ranking runs, the system shall return the top N wallets of each ranking and print the thresholds and N used. | #30 |
| FR-10 | When a wallet is incomplete, the system shall carry the incomplete flag onto its row in every ranking it appears in. | #30 |
| FR-11 | When the metrics run, the system shall output win rate, average entry price, market categories traded and holding period for every ranked wallet. | #31 |
| FR-12 | When the win rate of a wallet is requested, the system shall report the number of winning positions divided by the number of closed positions that are not incomplete. | #31 |
| FR-13 | When a position is open or incomplete, the system shall leave it out of the win rate and the holding period statistics, and report the number of open positions and the number of incomplete positions for the wallet. | #31 |
| FR-14 | When the average entry price of a wallet is requested, the system shall report Σ (shares × price per share) ÷ Σ shares over every buy by the wallet in the window, ignoring sells. | #31 |
| FR-15 | When the market categories of a wallet are requested, the system shall report each category traded, the share of the wallet's total amount spent in that category, the total PNL in that category, and the primary category (the one with the largest share of total amount spent). A market with no category is reported as `Uncategorized`. | #31 |
| FR-16 | When the holding period of a wallet is requested, the system shall set each closed position's holding period to its close time minus its first buy time, where the close time is the time of the trade that took the lots to zero shares or, if the market resolved first, the resolution time, and report the average (mean) and the median over those positions in days. | #31 |
| FR-17 | When an open position is reported, the system shall report its age as T minus its first buy time, separately from the holding period of closed positions. | #31 |
| FR-18 | When a metric has nothing to divide or average (no closed positions, or no buys), the system shall report it as empty, never as zero. | #31 |

FR-6 exists so that one lucky bet on a nearly empty wallet cannot take the top
of the ROI ranking: ROI is a ratio, and a ratio over a tiny amount spent is
easy to inflate. Total PNL is a dollar amount, so FR-4 leaves the PNL ranking
unfiltered; Q2 asks whether that is right. FR-13 leaves incomplete positions
out of the win rate and the holding period because their PNL and first buy
time are partly unknown when the window starts after the wallet began
trading, the same reason position spec FR-5 flags them. Q1 asks whether
incomplete wallets should be ranked at all.

FR-14 will always produce a value between 0 and 1 because every share is priced between 0.00 and 1.00. This price represents the market's estimated probability of an outcome [3]. Reading the price as a probability works because studies show the prediction tends to be accurate [8]. The price reflects a trader's beliefs only within a range, not exactly [9]. In other words, the average entry price shows the average probability assigned to the outcomes the wallet bought, weighted by the number of shares purchased.

FR-18 is important because an empty value and a 0% win rate mean two different things. An empty win rate means there were no closed positions to calculate it from, while a 0% win rate means the wallet had closed positions but none of them were profitable.

***Formulas***

For each wallet, the system calculates the following values using trades from the 12-month window ending at T:

```
total PNL          = Σ over positions (realized PNL + unrealized PNL)
total amount spent = Σ over buys (shares × price per share)
ROI                = total PNL ÷ total amount spent                 if total amount spent > 0

win rate           = winning positions ÷ closed positions that are not incomplete
avg entry price    = Σ over buys (shares × price) ÷ Σ over buys (shares)
category share     = amount spent in category ÷ total amount spent
holding period     = close time − first buy time                    per closed position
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

***Worked example, computed by hand***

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

For this example, we also made up the market categories and dates. M1 falls under Politics, while M2 falls under Crypto. The first buy for position A was on 2026-01-10, and M1 resolved on 2026-03-01. Position B's buy was on 2026-02-01, and M2 resolved on 2026-02-21. The evaluation time (T) is 2026-04-01.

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

**Non-functional requirements**

| ID | Requirement | Why it matters here |
|---|---|---|
| NFR-1 | Running the ranking twice on the same positions, trades and T gives the same ranks in the same order. | The tie breaks in FR-5 and FR-8 go down to the wallet address so no ties are left to chance; #28 compares our rankings against outside sources and a shifting order would hide real differences. |
| NFR-2 | PNL, shares, prices and ratios are held as exact decimals, never binary floating point, and are rounded only when displayed and for the tie comparisons in FR-5 and FR-8. | ROI and win rate are divisions of sums; rounding early can swap two close wallets. |
| NFR-3 | Every ranking row and metric can be traced back to the positions and trades that produced it. | #28 must explain any gap with an outside leaderboard, which means showing the positions behind a rank. |
| NFR-4 | Every ranking output states the as of time, the window, the thresholds and N it was run with. | A ranking cannot be compared or rerun without them. |

**Acceptance criteria (epic level)**

- [ ] The prototype reproduces both worked examples exactly, as tests that
      each fail if FR-3, FR-4, FR-5, FR-6, FR-7, FR-8, FR-12, FR-13, FR-14,
      FR-15 or FR-16 is removed.
- [ ] A wallet below any one threshold is left out of the ROI ranking but
      still appears in the PNL ranking, with a test (wallet Z).
- [ ] Running the ranking twice on the same data gives the same order in both
      rankings, with a test (NFR-1).
- [ ] A metric with nothing to divide is reported as empty rather than zero
      (FR-18), with a test.
- [ ] The metrics for at least 3 wallets match a hand calculation by a
      teammate who did not write the code.
- [ ] Every functional requirement cites #30 or #31, and every open question
      below has an owner.
- [ ] This document is listed in proposal §4 under Specification and design
      documents.

**Open questions**

| Question | Owner | Needed by |
|---|---|---|
| Q1. Should incomplete wallets (position spec Q1) be left out of the rankings, ranked with a warning, or ranked only after earlier trades are loaded for them? FR-10 only carries the flag for now. (ask Erel) | TBD | before ranking work in #30 |
| Q2. Are the starting thresholds (10 markets, 30 trades, 1,000 USD) and N = 100 right for the data we have? Should the minimum activity rule also apply to the PNL ranking? #30 names only the ROI ranking, so this draft leaves the PNL ranking unfiltered. (ask Erel) | TBD | before #30 is implemented |
| Q3. Which table and column give a market's category, does a market ever have more than one, and which one counts if so? FR-15 assumes one category per market. (ask Sergio) | TBD | before #31 is implemented |
| Q4. Should holding period be measured per position (first buy to close, as in FR-16) or per lot under FIFO? A wallet that keeps adding to a position gets a longer period per position than per lot. (ask Erel) | TBD | before #31 tests |
| Q5. Which wallets are "ranked wallets" for #31? FR-11 uses the top N of either ranking; the alternative is the PNL ranking only. (ask Erel) | TBD | before #31 is implemented |
| Q6. If SonarX has no trading fees (position spec Q2), total PNL and ROI are before fees. Do we say that on the rankings themselves or only in this document? (ask Sergio) | TBD | before #33 |
| Q7. Polymarket's documentation says trades use pUSD as collateral [3]. Which collateral token do trades in our 12 month window use, and can its amounts be treated as dollars one for one? This document writes amounts in USD. (ask Sergio) | TBD | before #30 is implemented |

**Sources**

Numbered as in proposal §8 References, so a citation means the same source everywhere.

[3] Polymarket. Polymarket 101. Polymarket Documentation.
https://docs.polymarket.com/polymarket-101 (accessed Oct. 26, 2026).

[8] J. Wolfers and E. Zitzewitz. Prediction markets. Journal of Economic
Perspectives, vol. 18, no. 2, pp. 107 to 126, 2004. doi:10.1257/0895330041371321.

[9] C. F. Manski. Interpreting the predictions of prediction markets. Economics
Letters, vol. 91, no. 3, pp. 425 to 429, Jun. 2006.

<!-- inline:end docs/specs/trader-ranking.md -->

The data source specification ([`docs/specs/data-sources.md`](../docs/specs/data-sources.md)) details what data is pulled from SonarX's Snowflake database by the pipeline (12 months prior to the as of time T, what fields must be in each market and trade resolution, the order of the rows, and what prevents a pipeline from running on a bad row). This satisfies Objective 1.1. The names for the columns and table in SonarX will be filled in when the tables are mapped in the spring. [[feature:#83]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/83 "Data source specification for Polymarket trades and market resolutions") [[task:#104]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/104 "Write docs/specs/data-sources.md (scope, requirements, acceptance criteria, open questions)")

<!-- inline:begin docs/specs/data-sources.md (copied by scripts/inline_docs.py: edit docs/specs/data-sources.md, then rerun the script) -->

### Specification — Data sources: Polymarket trades and market resolutions

Epic: #24 · Stories: #25 · Feature: #83 · Task: #104
Owner: Justin Cox · Sprint: 4 · Status: draft; SonarX table and column names not yet checked (#103)

This covers how the pipeline gets data from SonarX's Snowflake database including the time window, format and what needs to be checked before position matching can start. This is the first step in the pipeline. The PNL and ranking requirements leave the question of which SonarX tables and columns contain each field in this document.

The objective it serves, quoted from proposal §2:

Objective 1.1: Collect all Polymarket market resolutions and trades from
SonarX's Polygon blockchain data stored in Snowflake over a historical
period agreed upon with SonarX.

**Scope**

**In scope:** We pull SonarX's Polygon data for Polymarket trades and market resolutions at a specific point in time T. The time window covers the 12 months leading up to T. Our mentor set this window for Phase 1 on Oct 20, 2026 ([#20](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/20#issuecomment-6330393347)) but we can expand it later. Trades are pulled using the proxy wallet which is the wallet that holds a user's shares on chain. This document covers the two queries we run, what data they return, how the rows are ordered and what checks we perform on each row.

**Out of scope:** Matching a proxy wallet to its owner (EOA) wallet is part of Phase 2. We also aren't covering real-time data or the current price of open positions. The current price is still an open question under Q3 in `pnl-calculation.md`. What happens to the rows after extraction is covered in `pnl-calculation.md` (#26, #27) and `trader-ranking.md` (#54). We only read from SonarX and do not write anything back to its database.

**Definitions**

| Term | Meaning in this project |
|---|---|
| As of time T | The moment a run describes. Every query only sees trades and resolutions before T. |
| Window | The 12 months that end at T: block time at or after T minus 12 months, and before T. |
| Chain order | The order trades happened on Polygon: by block number, then by position in the block (log index). |
| SonarX Console | SonarX's web console, which holds its data catalog and data dictionaries. The team received access on Nov 19, 2026 (#153). |
| Source schema | The table and column names the queries use, kept in one place (`SourceSchema` in `prototype/src/database/extract.py`) so they can be changed without touching the queries. |

**Fields the pipeline needs**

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

**Functional requirements**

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

**Non-functional requirements**

| ID | Requirement |
|---|---|
| DS-NFR-1 | Reproducible: running both queries twice for the same T returns the same rows, so a teammate who reruns them gets the same row counts. |
| DS-NFR-2 | Credentials come only from the `SNOWFLAKE_` environment variables and never appear in code, logs or documents (implementation design §3). |
| DS-NFR-3 | The queries and the row checks are tested without a live connection, on fixtures and a fake connection that records the SQL it was given. |
| DS-NFR-4 | Changing a SonarX table or column name changes only the source schema, not the queries or the code after extraction. |

**Acceptance criteria (epic level)**

These are the acceptance criteria for #25 copied directly from the issue:

- [ ] The historical time window is written in docs/specs/data-sources.md and confirmed by our SonarX mentor (linked meeting notes or comment).
- [ ] When the trade query runs in Snowflake, the system shall return each Polymarket trade in the window with proxy wallet address, market, outcome, side, price, share amount, and timestamp.
- [ ] When the resolution query runs, the system shall return the resolved outcome and resolution time for every market that appears in the trade results.
- [ ] A teammate who did not write the queries reruns them and gets the same row counts.

The first criterion is covered in the Scope section above and links to Erel's comment from Oct 20. The second and third are covered by the current prototype using fixture data. `prototype/tests/unit/test_extract.py` checks that the time window, row order and required fields are correct (14 tests) while `test_records.py` checks the row validation rules from DS-FR-5 and DS-FR-6 (18 tests). All four criteria will be tested again using actual SonarX data in the spring once #103 is completed.

**Current status**

The queries are already implemented and tested in `prototype/src/database/extract.py` and the row translation is handled in `records.py`. The table and column names in `SourceSchema` are still placeholders and are marked as PROVISIONAL in the code. The team has had access to the SonarX Console, including its data dictionaries and data catalog, since November 2026. Access was confirmed on Nov 28, 2026 (#153). Finding the actual table and column names through #103 will be Objective 1.1 in the spring. Until then we're using the fake dataset and the worked example.

**Open questions**

| Question | Owner | Needed by |
|---|---|---|
| DS-Q1. Which SonarX tables hold Polymarket trades and market resolutions, and which column holds each field in the table above? (SonarX Console, then Sergio) | Justin Cox | spring week 1 (#103) |
| DS-Q2. Does one fill appear once, or once for each side of the trade? If both sides appear, which column says which proxy wallet bought and which sold? (ask Sergio) | Justin Cox | before the first live run |
| DS-Q3. Are SonarX's block times stored in UTC, and with a time zone? DS-FR-6 stops the run on a time without one. (ask Sergio) | Justin Cox | before the first live run |
| DS-Q4. Is a resolution's payout stored per outcome token, or only as a winning outcome? The prototype expects a payout for each token. (ask Sergio) | Justin Cox | before the first live run |
| Trading fees, the latest price, events other than buys and sells, and payouts other than 1.00 or 0.00 are open questions Q2 to Q5 in `pnl-calculation.md`, and their answers come from the same tables. | Bryan Orozco | as listed there |

<!-- inline:end docs/specs/data-sources.md -->

The dashboard question list, [`docs/specs/dashboard-questions.md`](../docs/specs/dashboard-questions.md), holds the questions SonarX clients want the dashboard to answer, the data behind each one, and the page that answers it. It serves Objective 3.1. [[task:#123]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/123 "Draft docs/specs/dashboard-questions.md from Erel's starting client questions")

<!-- inline:begin docs/specs/dashboard-questions.md (copied by scripts/inline_docs.py: edit docs/specs/dashboard-questions.md, then rerun the script) -->

### Dashboard Questions (Objective 3.1, #34)

**Status:** Approved by the mentor on November 5, 2026, with the changes below. Strategy labels (Section 4, item 3) are still open.

**Parent:** Goal 3 (#33)

**Related:** Performance requirement in #37

**1. Purpose**

This document lists the questions that SonarX clients want the PNL dashboard to answer. It also explains what data is needed for each question and which dashboard page will display the results. We agreed that no interface design would be merged until our mentor had reviewed and approved the list (see Section 6).

**2. Dashboard pages**

| Page | Purpose |
|------|---------|
| **P1. Trader Leaderboard** | Rank wallets by PNL over a selectable time window, with a consistency metric for each wallet |
| **P2. Trader Profile** | Drill-down on a single wallet: PNL history, positions, trades |
| **P3. Markets & Strategies** | Break down returns by market, category, and strategy. Showing all wallets together (Q8) is a stretch goal. |
| **P4. Early Movers** | Identify wallets that are consistently early on winning outcomes |

**3. Client questions**

Source column: **Mentor** = from mentor guidance (#20), **Proposed** = added by the team for mentor review.
Status column: result of the mentor's review on November 5, 2026.

| ID | Question | Data that answers it | Page | Source | Status |
|----|----------|----------------------|------|--------|--------|
| Q1 | Who are the most profitable traders over a given window, and how consistent are they? | Per-wallet realized PNL, unrealized PNL, total PNL, return on capital, and trade timestamps, aggregated over the selected window. Consistency metric: win rate (share of closed positions that were profitable) or share of total PNL from the wallet's top few trades. Count of resolved trades. | P1 | Mentor | Approved. Absorbs Q4. |
| Q2 | What markets and strategies drive their returns? | Per-wallet PNL grouped by market, market category, and strategy label; position sizes and holding periods | P3 (linked from P2) | Mentor | Approved |
| Q3 | Which wallets are consistently early on winning outcomes? | Entry price (implied probability) and entry timestamp per position; price movement after entry toward the winning outcome; time between entry and resolution; resolved outcome per position | P4 | Mentor | Approved |
| Q4 | How consistent is a trader's profitability, or is it driven by a few big wins? | (moved to Q1) | P1 | Proposed | Merged into Q1 as a consistency metric on the leaderboard, not its own view |
| Q5 | How much capital does a trader deploy, and what return do they earn on it? | Position sizes, capital at risk over time, PNL divided by capital deployed | P1, P2 | Proposed | Approved. Return on capital is a toggle on the leaderboard (Section 4, item 1). |
| Q6 | How does a trader's PNL change over time? | Cumulative realized and unrealized PNL time series per wallet | P2 | Proposed | Approved |
| Q7 | What is a trader currently holding, and how much is unrealized? | Open positions, last traded price, unrealized PNL, linked market resolution date | P2 | Proposed | Approved |
| Q8 | Which markets or categories are the most profitable for traders overall? | PNL and volume aggregated across all wallets by market and category | P3 | Proposed | Stretch goal. Build only if time remains at the end. |

**4. Definitions**

Decisions from Erel Saul's message of November 5, 2026.

1. **Profitable (Q1, Q5): settled.** Rank by total PNL (realized + unrealized) by default, with return on capital as a toggle. A wallet needs at least 10 resolved trades to appear on the leaderboard, so one lucky bet cannot top it.
2. **Early (Q3): settled.** "Early" means the price moved in the trader's favor after entry: they bought at a low implied probability before the market repriced toward the winning outcome. Time before resolution is a secondary filter.
3. **Strategy (Q2): open.** The mentor did not answer which labels to derive from on-chain data (for example holding period, market category, position sizing, or favorite vs. underdog).
4. **Time windows: settled.** 7d, 30d, 90d, and all-time. A custom range was not mentioned in the reply, so it is not included.
5. **Unrealized PNL: settled.** Open positions are marked at the last traded price. Unrealized PNL is always labeled as unrealized and shown separately from realized PNL.

Still to settle (not answered on November 5):

- What counts as "low implied probability," how large a price move counts as "repriced," and what threshold counts as "consistently" early (Q3).
- Whether the 10 resolved trades minimum counts trades or positions, and whether it applies inside the selected window or over all time (Q1).
- Whether the consistency metric is win rate, share of PNL from the top few trades, or both, and how many trades is "a few" (Q1).

**5. Non-functional requirement**

The main dashboard views (P1 to P4) must load in under 3 seconds using the demo data, following our mentor's guidance and Objective 3.4 (#37). The data needed for questions involving heavier calculations (Q1 and Q3) is now precomputed, meaning the dashboard does not have to run those calculations every time a client opens a page.

**6. Approval**

The mentor approves this finished list before any interface design is merged.

- [x] Mentor approved
- **Approver:** Erel Saul
- **Date:** November 5, 2026
- **Evidence:** Erel Saul's Slack message of November 5, 2026 ([#124 comment](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/124#issuecomment-6711652246))

**7. Change log**

| Date | Change | Author |
|------|--------|--------|
| October 26, 2026 | Initial draft | Leila De Belen |
| November 5, 2026 | Erel Saul approved questions (#124) | Leila De Belen |
| November 8, 2026 | Applied mentor feedback: merged Q4 into Q1, made Q8 a stretch goal, settled definitions 1, 2, 4 and 5, set the 3 second target, recorded approval | Leila De Belen |

<!-- inline:end docs/specs/dashboard-questions.md -->

The architecture design, [`docs/design/architecture.md`](../docs/design/architecture.md), holds the high level architecture diagram and the system context diagram: SonarX's Snowflake data feeds the analysis, the analysis produces results, and the dashboard shows those results to its user. It serves Objectives 1.1, 2.1 and 3.2. [[task:#56]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/56 "Write docs/design/architecture.md with high level architecture and system context diagrams")

<!-- inline:begin docs/design/architecture.md (copied by scripts/inline_docs.py: edit docs/design/architecture.md, then rerun the script) -->

### Design — Wallet analytics architecture

Epic: #24, #29, #33 · Stories: #25, #26 · Feature: #85
Owner: Kyle Quach · Sprint: 3 · Status: updated for the Final proposal (Dec 2026)
Specifications: [`../specs/pnl-calculation.md`](../docs/specs/pnl-calculation.md), [`../specs/trader-ranking.md`](../docs/specs/trader-ranking.md), [`../specs/dashboard.md`](../docs/specs/dashboard.md)

**1. System context**

What/who is outside of our system and what enters our system. Our system only reads from Snowflake which is owned by SonarX. SonarX clients do not interact with the system or the results file. Instead they will only interact with a dashboard.

![System context: SonarX's Snowflake database, outside our system, sends trades and resolutions to our PNL pipeline. The pipeline writes rankings and wallet summaries to a SQLite results file, the dashboard reads the precomputed results from that file, and SonarX clients view the leaderboard and wallet pages.](../docs/design/diagrams/architecture-context.png)
*Figure 1. System context. The database is external, and clients interact only with the dashboard. Source: [`diagrams/architecture-context.mmd`](../docs/design/diagrams/architecture-context.mmd).*

**2. High level architecture**

Our system currently runs as a batch job at a specific time T. Since each step uses the output from the previous step, each step can be individually tested using fixtures. At the end of a run, one snapshot is published to our results SQLite file. Both the dashboard and the results API use only this file (NFR-2 for the dashboard). While a client is waiting no PNL is recalculated on the pages.

![High level architecture, top to bottom: SonarX Snowflake feeds the extract step, then building positions and FIFO lots, matching resolutions, realized and unrealized PNL, and ranking wallets with their metrics. The run publishes one snapshot to the SQLite results file, which the results API and the dashboard pages read.](../docs/design/diagrams/architecture.png)
*Figure 2. High level architecture. Every arrow is built in the prototype. Source: [`diagrams/architecture.mmd`](../docs/design/diagrams/architecture.mmd).*

**3. Components**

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

**4. Data model and data flow**

The tables read from and written by our system are detailed in our [`data-model.md`](../docs/design/data-model.md). The data stores and processes between SonarX’s data and the dashboard are illustrated in our [`data-flow.md`](../docs/design/data-flow.md). These are not repeated in this document. The components mentioned above correspond to the level 1 data flow as such: 1.0 corresponds to Pull trades, 2.0 corresponds to Build positions, 3.0 corresponds to Match resolutions, 4.0 corresponds to Compute PNL, 5.0 corresponds to Rank wallets and Behavior metrics, and 6.0 corresponds to the dashboard and results API.

**5. Key decisions**

| Decision | Options considered | Chosen | Why |
|---|---|---|---|
| Source of trade data | SonarX Snowflake database | SonarX Snowflake database | it is the sponsor's own data and the single source of truth for Phase 1 |
| Where PNL is computed | SQL inside Snowflake · Python inside Snowflake · Python outside Snowflake | Python 3.12 outside Snowflake (#52, Nov 5, 2026) | FIFO lot matching is easier to write and test in Python, and the tests run without credentials |
| Money arithmetic | binary floating point · `decimal.Decimal` | `decimal.Decimal`, rounded only for display | floating point cannot hold most cent values exactly, so sums drift (pnl-calculation NFR-2) |
| Results storage | tables in Snowflake · a hosted database such as PostgreSQL · SQLite | SQLite through the standard library (#177, Nov 28, 2026) | one file, no server or password, milliseconds per read, and SonarX shares its data read only |
| Dashboard framework | Flask · FastAPI | FastAPI with Jinja templates (Leila De Belen, Nov 29, 2026) | the same framework as the results API (#130), so one server, and `TestClient` tests in pytest |
| Ranking metric | total PNL only · ROI only · both | both: total PNL, and ROI for wallets that pass the minimum activity rules | total PNL alone favors large wallets and ROI alone rewards small lucky wallets (trader-ranking spec) |

**6. What is NOT designed yet**

SonarX’s second component (mapping proxy wallets to their owner wallets and real time data) intentionally does not have any boxes on Figure 2. The source of the latest price for open positions is still unknown (Q3 in #107). For a live system, these prices would be inputted via the command line. Hosting the dashboard for SonarX’s use and periodically updating the results are to be completed by CPSC 491.

<!-- inline:end docs/design/architecture.md -->

The prototype implementation and module diagram, [`docs/design/implementation.md`](../docs/design/implementation.md), displays how our prototype directory is structured, credential configuration, security, proposed structure for setup and testing, and proposed build order. It serves Objective 1.1. [[task:#61]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/61 "Write docs/design/implementation.md (module layout, configuration, build order)")

<!-- inline:begin docs/design/implementation.md (copied by scripts/inline_docs.py: edit docs/design/implementation.md, then rerun the script) -->

Epic: #24, #29, #33 · Stories: #25, #26 · Task: #61

### Prototype Structure, Setup, and Implementation Plan

**1. Purpose**

Our first working PNL system is found in the `prototype/` folder. This allowed us to create a small system that we could test. We were able to confirm our stack, connect to Snowflake, and show the overall process from start to finish prior to the full implementation in CPSC 491.

**Stack (decided).** The selection of our stack was completed November 5, 2026 in [Issue #52](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/52). The pipeline uses Python 3.12 outside of Snowflake using the snowflake-connector-python to read from Snowflake. The storage for the results was selected on November 28, 2026 (SQLite, #177) and the stack for the dashboard on November 29, 2026 (FastAPI and using Jinja templates). This document originally was created while Issue #52 was open. Currently this document details the implementation and order used in our system.

**2. Directory Structure**

```text
prototype/
├── README.md              how to install, run, test and troubleshoot
├── .env.example           the Snowflake variable names, no values
├── requirements.txt       pinned dependencies
├── pytest.ini             puts src/ on the import path for tests
├── src/
│   ├── config/            settings.py: reads and validates the SNOWFLAKE_ variables
│   ├── database/          snowflake_client.py, extract.py, records.py (reading SonarX)
│   │                      sqlite_client.py, rankings_repository.py, summaries_repository.py (results file)
│   ├── services/          positions, resolutions, realized and unrealized PNL,
│   │                      rankings, trading metrics, entry price and categories
│   └── app/               run_pipeline.py, smoke_query.py, leaderboard.py, main.py,
│       ├── routes/        results API endpoints for rankings and wallets
│       └── templates/     leaderboard.html and wallet.html
└── tests/
    ├── unit/              run anywhere, no credentials
    ├── integration/       live Snowflake smoke test, skipped without credentials
    └── fixtures/          the PNL worked example and the synthetic demo dataset
```

***Directory responsibilities***

- **`README.md`**: documents prerequisites, environment setup, running the pipeline and the dashboard, testing and troubleshooting.
- **`.env.example`**: lists the required environment variable names with empty values. It never contains real credentials.
- **`src/config/`**: loads and validates environment variables and stops with exit code 2, naming the missing variables, when one is absent.
- **`src/database/`**: the only code that talks to Snowflake, plus the code that writes and reads the SQLite results file.
- **`src/services/`**: the business rules from our specifications, with no Snowflake imports, so every rule is tested on fixtures.
- **`src/app/`**: command line and web entry points: the pipeline run, the smoke query, the dashboard pages and the results API.
- **`tests/unit/`**: tests individual functions and pages without a live Snowflake connection.
- **`tests/integration/`**: the live smoke query, run only when every `SNOWFLAKE_` variable is set.
- **`tests/fixtures/`**: synthetic data only: the hand computed worked example from the PNL specification and the demo dataset.

We chose to keep a small number of layers because as we implemented new components we only added a layer when necessary. The SQLite storage came with #177 and the use of templates came with the implementation of the dashboard pages.

**3. Configuration and Secret Management**

***Security requirement***

**Snowflake passwords are always supplied through environment variables. They are never hardcoded, committed to the repository, or included in logs, screenshots, error messages or documentation.**

The prototype fails safely when required configuration is missing instead of falling back to credentials in source code, and the unit tests in `tests/unit/test_settings.py` check that the password is never printed.

***Environment variables***

| Variable | Purpose |
|---|---|
| `SNOWFLAKE_ACCOUNT` | Snowflake account identifier |
| `SNOWFLAKE_USER` | Snowflake username |
| `SNOWFLAKE_PASSWORD` | Snowflake password |
| `SNOWFLAKE_WAREHOUSE` | Warehouse used for queries |
| `SNOWFLAKE_DATABASE` | Database that holds SonarX's Polymarket tables |
| `SNOWFLAKE_SCHEMA` | Schema that holds those tables |
| `SNOWFLAKE_ROLE` | Role used by the connection, if required |

***Local setup***

1. Install Python 3.12.
2. From `prototype/`, create a virtual environment and run `pip install -r requirements.txt`.
3. Copy `.env.example` to `.env` and fill in the values SonarX shares through the Slack channel.
4. Confirm that `git status` does not list `.env` before going further.
5. Run `python -m pytest -q`, then `python src/app/smoke_query.py` to check the live connection.

`.env.example` contains only names:

```dotenv
SNOWFLAKE_ACCOUNT=
SNOWFLAKE_USER=
SNOWFLAKE_PASSWORD=
SNOWFLAKE_WAREHOUSE=
SNOWFLAKE_DATABASE=
SNOWFLAKE_SCHEMA=
SNOWFLAKE_ROLE=
```

The real `.env` file stays local and untracked. If the dashboard is hosted in CPSC 491, the host's secret manager will inject the same variables instead.

***Git protections***

The repository's `.gitignore` covers at least:

```gitignore
# Secrets and local configuration
.env
.env.*
!.env.example

# Runtime artifacts
__pycache__/
*.py[cod]
.venv/
venv/
.pytest_cache/
results.db
```

The repository harness also scans every pull request for committed secrets.

**4. How to Run the Prototype**

The verified commands live in `prototype/README.md`. In short, from `prototype/`:

| Step | Command | What it shows |
|---|---|---|
| Install | `pip install -r requirements.txt` | pinned dependencies |
| Test | `python -m pytest -q` | every specification rule checked on fixtures |
| Worked example | `python src/app/run_pipeline.py` | the PNL specification's hand computed example, end to end |
| Demo dataset | `python src/app/run_pipeline.py --demo --store` | the pipeline on 151 synthetic wallets, stored in `results.db` |
| Dashboard | `python src/app/leaderboard.py` | leaderboard and wallet pages at http://127.0.0.1:8000/leaderboard |
| Results API | `python -m uvicorn main:app --app-dir src` | JSON endpoints, documented at `/docs` |
| Live check | `python src/app/smoke_query.py` | one read only query against Snowflake, with credentials |

The first run needs no Snowflake credentials. Database tests mock the connection and never run destructive operations against shared data.

**5. Implementation Order**

We built the prototype incrementally and validated each stage before moving on.

***Phase 1: Resolve the stack decision (done Nov 5, 2026)***

- Resolved [Issue #52](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/52) and recorded the stack in `CLAUDE.md` and proposal §4.

**Exit criterion met:** the team agreed on the stack and documented a reproducible environment.

***Phase 2: Establish the project foundation (done, #62)***

- Created the prototype directory, `requirements.txt`, `.env.example` and the settings loader.
- Added a minimal entry point and the pytest setup.

**Exit criterion met:** a member can install dependencies, validate configuration and run the tests without exposing secrets.

***Phase 3: Implement Snowflake connectivity (done, #62)***

- Wrote one reusable connection module that reads its settings from environment variables.
- Added safe error handling for missing settings and tests with mocked connections.
- Added the optional live smoke test.

**Exit criterion met:** the connection is tested on its own, and no credentials appear in code or logs.

***Phase 4: Build the core data workflow (done, #108 to #111, #116 to #119, #179, #181)***

- Wrote the extract queries and the conversion from rows to records.
- Built positions and FIFO lots, resolution matching, realized and unrealized PNL, both rankings and the behavior metrics, each tested on the worked example.
- Added the synthetic demo dataset (#196) and stored each run in SQLite (#177).

**Exit criterion met:** the workflow returns the hand computed results and has repeatable tests.

***Phase 5: Build the application interface (done, #126, #128, #129, #130)***

- Built the leaderboard and wallet lookup pages and the results API on the stored results.
- Added address validation and messages for empty windows and unknown wallets.

**Exit criterion met:** a member can demonstrate the workflow from trades to the leaderboard.

***Phase 6: Validate and document (CPSC 491)***

- Run the extract on SonarX's real tables once the columns are mapped (Objective 1.1).
- Compare our PNL for at least 25 wallets with Predicts.guru and Polymarket Analytics (Objective 1.4).
- Measure page load times on the full data (Objective 3.4) and record the limitations that remain.

**Exit criterion:** another member can configure, run, test and demonstrate the prototype from the README alone, on SonarX data.

**6. Development Principles**

- **Security first:** credentials come only from environment variables or a secret manager.
- **Incremental delivery:** one layer at a time, each with its tests, rather than the whole application at once.
- **Separation of concerns:** configuration, data access, business rules and presentation are tested independently.
- **Reproducibility:** exact, pinned versions and verified commands.
- **Minimal scope:** only what the specifications require.
- **Safe database access:** read only queries against SonarX's data.
- **Document decisions:** every stack decision is recorded in `CLAUDE.md`, proposal §4 and the architecture design.

**7. Open Dependencies and Completion Criteria**

Our stack is no longer a limiting factor. What is still open relates to SonarX’s data and not our implementations:

- Which SonarX tables and columns hold each field our specifications need (`docs/specs/data-sources.md`, #25).
- Where the latest price of an open position comes from (Q3 in #107).
- Hosting and a refresh schedule for the dashboard, if SonarX wants it deployed.

Our prototype could be presented when the overall process was completed from start to finish, the tests were complete and a teammate could replicate the setup without any steps lacking documentation. By November 29, 2026 these were all true using the demo data.

**8. Implementation Diagram**

![Prototype modules: the user reaches the application interface, which calls services, which call database access, which reads the Snowflake database. Configuration supplies environment variables and connection settings. Unit tests and integration tests, fed by test fixtures, check the modules.](../docs/design/diagrams/implementation.png)\
*Figure 3 — Prototype module diagram. Editable source: [`implementation.mmd`](../docs/design/diagrams/implementation.mmd).*

<!-- inline:end docs/design/implementation.md -->

The data model, [`docs/design/data-model.md`](../docs/design/data-model.md), shows what data our PNL pipeline reads from SonarX and the tables we build from it. [[task:#57]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/57 "Write docs/design/data-model.md with the ER diagram")

<!-- inline:begin docs/design/data-model.md (copied by scripts/inline_docs.py: edit docs/design/data-model.md, then rerun the script) -->

Epic: #24, #29 · Stories: #26, #27, #30, #31 · Task: #57
Owner: Justin Cox · Sprint: 2 · Status: draft
Specifications: [`../specs/pnl-calculation.md`](../docs/specs/pnl-calculation.md), [`../specs/trader-ranking.md`](../docs/specs/trader-ranking.md)

### Design — Data model for the SonarX tables we read and the tables we create

*This section covers what the PNL pipeline gets from SonarX and how we use that data to build our own tables. It focuses on the four main tables: positions, lots, wallet PNL and wallet metrics.*

**Heads up: we don't have the SonarX tables yet.** We have had access to SonarX’s Console since November 19, 2026. However, we have not compared the SonarX tables to our requirements. For this reason, the two SonarX tables in Figure 4 are based on our interpretation of what we need from the tables. Their names, columns and keys are still guesses for now which is why they're marked inferred. The four tables on our side come straight from the two specifications and don't depend on how SonarX names or structures its data.

**1. The picture**

Figure 4 shows how all the tables fit together. The pipeline pulls trades and market resolutions from SonarX then groups the trades into positions and lots which are used to calculate the wallet totals and trading metrics.

![The ER diagram shows the two inferred SonarX tables (trades and resolutions) feeding into our own tables. Multiple trades can belong to one position and each buy trade can create at most one lot. A position can have zero or more lots and link to at most one resolution. Each wallet PNL row combines the results from one or more positions and can have at most one wallet metrics row.](../docs/design/diagrams/data-model.png)\
*Figure 4 — ER diagram showing the SonarX source tables (still inferred and based on our assumptions) alongside the tables we create. It shows what data we read and store and how the tables relate to each other. Editable source: `diagrams/data-model.mmd`.*

Comments on our columns point to the requirements that need them. FR numbers refer to the position spec unless marked "ranking".

Figure 4 starts with the two types of data we get from SonarX: the trades each wallet makes and the results of the markets those trades belong to. These two boxes have also not been compared to the tables in SonarX’s Console. Therefore, they represent what the pipeline needs based on what we think is needed and are inferred. We use the trades to build a position for each wallet, market and outcome (YES or NO) then create a lot for each buy so sales can be matched against the oldest purchase first. A position closes when the market resolves or when the wallet runs out of shares and each position keeps track of its own PNL.

The wallet PNL table adds up all of a wallet's positions into one total. The wallet metrics table stores the numbers we use to rank and describe traders like ROI, win rate and average entry price. The tables we create come directly from requirements in the PNL and ranking specs. We left out anything that hasn't been decided yet such as tracking exactly which lots each sale uses up. Those details are covered in the design document. Once we receive SonarX's schema documents we'll check the two source tables against them and record which document and date we used.

**2. The tables we create**

| Table | One row for each | Key | Why it exists |
|---|---|---|---|
| `POSITION` | proxy wallet, market, outcome token and as of time | `position_id` | FR-1 groups trades into one position per wallet, market and outcome token. It holds open or closed status, the incomplete flag, and realized and unrealized PNL. |
| `LOT` | buy added to a position | `lot_id` | FR-3 adds a lot for every buy. FIFO (FR-6) shrinks `shares_remaining` as sales come in. |
| `WALLET_PNL` | wallet and as of time | `wallet_address` + `as_of_time` | FR-14 sums a wallet's positions into realized, unrealized and total PNL. |
| `WALLET_METRICS` | ranked wallet and as of time | `wallet_address` + `as_of_time` | The ranking spec's amount spent, ROI, ranks, win rate, average entry price, holding period, open and incomplete counts and primary category. |

**3. How the tables connect**

| Link | Cardinality | In plain words |
|---|---|---|
| Trade → position | many trades to exactly one position | every trade lands in one wallet, market and outcome token position (FR-1) |
| Buy trade → lot | one buy to at most one lot | a buy makes a lot; a sell makes none (FR-3, FR-4) |
| Position → lot | one position to zero or more lots | zero when the first trade is a sell we cannot match (FR-5) |
| Resolution → position | one resolution to zero or more positions | a position has at most one resolution at or before T (FR-8 to FR-10); a market with no resolution yet has none |
| Wallet PNL → position | one wallet row to one or more positions | the totals add up the wallet's positions (FR-14) |
| Wallet PNL → wallet metrics | one to zero or one | metrics are built for ranked wallets (ranking FR-11) |

**4. SonarX source tables: inferred until checked**

| Drawn as | What our specs need from it | Status |
|---|---|---|
| SonarX trades (inferred) | wallet, market, outcome token, buy or sell, price per share, shares, chain order (block, then position in block) and time | inferred: Console access received Nov 19, 2026; columns to be checked in spring Objective 1.1 |
| SonarX resolutions (inferred) | resolved outcome, payout per share, resolution time | inferred: same as trades |

The column names in these two boxes are just based on what the specs need and are not actual SonarX column names. Figuring out which SonarX tables and columns contain each field is part of `docs/specs/data-sources.md` (#25). Task #57 also asks us to compare these fields against the SonarX schema documents. We haven't done that check yet:

| SonarX schema source | Access received on | Checked against Figure 4 on |
|---|---|---|
| SonarX Console: Data Catalog and Data Dictionary | 2026-11-19 | scheduled for spring week 1 (Objective 1.1) |


**5. Choices to confirm and things left out**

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

**6. What was checked and what was not**

We checked the two specs against the diagram and every column in our four tables points to a requirement. The same goes for the relationships listed in §3. What we haven't checked yet is whether the SonarX columns in §4 are correct, whether each SonarX trade has a single column key and whether the exported image still matches the Mermaid source after future edits. Both should be re-exported together whenever the diagram changes.

<!-- inline:end docs/design/data-model.md -->

The data flow design, [`docs/design/data-flow.md`](../docs/design/data-flow.md), shows how data moves from SonarX's Snowflake tables through position matching, PNL, ranking and metrics to the dashboard, as a Level 0 context diagram and a Level 1 diagram whose processes are numbered to match the specification. It serves Objectives 1.1 to 1.3, 2.1, 2.2, 3.2 and 3.3. [[task:#58]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/58 "Write docs/design/data-flow.md with Level 0 and Level 1 data flow diagrams")

<!-- inline:begin docs/design/data-flow.md (copied by scripts/inline_docs.py: edit docs/design/data-flow.md, then rerun the script) -->

### Design — Data flow from SonarX's Polygon data to the dashboard

Epic: #24, #29, #33 · Stories: #25, #26, #27, #30, #31, #35, #36 · Task: #58
Owner: Bryan Orozco · Sprint: 2 · Status: draft
Specification: [`../specs/pnl-calculation.md`](../docs/specs/pnl-calculation.md)

*How data moves from SonarX's Snowflake tables through position matching,
PNL, ranking and metrics to the dashboard. Process numbers match the pipeline
steps in the specification: process 1.0 is step 1, and so on. Every box is
something the team has decided to build; storage technology is not drawn,
because the stack is still being chosen in #52.*

**1. Level 0 (context)**

Where our system stops. SonarX's Snowflake warehouse is the only data source
we have agreed on with SonarX ([#20](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/20)),
and SonarX's clients are the only users of the dashboard. Figure 5 shows
the system as one process with those two external entities.

![Level 0 data flow: SonarX Snowflake sends Polymarket trades and market resolutions into the PNL analytics system; a SonarX client sends a time window, wallet and filter choices, and gets back the leaderboard, wallet PNL, positions and trading metrics](../docs/design/diagrams/dfd-level0.png)\
*Figure 5 — Level 0 DFD. Source: [`diagrams/dfd-level0.mmd`](../docs/design/diagrams/dfd-level0.mmd).
Rounded boxes are external entities; process 0.0 is the whole system.*

**2. Level 1 (major processes)**

Figure 6 breaks process 0.0 into the six pipeline steps and the four data
stores between them; §3 and §4 describe each one.

![Level 1 data flow: process 1.0 extracts trades and resolutions from SonarX Snowflake into store D1; 2.0 builds positions and FIFO lots into D2; 3.0 reads resolutions from D1 and positions from D2 and writes open or closed status back to D2; 4.0 reads lots and status from D2 and prices and payouts from D1 and writes PNL to D3; 5.0 reads D3 and closed positions from D2 and writes rankings and metrics to D4; 6.0 reads D2, D3 and D4 and serves the leaderboard and wallet lookup pages to the SonarX client](../docs/design/diagrams/dfd-level1.png)\
*Figure 6 — Level 1 DFD. Source: [`diagrams/dfd-level1.mmd`](../docs/design/diagrams/dfd-level1.mmd).
Rectangles are processes, numbered as in the specification; cylinders are data
stores; rounded boxes are external entities.*

**3. Processes**

| Process | What it does | Reads | Writes | Specified in |
|---|---|---|---|---|
| 1.0 Extract trades and resolutions | Queries the last 12 months of Polymarket trades and the resolution of every market in them | SonarX Snowflake | D1 | `docs/specs/data-sources.md` (#25) |
| 2.0 Build positions and lots | Groups trades into positions and applies them in chain order, adding a lot per buy and consuming lots FIFO per sell | D1 | D2 | `pnl-calculation.md` FR-1 to FR-7 (#26, #27) |
| 3.0 Match resolutions, set status | Marks each position open or closed against its market's resolution | D1, D2 | D2 | `pnl-calculation.md` FR-8 to FR-10 (#26) |
| 4.0 Compute PNL | Realizes resolved lots at the payout per share, marks open lots at the latest price, and totals per wallet | D1, D2 | D3 | `pnl-calculation.md` FR-11 to FR-15 (#27) |
| 5.0 Rank wallets, compute metrics | Orders wallets and computes the trading behavior metrics | D2, D3 | D4 | `docs/specs/trader-ranking.md` (#30, #31) |
| 6.0 Serve dashboard | Answers the leaderboard and wallet lookup pages from the stores | D2, D3, D4 | client | dashboard pages (#35, #36) |

**4. Data stores**

| Store | Holds | Written by | Read by |
|---|---|---|---|
| D1 Trades and resolutions | Normalized trades (wallet, market, outcome token, side, price, shares, time, chain order) and market resolutions (resolved outcome, payout per share, resolution time) | 1.0 | 2.0, 3.0, 4.0 |
| D2 Positions and lots | One position per wallet, market and outcome token, with its remaining FIFO lots, realized PNL from sales, status, and incomplete flag | 2.0, 3.0 | 3.0, 4.0, 5.0, 6.0 |
| D3 Wallet PNL | Realized, unrealized and total PNL per position and per wallet | 4.0 | 5.0, 6.0 |
| D4 Rankings and metrics | Leaderboard order and trading behavior metrics per wallet | 5.0 | 6.0 |

The fields listed for D1 are the ones the specification needs; the exact
columns are checked against SonarX's schema documents in the ER diagram
(#57).

**5. Key decisions**

These are proposals for the team to confirm in review of this document.
The data stores in §4 follow from them, so they are proposals too until the
team approves this pull request.

| Decision | Options considered | Chosen | Why |
|---|---|---|---|
| Where the latest price comes from | the most recent trade in D1 · a separate price feed | the most recent trade in D1 | the specification defines latest price this way, and it needs no source beyond Snowflake; open question Q3 in the specification may change it once Sergio says which table to use |
| When PNL is computed | when a page is requested · ahead of time into D3 and D4 | ahead of time | Objective 3.4 (#37) needs pages under 3 seconds, which a full FIFO pass over 12 months per request would not meet |
| Separate stores per step | one wide table · a store per step | a store per step | a reviewer checking a discrepancy in #28 can see the positions and lots behind a wallet total (NFR-3 in the specification) |

**6. What is NOT designed yet**

- **Storage technology** for D1 to D4, and whether they live in Snowflake or
  elsewhere: decided with the stack in #52, then drawn in
  `docs/design/architecture.md` (#56).
- **Market categories** for the trading metrics: their source is defined with
  the ranking rules in #54 and the data sources in #25.
- **Events other than buys and sells** (splits, merges, redemptions,
  transfers): open question Q4 in the specification.
- **Refresh schedule** for recomputing D2 to D4.
- **Phase 2**: linking proxy wallets to EOA wallets and real time data are
  future work, so they have no boxes in Figure 5 or Figure 6 on purpose.

<!-- inline:end docs/design/data-flow.md -->

The PNL run sequence design, [`docs/design/pnl-pipeline.md`](../docs/design/pnl-pipeline.md), shows the order in which the pipeline's components talk to each other during one PNL run, from pulling trades and market results out of SonarX's Snowflake database to saving each wallet's results. It serves Objectives 1.1, 1.2 and 1.3. [[task:#59]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/59 "Write docs/design/pnl-pipeline.md with a UML sequence diagram of a PNL run")

<!-- inline:begin docs/design/pnl-pipeline.md (copied by scripts/inline_docs.py: edit docs/design/pnl-pipeline.md, then rerun the script) -->

Epic: #24 · Stories: #25, #26, #27 · Task: #59
Owner: Justin Cox · Sprint: 2 · Status: draft
Specification: [`../specs/pnl-calculation.md`](../docs/specs/pnl-calculation.md)

### Design — Sequence of one PNL run

*This diagram shows how the different parts of the PNL pipeline work together during a single run. It follows the process from pulling trades and market resolutions from SonarX's Snowflake database to building positions, calculating realized and unrealized PNL, and saving the results.*

*The lifelines represent the components listed in architecture.md, while the step numbers match the pipeline steps in the specification. Every component and connection shown here reflects a decision the team has already made. Anything that hasn't been decided yet is covered in §4 and §5 rather than included in the diagram.*

**1. The picture**

Figure 7 follows a single pipeline run for a given as-of time T, starting with the first query and ending when the results are saved. The process moves from top to bottom. Solid arrows represent calls between components, dashed arrows show the responses, and arrows looping back to the same lifeline represent work handled internally by that component.

![The sequence diagram shows the flow of a single PNL run across five components. Pull trades first queries SonarX's Snowflake database for trades and market resolutions, then passes both sets of data to Build positions. That component creates the positions and FIFO lots, matches them against the market resolutions, and marks each position as open or closed before sending them to Compute PNL. Compute PNL then calculates realized and unrealized PNL, totals the results for each wallet, and saves everything to Results storage.](../docs/design/diagrams/pnl-run-sequence.png)\
*Figure 7 — UML sequence diagram of one PNL run. It answers one question: in
what order do the components talk to each other, and what do they pass, when
the pipeline runs once? Source:
[`diagrams/pnl-run-sequence.mmd`](../docs/design/diagrams/pnl-run-sequence.mmd). Step numbers
and FR numbers are from [`pnl-calculation.md`](../docs/specs/pnl-calculation.md).*

The diagram follows a single PNL run across five components. Pull trades starts by querying SonarX's Snowflake database for trades and market resolutions, then sends both to Build positions. Build positions creates the positions and FIFO lots, matches them against the market resolutions, and marks each position as open or closed before passing them to Compute PNL. From there, Compute PNL calculates realized and unrealized PNL, totals everything per wallet, and saves the results to Results storage.

**2. Lifelines**

One lifeline for each component in the high level architecture in
[`architecture.md`](../docs/design/architecture.md) that takes part in a run.

| Lifeline | Box in `architecture.md` | What it does in a run | Pipeline step |
|---|---|---|---|
| SonarX-owned Snowflake database | SonarX-owned Snowflake database | Answers the two queries; it is outside our system | none (data source) |
| Pull trades | Pull trades | Queries trades and market resolutions, and hands both on | 1 |
| Build positions | Build positions | Groups trades into positions and FIFO lots, then sets each position open or closed | 2 and 3 |
| Compute PnL | Compute PnL | Computes realized and unrealized PNL per position and per wallet | 4 |
| SQLite results file | Results storage (SQLite, #177) | Receives the saved results as one snapshot | none (storage) |

**3. Messages, in order**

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

**4. Choices to confirm in review**

DIAGRAMS.md §5 explains that every arrow in a diagram represents a claim about how two components depend on each other. Figure 7 makes four claims that haven't been explicitly confirmed in any existing document. These are proposals for the first draft, so the team should review each one and decide whether to keep it or make changes when reviewing this pull request.

| Proposal | Why it is not already settled | Where it shows in Figure 7 |
|---|---|---|
| **Build positions handles steps 2 and 3.** There is no separate component for matching positions to market resolutions. | `architecture.md` shows a single component between Pull trades and Compute PnL, but the specification splits this work into steps 2 and 3. The data flow design (#58) also shows them as two separate processes (2.0 and 3.0). | Messages 6 and 7 both appear on the Build positions lifeline. |
| **Compute PnL writes directly to Results storage.** | `architecture.md` shows the flow as Compute PnL → Rank wallets → Data results → Results storage. However, this issue focuses on a run that ends with writing the PNL results. Ranking (step 5, specified in #54) is outside the scope of this run. | Message 10 goes directly from Compute PnL to Results storage. |
| **Positions and lots are passed between components but are not saved.** Only the PNL results are saved. | The data flow design (#58) shows stores between the pipeline steps (D1 trades and resolutions, D2 positions and lots, D3 wallet PNL). Which of these are actually saved is a storage decision that depends on #52. NFR-3 in the specification also requires results to be traceable back to their lots, which may mean positions and lots need to be saved as well. | Message 8 passes the positions between components. No message sends anything to Results storage until message 10. |
| **Pull trades retrieves market resolutions as well as trades.** | The component is named "Pull trades", even though step 1 includes both trades and market resolutions. | Messages 1 to 4. |

**5. Left out on purpose**

A box or arrow nobody has chosen would break `DIAGRAMS.md` §5, so these are
named here and not drawn.

- **What starts a run.** The team hasn't decided whether a run will be started by a scheduler, command, or button. The note at the top of Figure 7 says so. The data flow design (#58) also lists the refresh schedule as not yet designed.
- **Where the latest price comes from.** This is still an open question in Q3 of the specification. The data flow design (#58) suggests using the most recent trade, which would require Compute PnL to have access to the trades. Figure 7 leaves this out until Q3 is answered.
- **Failures and retries**, such as a query that fails or a write that does not go through. No behavior has been decided.
- **What happens when the same T is run again.** A second run publishes a new snapshot, and the dashboard reads the newest one, so it adds rather than overwrites (#177).
- **Ranking and trading metrics (step 5, #54), and serving the dashboard (step 6, #33).** Both happen after the pipeline run covered in this document.
- **Storage technology and the stack.** Python outside of Snowflake.
- **Events other than buys and sells** (splits, merges, redemptions, transfers). This is still an open question under Q4 of the specification.
- **Phase 2:** linking proxy wallets to their owner wallets and supporting real-time data.

**6. What was checked and what was not**

Checked by comparing Figure 7 against the documents it references. Every lifeline matches a component in `architecture.md`, and messages 5 and 8 follow the existing arrows from Pull trades → Build positions and Build positions → Compute PnL. Messages 1–4 represent the requests and responses shown by the "Source data" arrow between the database and Pull trades. Message 10 does not match an existing arrow in `architecture.md`; it is the second proposal listed in §4. The step numbers and FR ranges also match the pipeline steps and functional requirements tables in [`pnl-calculation.md`](../docs/specs/pnl-calculation.md).

Not checked: whether SonarX's data can actually be queried using two separate queries (the SonarX schema document has not been received yet; see #57 and #25); whether the team agrees with the proposals in §4; and whether the exported image still matches the Mermaid source after any later edits. Both should be re-exported together to make sure they stay in sync.

<!-- inline:end docs/design/pnl-pipeline.md -->

The dashboard page flow design, [`docs/design/dashboard-flow.md`](../docs/design/dashboard-flow.md), shows how a SonarX client moves between the two dashboard pages: from the leaderboard to one wallet's lookup page by clicking a trader or entering a wallet address, and back. It serves Objectives 3.2 and 3.3. [[task:#60]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/60 "Write docs/design/dashboard-flow.md with the page flow diagram")

<!-- inline:begin docs/design/dashboard-flow.md (copied by scripts/inline_docs.py: edit docs/design/dashboard-flow.md, then rerun the script) -->

Epic: #33 · Stories: #34, #35, #36

### Dashboard page flow

The figure below shows how a SonarX client moves between the dashboard pages. Each page is designed to answer the questions listed in docs/specs/dashboard-questions.md.

![Page flow diagram with two pages. A client opens the leaderboard, clicks a trader to reach the wallet lookup page, or enters a wallet address to reach it directly, and can return to the leaderboard.](../docs/design/dashboard-flow.png)\
*Figure 8 — Page flow. How does a client get from the top traders to the details of one wallet? Source: `dashboard-flow.mmd`.*

The dashboard gives clients two ways to get started, and both lead to the wallet lookup page. When opening the dashboard, clients can either start on the leaderboard or enter a wallet address directly. On the leaderboard, they can browse the top traders, switch between time windows, apply filters and sort the results without leaving the page. Clicking on a trader takes them to that wallet's lookup page, while entering an address takes them to the same place. The wallet lookup page gives clients more information about a wallet, including its open and closed positions, realized and unrealized PNL, and trading behavior. From there, they can return to the leaderboard and continue looking at other traders. This keeps the dashboard easy to navigate while allowing clients to either discover top traders or look up a specific wallet. (#97)

**Pages and the questions they answer**

| Page | Story | Questions answered |
|------|-------|--------------------|
| Leaderboard | #35 | Q1, Q5 |
| Wallet lookup | #36 | Q4, Q6, Q7 |

<!-- inline:end docs/design/dashboard-flow.md -->

The dashboard specification, [`docs/specs/dashboard.md`](../docs/specs/dashboard.md), defines the two pages of the client facing dashboard, the leaderboard and the wallet lookup page, and what each one shows. It covers how the leaderboard sorts by total PNL and by return on investment, how the time window and filters change it, how a client reaches a wallet by clicking a trader or entering an address, and the 3 second load target on our demo data. It also lists the questions still open for our mentor, including whether the markets and strategies and early movers pages from the question list are deferred. It serves Objective 3.2, Objective 3.3 and Objective 3.4. [[task:#125]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/125 "Write docs/specs/dashboard.md (scope, requirements, acceptance criteria, open questions)") [[feature:#96]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/96 "Dashboard specification (Goal 3)")

<!-- inline:begin docs/specs/dashboard.md (copied by scripts/inline_docs.py: edit docs/specs/dashboard.md, then rerun the script) -->

Epic: #33 · Stories: #35, #36, #37 · Feature: #96

### Specification — Client-facing dashboard (Goal 3)

Owner: Leila De Belen · Sprint: 3 · Status: draft

This document explains what SonarX clients can see and do in the dashboard. It covers the available pages, the information they display, how clients can sort and filter the leaderboard, and how quickly each page needs to load. Both the leaderboard and wallet lookup pages have been built and tested using these requirements. The dashboard also follows the questions approved by our SonarX mentor in docs/specs/dashboard-questions.md (#95). We refer to these questions as DQ1 to DQ8 below to keep them separate from the open questions (OQ) in this document.

**Scope**

**In scope.** The two pages in Goal 3 and the flow between them, as drawn in
`docs/design/dashboard-flow.md` (#97):

- **P1 Trader Leaderboard**: the PNL ranking and the ROI ranking, with a
  change of time window and filtering (Objective 3.2, DQ1, DQ5).
- **P2 Trader Profile**, the wallet lookup page: one wallet's open and closed
  positions, realized and unrealized PNL, and trading behaviors (Objective 3.3,
  DQ4 to DQ7).
- Two ways into P2: clicking a trader on P1, or entering a wallet address.
- A load time under 3 seconds for every page on our demo data (Objective 3.4,
  #37).

**Out of scope.** The dashboard does not currently include P3 Markets and Strategies or P4 Early Movers from the question list (DQ2, DQ3 and DQ8). These features are not covered by any Goal 3 objective, page flow or data flow. OQ-1 asks our mentor whether they should be included in a later phase. The following topics are also outside the scope of this document:

* How PNL is calculated (docs/specs/pnl-calculation.md, #55).
* How traders are ranked and how ROI, win rate and other metrics are calculated (docs/specs/trader-ranking.md, #54).
* Which tables and columns store the data (docs/specs/data-sources.md, #25).
* Connecting proxy wallets to their owner (EOA) wallets, which is planned for Phase 2.
* Real-time data.

**Pages**

| Page | What it shows | Ways to reach it | Answers |
|---|---|---|---|
| P1 Trader Leaderboard | Top wallets in the PNL ranking or the ROI ranking, with controls for time window and filter | Opening the dashboard; back from P2 | DQ1, DQ5 |
| P2 Trader Profile (wallet lookup) | One wallet's open and closed positions, realized and unrealized PNL, and trading behaviors | Clicking a trader on P1; entering a wallet address | DQ4 to DQ7 |

**Functional requirements**

The requirements are written in EARS format, which describes how the system should respond when something happens or a certain condition is met. This makes it easier to turn each requirement into a test. Terms such as position, realized PNL and unrealized PNL follow the definitions in docs/specs/pnl-calculation.md, while ROI, win rate, rankings and the other trading metrics follow the definitions in docs/specs/trader-ranking.md.

| ID | Requirement | Story |
|---|---|---|
| FR-1 | When a client opens the dashboard, the system shall show P1 and a way to enter a wallet address. | #35 |
| FR-2 | When P1 is shown, the system shall list the wallets of the selected ranking, up to the ranking size N, with each wallet's rank, address, realized PNL, unrealized PNL, total PNL, ROI and win rate. | #35 |
| FR-3 | When P1 is shown, the system shall show the as of time and the window the ranking was run with, and for the ROI ranking the minimum activity thresholds and N it used. | #35 |
| FR-4 | When a client sorts by total PNL, the system shall show the PNL ranking: all wallets ordered by total PNL, highest first, with the tie breaks in `trader-ranking.md` (FR-4, FR-5). | #35 |
| FR-5 | When a client sorts by ROI, the system shall show the ROI ranking: only eligible wallets ordered by ROI, highest first, with the tie breaks in `trader-ranking.md` (FR-6 to FR-8). | #35 |
| FR-6 | When a client changes the time window, the system shall update P1 for that window without leaving the page. | #35 |
| FR-7 | When a client applies a filter, the system shall show only the wallets that match it, without leaving the page. | #35 |
| FR-8 | When a client clicks a trader on P1, the system shall open P2 for that trader's wallet. | #35 |
| FR-9 | When a client enters a wallet address, the system shall open P2 for that address. | #36 |
| FR-10 | If the entered address is not a valid wallet address, then the system shall show an error message and stay on the current page. | #36 |
| FR-11 | When a client goes back from P2, the system shall return to P1. | #36 |
| FR-12 | When P2 is shown, the system shall list the wallet's open positions and closed positions separately. | #36 |
| FR-13 | When P2 shows an open position, the system shall show its mark price and its unrealized PNL; when it shows a closed position, the system shall show its realized PNL. The mark price is the latest price, as `pnl-calculation.md` defines. | #36 |
| FR-14 | When P2 is shown, the system shall show the wallet's realized PNL, unrealized PNL and their total, as computed under `pnl-calculation.md` (FR-14 there). | #36 |
| FR-15 | When P2 is shown, the system shall show the wallet's win rate, average entry price, market categories traded and holding period, as `trader-ranking.md` defines them (FR-11 to FR-18 there), including the counts of open and incomplete positions. | #36 |
| FR-16 | When a wallet is flagged incomplete, the system shall show the flag on the wallet's row on P1 and on its P2 page. | #35, #36 |

**Non-functional requirements**

| ID | Requirement | Why it matters here |
|---|---|---|
| NFR-1 | Every dashboard page shall load in under 3 seconds on our demo data. | Objective 3.4 (#37) sets this target. |
| NFR-2 | The pages shall read rankings and wallet results that were computed ahead of time, and shall not recompute PNL or rankings when a page is requested. | A full FIFO pass over 12 months per request would not meet NFR-1; the data flow design (#58) and the plan in proposal §4 (#131) both compute ahead of time. |
| NFR-3 | A PNL, ROI or metric figure shown on the dashboard shall equal the figure the calculation produced for the same wallet and as of time. | The dashboard must not drift from the numbers #28 validates. |
| NFR-4 | Prices, shares and PNL are rounded only when displayed. | Matches NFR-2 of `pnl-calculation.md` and `trader-ranking.md`. |

**Acceptance criteria (epic level)**

- [ ] A client can open the dashboard, sort by total PNL and by ROI, change the
      window and apply a filter, click a trader, and return to P1, all through
      the served interface and not by calling functions in a console.
- [ ] A client can enter a valid wallet address and reach P2, and an invalid
      address shows an error and does not change the page.
- [ ] P2 shows open positions, closed positions, realized PNL, unrealized PNL
      and trading behaviors for the chosen wallet.
- [ ] A wallet below the minimum activity thresholds is missing from the ROI
      sort but present in the PNL sort, with a test (wallet Z in the ranking
      spec's worked example).
- [ ] For a sample wallet, the PNL on the page matches the calculation output
      for that wallet.
- [ ] Every page loads in under 3 seconds on the demo data, measured the way
      OQ-6 settles.
- [ ] FR-1 to FR-16 each have a test that fails if the behavior is removed.
- [ ] Every functional requirement cites a story, and every open question
      below has an owner.
- [ ] This document is listed in proposal §4 under Specification and design
      documents.

**Open questions**

| Question | Owner | Needed by |
|---|---|---|
| OQ-1. Are P3 Markets and Strategies and P4 Early Movers (DQ2, DQ3, DQ8) deferred? No Goal 3 objective, the page flow (#97) or the data flow (#58) covers them. If they are in, each needs an objective, a page in the flow diagram, and the open definitions of "early" and strategy labels from `dashboard-questions.md` §4. (ask Erel) | TBD | before this PR is merged |
| OQ-2. Which time windows does a client choose from? The question list proposes 7d, 30d, 90d and all-time plus a custom range, but both specs use one fixed 12 month window ending at T. Does the pipeline precompute each window, or is the selector limited to what is precomputed? What are the default window, the default sort, and the ranking size N (starting value 100, `trader-ranking.md` Q2)? (ask Erel) | TBD | before FR-2 and FR-6 are implemented |
| OQ-3. Which filters does the leaderboard offer? Task #127 says the approved question list calls for filters, but the list names none. (ask Erel) | TBD | before FR-7 is implemented |
| OQ-4. Several things in the question list are not defined in either spec: cumulative realized and unrealized PNL over time (DQ6), PNL by period, per-position PNL distribution and largest-win share (DQ4), capital at risk over time (DQ5), a list of the wallet's trades, and the resolution date of an open position (DQ7). Which are in this phase, and which spec defines each? ROI (total PNL ÷ total amount spent) already covers PNL divided by capital deployed. | TBD | before FR-13 to FR-15 are implemented |
| OQ-5. Trading metrics are computed only for ranked wallets (`trader-ranking.md` FR-11, Q5), but FR-9 lets a client look up any address. What does P2 show for a valid address that is not ranked, and for one with no trades in the data? | TBD | before FR-9 and FR-15 are implemented |
| OQ-6. What counts as "loaded" for the 3 second target (first content, full table, or everything), and on what size of demo data is it measured? | TBD | before NFR-1 is tested |
| OQ-7. When a client goes back to P1, are the window, filter and sort they chose kept? And once `pnl-calculation.md` Q1 and `trader-ranking.md` Q1 are answered, are incomplete wallets left out, ranked with a warning, or ranked as is? FR-16 only shows the flag. | TBD | before FR-11 and FR-16 are implemented |

<!-- inline:end docs/specs/dashboard.md -->

### Testing and results

This section reports what we measured on the prototype at the end of the fall semester: the automated test results, the pipeline and page load times on our demo data, an initial comparison of the top 100 wallets with all other wallets, and the procedure for validating our PNL against Predicts.guru and Polymarket Analytics in the spring. Every number below was produced by running the code in `prototype/` on December 20, 2026, on the synthetic demo dataset described in the planned activities (#196). None of it is SonarX data, and none of it should be read as a finding about Polymarket traders. What it demonstrates is that the pipeline, the rankings and the pages work end to end on data the size of a small real sample, and that the measurements we promised in §2 can be taken as soon as SonarX's tables are mapped.

#### How the prototype is tested

Each rule in our three specifications has at least one automated test in `prototype/tests/`, written with pytest. The tests adhere to three habits.

The first is that the expected values come from outside the code. The PNL specification contains a worked example for one wallet, W, whose realized and unrealized PNL we computed by hand before any code existed, and the ranking specification extends it with five example wallets and their expected ranks and metrics. These examples are stored as fixtures, and the tests compare the code's output with the hand computed figures to the cent. A test that only compared the code with itself would pass even if the rule were wrong.

The second habit is that each test checks one rule and is named after it, e.g. `test_fr6_the_sale_takes_all_of_the_oldest_lot_before_the_next`. Removing or changing that rule in the code makes exactly that test fail, so a reviewer can tell from a failing test which requirement broke.

The third habit is that the tests never need SonarX's credentials. Code that talks to Snowflake is isolated in `prototype/src/database/`, and its tests replace the connection with a fake one that records the SQL it was given. The one test that runs a real query against Snowflake is in `tests/integration/` and is skipped unless every `SNOWFLAKE_` variable is set. This is why continuous integration can run the whole suite on every pull request.

The same suite runs in GitHub Actions on Python 3.12 for every pull request, and branch protection blocks a merge while it fails.

#### Test results

Running `python -m pytest -q` from `prototype/` collected 277 tests: 276 passed, 1 was skipped (the live Snowflake smoke test, because no credentials were set), and none failed. The full run took about 5 seconds. Table 1 sorts tests by which part of the system they check.

*Table 1. Automated tests by area, from `python -m pytest -q` on December 20, 2026.*

| Area | Test files | Tests | What the tests check |
|---|---|---|---|
| Configuration and Snowflake access | `test_settings.py`, `test_snowflake_client.py` | 10 | missing settings stop the run with a clear message, and the password never appears in output |
| Extraction and records | `test_extract.py`, `test_records.py` | 32 | the SQL reads only trades and resolutions up to T in chain order, and each row becomes an exact `Decimal` record |
| Positions and FIFO lots | `test_positions.py` | 9 | one position per wallet, market and outcome token, chain order, one lot per buy, and the incomplete flag |
| Resolution matching | `test_resolutions.py` | 7 | a position is closed only by a resolution at or before T, with its payouts attached |
| Realized and unrealized PNL | `test_realized_pnl.py`, `test_unrealized_pnl_totals.py` | 22 | FIFO sale matching, payouts on resolution, marking open lots to the latest price, and wallet totals that match the worked example |
| Rankings | `test_pnl_ranking.py`, `test_roi_ranking.py`, `test_wallet_ranking_summary.py` | 29 | both rankings, every tie break, each minimum activity threshold and the top N cut |
| Trading behavior | `test_trading_metrics.py`, `test_entry_categories.py`, `test_wallet_behavior.py` | 44 | win rate, holding period, open position age, average entry price and categories, with empty values instead of zero |
| Pipeline run | `test_run_pipeline.py` | 11 | every step in order, the printed leaderboards, and storing a run as one SQLite snapshot |
| Demo dataset | `test_demo_dataset.py`, `test_demo_dataset_pages.py` | 31 | the dataset is the same on every run, fills a top 100, and the pages show exactly what the pipeline computed for each window |
| Dashboard pages and results API | `test_leaderboard.py`, `test_wallet_lookup.py`, `test_api.py` | 81 | sorting, windows, filters, wallet search, error messages, and that no page recomputes PNL |
| Live Snowflake smoke test | `tests/integration/test_smoke_query.py` | 1 | one read only query, skipped without credentials |
| **Total** | 21 files | **277** | 276 passed, 1 skipped, 0 failed |

Two results matter most for the spring. The worked example passes end to end, so the FIFO rules, the payout rule and the marking rule agree with the hand computed figures in our specification, and the dashboard tests verify that it shows exactly the numbers that our pipeline produced for each window. What the suite cannot show yet is that our SQL matches SonarX's real table and column names, since the extraction tests run against a fake connection. That is the first check of the spring, in Objective 1.1.

#### Pipeline run time and page load times

Both parts of the dashboard spec require that our pages load in under 3 seconds using our demo data (NFR-1, Objective 3.4) and that the pages only read precomputed results (NFR-2). We have measured both of these: the time it takes for the pipeline to compute the results and the time it takes for a page after the results have been precomputed.

Our demo data contains 6,637 trades by 151 wallets in 42 markets. As of November 28, 2026, 32 of these markets have been resolved. Our times were measured using a two core Linux machine running Python 3.13. The continuous integration system uses Python 3.12. The pipeline and page times are listed in Table 2 and Table 3 respectively.

*Table 2. Pipeline run time on the demo dataset (seven runs of the full pipeline, and one precompute of all four windows).*

| Step | Result |
|---|---|
| Positions built from the 6,637 trades | 1,912 |
| Full pipeline run, all time window (positions, statuses, PNL, both rankings), median of 7 runs | 0.076 s |
| Slowest of the 7 runs | 0.157 s |
| Precomputing all four windows (7, 30, 90 days and all time), including behavior metrics and position rows | 0.344 s |
| Wallets eligible for the ROI ranking (10 markets, 30 trades, 1,000 USD spent) | 100 of 151 |

*Table 3. Page load times, measured with `curl` against the running dashboard on the same machine (20 requests per page after one warm up request; times include rendering and the local network round trip).*

| Page | Median | Slowest | Page size |
|---|---|---|---|
| Leaderboard, all time, sorted by total PNL | 3.6 ms | 5.3 ms | 34 KB |
| Leaderboard, all time, sorted by ROI | 4.0 ms | 4.5 ms | 34 KB |
| Leaderboard, 30 days, sorted by total PNL | 3.5 ms | 4.4 ms | 36 KB |
| Leaderboard, all time, at least 50 trades | 2.6 ms | 5.1 ms | 14 KB |
| Wallet lookup, top ranked wallet | 2.1 ms | 3.0 ms | 7 KB |

Our pages are approximately a thousand times faster than the 3 second requirement. From these times we can extract the following information. Precomputing is the correct approach since computing the results from scratch takes around one third of a second using our data, but the pages do not have to pay this time since they only read precomputed results. The time it takes for a page also does not depend on the number of trades that result in the rows displayed, but rather on the number of rows displayed. Thus, the 100 row leaderboard will take roughly the same amount of time regardless of the time period and the filtered leaderboard has fewer rows so it is faster. These times do not address the open question in the dashboard spec regarding what constitutes as loaded (OQ-6). These times represent the time it takes for the server to respond rather than the time until a browser has loaded the page. Additionally, these times were measured on the same machine as the server. For CPSC 491, Objective 3.4 repeats these times by loading them in a browser over a network using all 12 months of SonarX data. While the time it takes for the pipeline will be much longer, we expect the pages to remain the same in size.

#### The top 100 compared with all other wallets

Objective 2.3 requires us to compare the top 100 traders based on total PNL to all the other wallets using at least three written comparisons. We performed this comparison using our demo data with the same code that will be used on the SonarX data. For the all time period, the pipeline ranks all 151 wallets based on total PNL. The top 100 are grouped together and the remaining 51 are in the second group. For each behavior metric in the ranking specifications, statistics are calculated for both groups. We use medians instead of averages since a small number of big winners and losers would cause the average to be very different from the average for most wallets. The results of this are listed in Table 4.

*Table 4. Top 100 wallets by total PNL compared with the other 51 wallets, demo dataset, all time window, as of November 28, 2026.*

| Measure | Top 100 | Other 51 wallets |
|---|---|---|
| Wallets with total PNL above zero | 79% | 0% |
| Sum of total PNL | 43,335.06 USD | −32,458.08 USD |
| Median total PNL | 192.90 USD | −347.75 USD |
| Median ROI | 8.36% | −18.30% |
| Median win rate | 60.0% | 33.3% |
| Median average entry price | 0.529 | 0.462 |
| Median of each wallet's median holding period | 54.7 days | 48.8 days |
| Median number of trades | 45 | 44 |
| Median number of distinct markets | 13 | 13 |
| Median amount spent | 2,173.57 USD | 2,147.65 USD |
| Most common primary category | Economics (23 wallets) | Politics (12 wallets) |

Our data is synthetic. The patterns in the data were inserted by the program that created the data, `prototype/tests/fixtures/make_demo_dataset.py`. This program assigns each wallet a hidden attribute called "skill." The skill is the probability that the wallet will trade the winning side in a market. Regular wallets have a skill between 35% and 65%. The four big winners have a skill between 85% and 92%. And the four big losers have a skill between 8% and 15%. This allows for a good evaluation of our approach since in this data we know the reason for profit. We can then see if our comparison detects this. Our findings are as follows.

1. Win rate separates the two groups, and activity does not. The top 100 had a median win rate of 60% for closed bets and the remaining wallets had a 33% win rate. Also, the number of trades for the two groups are very similar (45 vs. 44), the number of markets are also similar (13 for both) and the amount of money is also very similar (approximately 2,170 USD vs. 2,150 USD). The only difference implemented by the generator in the wallets is the number of times the wallet picks the winning side. This difference was found and no other differences were found. This is what we wanted. Our ranking rewards picking correct sides instead of simply making or spending more, assuming size and skill are independent in our dataset.

2. A small number of wallets have the highest profits. The top 10 wallets had 60.6% of the net PNL of the top 100. Additionally, 21 of the top 100 wallets had a net loss. These results are due to the number of wallets in our dataset. Since there are only 151 wallets, the top 100 represents two thirds of all wallets. This means that the top 100 will contain a large number of normal and even losing wallets. For SonarX’s data, the top 100 will represent a small amount of proxy wallets. Thus, we would expect the top 100 to be more uniformly profitable. We will use the same two results for SonarX to verify this.

3. Winning wallets have a higher price per share. The median average purchase price for the top 100 is 0.529 compared to 0.462 for the remaining wallets. In the generator, prices move towards 0.97 for the side that will win and towards 0.03 for the side that will lose. Thus, a wallet that is more likely to purchase the side that will win will have a higher purchase price. On Polymarket, the price represents the entire market’s belief in the likelihood of that event [3]. This is also largely supported by research on prediction markets [8]. However, the price only represents the mean belief of traders within a range [9]. If this were also found in SonarX’s data, it would imply that profitable wallets are purchasing events that the market already believes in instead of long shots. This will be tested in the spring, but is not a result.

4. Holding time and market type do not separate the two groups in this dataset. The top 100 also have a slightly longer holding time (54.7 days versus 48.8 days in the median). The most likely primary type for the top 100 is also Economics instead of Politics. However, holding time and market type are assigned randomly to the wallets by the generator. Thus, these are noises that should not be over interpreted in a true separation. In the spring, differences of this magnitude will be considered unexplained until they can be found in more than one time period.

Two takeaways from this analysis are relevant to CPSC 491. The size and medians should be included with every result because, as seen in number 2, the size of the compared group determines the meaning of the top 100. Also, every result should be found in more than one time period because a trend found in all data may only be found based on a small number of initial trades.

#### Validating our PNL against Predicts.guru and Polymarket Analytics

Objective 1.4 compares the PNL for at least 25 wallets using two external systems: Polymarket Analytics [4] and Predicts.guru [5]. SonarX’s actual trades are required for this objective and will be performed between weeks 5 and 7 in the spring (§6). The approach for this objective is now set and cannot be manipulated after the fact. In the worked example, the calculations are protected. This ensures the aspects that cannot be verified using the fixtures: that all of SonarX’s trades are complete, that the correct columns are used, and that the interpretations are the same as what SonarX’s users are familiar with using the public leaderboards.

- **Sample.** At least 25 proxy wallets: 10 from the top of our PNL ranking, 10 ordinary wallets chosen at random from those that pass the minimum activity rules, and 5 wallets with something unusual, such as open positions at T, a market that resolved to a payout other than 1.00 or 0.00, or a sale larger than the shares held. The random choice uses a fixed seed that is recorded with the results.
- **Same window and time.** For each wallet we compute PNL as of a stated time T and record the time at which we read each tool's figures. Where a tool reports PNL over all time and our window is 12 months, we either extend our window for that wallet or compare realized PNL on positions opened and closed inside the window only.
- **What is compared.** Realized PNL, unrealized PNL and total PNL, each to the cent, plus the number of positions where a tool shows them.
- **Tolerance.** Our mentor asked us to set the tolerance together after a first pass. Our starting proposal is a difference of at most 1% of the wallet's total amount spent, or 1 USD, whichever is larger, and the final tolerance will be recorded with the date it was agreed.
- **Explaining differences.** Every wallet outside the tolerance gets a written cause from a fixed list: a different cost basis (our specification uses first in, first out, and a tool may use average cost), a different price for open positions, trades outside the window, fees, events other than buys and sells such as splits, merges and redemptions, or a bug in our code. A difference with no cause from the list is treated as a bug until shown otherwise.
- **Report.** A table of every wallet with the three PNL figures from each source, the difference, and the cause, and a count of how many wallets agree within the tolerance with each tool.


### Planned activities: the work items

The goals and objectives in §2 are tracked as epics and user stories. Each user story is broken into the features it needs, each feature into tasks, and a task into sub tasks where that helps, all linked as GitHub sub issues so a reader can start at a goal and walk down to the smallest piece of work. A feature does not have to be code: writing a specification, designing a data model or drawing a data flow diagram is a feature or a task, and it closes when a reviewed pull request merges the document it produces. Story points sit on the user story only, so none of the items below carry their own, except the writing tasks at the end of this section that have no objective above them. Each paragraph ends with the issues it describes.

#### Goal 1: computing the profit and loss of each proxy wallet

Objective 1.1 starts with a data source specification. Both of our specifications leave the question of which SonarX tables and columns hold each field to a separate document, because the answer depends on the Polymarket schema documentation SonarX shares with our Snowflake access. Justin Cox maps the trade and market resolution tables from that documentation and writes the specification, covering scope, functional and non functional requirements, acceptance criteria and open questions in the same form as our other specifications. [[feature:#83]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/83 "Data source specification for Polymarket trades and market resolutions") [[task:#103]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/103 "Map SonarX's Polymarket trade and resolution tables and columns from the schema docs") [[task:#104]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/104 "Write docs/specs/data-sources.md (scope, requirements, acceptance criteria, open questions)")

The prototype reads those tables through one extraction layer in `prototype/src/database/`, so that position matching, PNL and ranking never talk to Snowflake directly and can be tested on synthetic fixtures. Bryan Orozco wired the project skeleton and the Snowflake connection in Sprint 3, with credentials supplied only through environment variables. In Sprint 4 Kyle Quach wrote the read only queries in `extract.py`: one pulls every trade in the 12 months before the as of time T in chain order (block, then position in the block), and the other pulls the resolutions, up to T, of the markets those trades touched. The table and column names sit in one configurable schema and are checked before they are used, because they stay our best guess until the data source specification maps SonarX's real names, and the queries are tested against fixtures rather than live data. Bryan Orozco added the step that turns the returned rows into the trade and resolution records the pipeline uses. The team now has access to SonarX's console, where its data dictionary lives. [[feature:#84]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/84 "Snowflake extraction layer in prototype/src/database") [[task:#62]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/62 "Wire prototype v0 infrastructure: project skeleton and Snowflake connection") [[task:#105]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/105 "Write read only extract queries for trades and resolutions over the 12 month window, with fixture tests") [[task:#153]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/153 "Get SonarX console access and Snowflake credentials for all four members") [[task:#179]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/179 "Convert extracted trade and resolution rows into Trade and Resolution records")

The structure of `prototype/` follows the architecture and implementation design. The high level architecture and system context diagrams merged in Sprint 2, and Kyle Quach revised both in Sprint 3. The implementation design lays out the module folders, configuration and secret handling, and the order the prototype is built in. Kyle Quach then expanded the architecture document, also in Sprint 3, into the six parts a design document needs: the system context, the components and their responsibilities, the data model, the data flow, the key decisions with the alternatives we rejected, and what is not designed yet. [[feature:#85]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/85 "Prototype architecture and implementation design") [[task:#56]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/56 "Write docs/design/architecture.md with high level architecture and system context diagrams") [[sub-task:#80]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/80 "Revision of High Level Architecture and System Context Diagrams") [[task:#61]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/61 "Write docs/design/implementation.md (module layout, configuration, build order)") [[task:#106]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/106 "Expand architecture.md into the six design sections Kyoung lists")

Objective 1.2 rests on the position matching and PNL specification, which defines how trades become positions, how FIFO lots are built and matched, and when a position is open or closed. The draft merged in Sprint 2. Six open questions remain for our mentor and SonarX's data owner, about incomplete positions, trading fees, latest prices, other events that change a wallet's shares, payouts other than 1.00 or 0.00, and the validation tolerance; Bryan Orozco owns getting those answers. [[feature:#86]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/86 "Position matching and PNL specification") [[task:#55]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/55 "Draft docs/specs/pnl-calculation.md (Goal 1 definitions)") [[task:#107]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/107 "Get answers to PNL spec open questions Q1 to Q6 from Erel and Sergio")

The PNL pipeline design shows how the pipeline steps fit together through three documents: the data model with its entity relationship diagram, the data flow design with its Level 0 and Level 1 diagrams, and the PNL pipeline design with a UML sequence diagram of one PNL run. The data flow design numbers its processes the same way the specifications number the pipeline steps, so a process in a diagram and a step in a specification always mean the same thing. [[feature:#87]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/87 "PNL pipeline design: data model, data flow and sequence diagrams") [[task:#57]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/57 "Write docs/design/data-model.md with the ER diagram") [[task:#58]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/58 "Write docs/design/data-flow.md with Level 0 and Level 1 data flow diagrams") [[task:#59]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/59 "Write docs/design/pnl-pipeline.md with a UML sequence diagram of a PNL run")

The first half of the Sprint 3 demo slice is the position builder. Bryan Orozco implemented grouping trades into one position per wallet, market and outcome token with FIFO lots, including the rule that marks a position incomplete when a sale is larger than the shares held, and then the matching of each position to its market resolution to set it open or closed. Each functional requirement has a test, and both merged in Sprint 3. [[feature:#88]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/88 "Position builder and resolution matching in the prototype (FR-1 to FR-5, FR-8 to FR-10)") [[task:#108]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/108 "Implement position grouping and lot building (FR-1 to FR-5) with tests") [[task:#109]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/109 "Implement resolution matching and open or closed status (FR-8 to FR-10) with tests")

Objective 1.3 is the second half of the Sprint 3 slice. Justin Cox implements FIFO sale matching and realized PNL, using the worked example in the specification as tests that fail if any one rule is removed, and then unrealized PNL, wallet totals and the incomplete flag. Bryan Orozco writes the setup, run and test steps in `prototype/README.md` and updates §5 so the proposal says what the prototype does today. [[feature:#89]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/89 "Realized and unrealized PNL in the prototype (FR-6, FR-7, FR-11 to FR-15)") [[task:#110]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/110 "Implement FIFO sale matching and realized PNL (FR-6, FR-7, FR-11) with the worked example as tests") [[task:#111]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/111 "Implement unrealized PNL, wallet totals and the incomplete flag (FR-12 to FR-15) with tests") [[task:#112]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/112 "Write prototype/README.md setup, run and test steps for the PNL slice and update proposal §5")

Objective 1.4 checks the calculated PNL against Polymarket Analytics and Predicts.guru. This requires the actual trades from SonarX, thus this is scheduled for weeks 5 to 7 in the spring. This fall, Bryan Orozco set the method mentioned in Testing and results above using the following requirements: a fixed list of reasons for each error, a starting tolerance, the same as of time for every source at the same time for at least 25 normal and very successful wallets. [[feature:#90]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/90 "PNL validation against Predicts.guru and Polymarket Analytics") [[task:#113]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/113 "Choose the 25 wallet validation sample, both highly profitable and ordinary") [[task:#114]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/114 "Compare computed PNL to Predicts.guru and Polymarket Analytics and write up the discrepancies")

#### Goal 2: the most profitable traders and what drives them

Objective 2.1 rests on the trader ranking and behavior specification, which defines total PNL, return on investment, the minimum activity rule, the two rankings and their tie breaks. The draft merged in Sprint 2, and seven open questions remain for our mentor and SonarX's data owner. [[feature:#91]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/91 "Trader ranking and behavior specification") [[task:#54]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/54 "Draft docs/specs/trader-ranking.md (Goal 2 definitions)") [[task:#115]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/115 "Get answers to ranking spec open questions Q1 to Q7 from Erel and Sergio")

Kyle Quach implemented the ranking in the prototype in Sprint 4, in `prototype/src/services/pnl_ranking.py`. The PNL ranking orders wallets by total PNL rounded to the cent, and breaks ties by return on investment, then total spent, then the earliest first trade, then wallet address. The ROI ranking first drops every wallet below the minimum activity thresholds on distinct markets, trades and total spent, which keep one lucky bet on a nearly empty wallet from taking the top. It then orders the rest by return on investment rounded to four decimal places, and breaks ties by total PNL, total spent, earliest first trade and address. Both rankings return the top N and keep each wallet's incomplete flag. The thresholds and N are settings, and the run command uses the specification's starting values of 10 markets, 30 trades, 1,000 USD spent and N = 100. [[feature:#92]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/92 "Wallet ranking in the prototype (FR-1 to FR-10)") [[task:#116]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/116 "Implement total PNL, ROI and the PNL ranking with tie breaks (FR-1 to FR-5) with tests") [[task:#117]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/117 "Implement the ROI ranking with minimum activity thresholds (FR-6 to FR-10) with tests")

Justin Cox built the trading behavior metrics for Objective 2.2 in Sprint 4. For each wallet the prototype now reports its win rate, counting only closed positions that are not incomplete, and the mean and median holding period of those positions in days, where a position closes at the sale that emptied it or at the market's resolution if that came first. Open and incomplete positions are counted separately, and each open position is reported with its age instead of a holding period. The prototype also reports the wallet's average entry price over its buys, weighted by shares, and, for each market category it traded, its share of the wallet's spending and its total PNL, with the category it spent the most on marked as primary. A metric with nothing to divide, such as the win rate of a wallet with no closed positions, is left empty rather than shown as zero, because an empty win rate and a 0% win rate mean different things. Twenty-three tests reproduce the specification's worked example for wallet W, and each fails if its requirement is removed. Two inputs are stand-ins until our mentors answer: market categories are fixed test values until we learn which column holds them, and the metrics are computed for every wallet until we know which wallets count as ranked. The pipeline command does not print these metrics yet, but the dashboard computes them for every window when it starts. Bryan Orozco, who did not write the code, checks the metrics for three wallets by hand against the code's output. [[feature:#93]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/93 "Trading behavior metrics in the prototype (FR-11 to FR-18)") [[task:#118]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/118 "Implement win rate, holding period and open position age (FR-12, FR-13, FR-16 to FR-18) with tests") [[task:#119]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/119 "Implement average entry price and market categories (FR-14, FR-15) with tests") [[task:#120]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/120 "Hand check the metrics for 3 wallets against the code output (reviewer did not write the code)")

Objective 2.3 involves comparing the top 100 wallets to all the other wallets. This was completed on the demo data this fall using the same code that will be used on SonarX data. The results of the comparison and four comments are detailed in Testing and results above. These comments are regarding the analysis of the method on the fake data, and not relating to the Polymarket wallets. During the spring, Justin Cox will calculate the value for each behavior metric for both sets using SonarX data. Then, Bryan Orozco will reproduce the comments using these values. [[feature:#94]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/94 "Top 100 versus remaining wallets comparison") [[task:#121]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/121 "Compute each behavior metric for the top 100 and for all other wallets") [[task:#122]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/122 "Write at least three observations on profitable versus unprofitable traders")

#### Goal 3: the client facing dashboard

**Objective 3.1**

Before starting the dashboard, Leila De Belen put together a list of questions that SonarX clients would want answered. She based it on the questions our mentor sent on October 20, and Erel approved the final list on November 5, 2026. This gave us a clear idea of what clients wanted to see and helped guide the dashboard development. [[feature:#95]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/95 "Dashboard client question list") [[task:#123]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/123 "Draft docs/specs/dashboard-questions.md from Erel's starting client questions") [[task:#124]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/124 "Get the dashboard question list approved by Erel")

**Objective 3.2**

We used two documents to plan the dashboard. The dashboard specification explains what each page needs to show and how it should work, while the dashboard page flow design shows how clients move between the leaderboard and wallet lookup pages. These documents helped us plan the layout and make sure the dashboard covered the questions our mentor had approved. [[feature:#96]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/96 "Dashboard specification (Goal 3)") [[task:#125]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/125 "Write docs/specs/dashboard.md (scope, requirements, acceptance criteria, open questions)") [[feature:#97]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/97 "Dashboard page flow design") [[task:#60]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/60 "Write docs/design/dashboard-flow.md with the page flow diagram")

Leila De Belen built the leaderboard page during Sprint 4 using FastAPI, the same framework chosen for the results API. The page shows the top traders along with their realized, unrealized and total PNL, ROI and win rate. Clients can sort the results by any column, switch between the 7-day, 30-day, 90-day and all-time views, and filter traders based on their minimum number of trades. Each wallet also links to its own lookup page. The leaderboard uses rankings that have already been calculated, so changing the time window or sorting the results does not require running the pipeline again. If there are no stored results for a selected time window, the page displays a message instead. For now, the leaderboard uses our synthetic demo dataset until it is connected to the results API. [[feature:#98]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/98 "Leaderboard page") [[task:#126]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/126 "Build the leaderboard table with sorting by total PNL and by ROI") [[task:#127]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/127 "Add the leaderboard filters the approved question list calls for") [[story:#35]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/35 "Objective 3.2: Create a leaderboard page to display the top traders and allow filtering and sorting of these traders")

**Objective 3.3**

The wallet lookup page lets clients search for a wallet and see more information about its trading activity. Leila De Belen built it during Sprint 4 alongside the leaderboard. Clients can open the page by clicking a trader on the leaderboard or entering a wallet address into the search box on either page. If the address is invalid or does not exist in the stored results, the page displays a clear message instead of an error.

The page separates open and closed positions so clients can see the difference between a wallet's current and past trades. Open positions show their mark price and unrealized PNL, while closed positions show their realized PNL. The page also displays the wallet's realized, unrealized and total PNL, along with other trading metrics such as win rate, average entry price, holding period, the number of open and incomplete positions, and the market categories it has traded. If there is not enough information to calculate a metric, the page leaves it empty instead of showing zero. Like the leaderboard, the wallet lookup page uses results that have already been calculated and currently runs on the same synthetic demo dataset until the results API is connected. [[feature:#99]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/99 "Wallet lookup page") [[task:#128]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/128 "Build wallet search and the open and closed positions table") [[task:#129]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/129 "Show the wallet's realized and unrealized PNL and behavior metrics")

Kyle Quach built the results API in Sprint 4 with FastAPI, the same framework as the pages. It serves the PNL and ROI leaderboards at `/rankings/pnl` and `/rankings/roi` and one wallet's summary at `/wallets/{address}`, and answers a wallet it has no results for with not found. It reads only from the SQLite results file, where each pipeline run is written as one snapshot and only the latest published snapshot is served, so no request recomputes PNL. Connecting the two pages to it is the next step; until then they show the demo wallets. [[feature:#100]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/100 "Results API that serves the dashboard pages") [[task:#130]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/130 "Serve leaderboard and wallet results from precomputed tables")

Objective 3.4 ensures that all pages are under 3 seconds using the demo data. Page results are pre-computed and instead pages only retrieve the already computed results. For the demo data, we found that all pages were completed in under 6 milliseconds on December 20, 2026. The values and their uses are detailed in Testing and results above. [[feature:#101]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/101 "Page load times under 3 seconds on demo data") [[task:#131]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/131 "Precompute rankings and wallet summaries so pages read stored results") [[task:#132]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/132 "Measure every page's load time on the demo data and record the results")

The demo data those load times are measured on is a synthetic dataset that Justin Cox built because SonarX's Polymarket tables are not yet mapped to the fields our specifications need. It holds 151 made up wallets and about 6,600 trades across 40 markets over the last 12 months, including wallet W from the worked example, enough wallets for a full top 100 on both leaderboards, at least one wallet that fails each activity threshold, open positions and incomplete wallets. It is generated from a fixed seed so it is the same on every run, runs through the pipeline into the SQLite results file, and is not Polymarket data. Its size is our proposed answer to the dashboard specification's open question about demo data size, not a settled one. [[task:#196]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/196 "Build a fake demo dataset of trades and resolutions for the Tuesday dashboard demo")

After the synthetic dataset was merged, Leila De Belen ran both dashboard pages using the new data. When the dashboard starts, the pipeline runs once for each of the four time windows using the trades from that period. This gives the leaderboard a top 100 for every window, and each ranked wallet has its own page showing its positions and trading activity. We also added a test to make sure the rankings shown on the dashboard match the pipeline's output when using the same trades and reference time. The five worked example wallets can also still be viewed separately. One thing we noticed was that the ROI rankings are empty for the 7-day, 30-day and 90-day windows because not enough wallets meet the minimum activity requirements during those periods. All the wallets and trades in the demo dataset are made up, so the dashboard does not display any actual SonarX data yet. [[task:#200]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/200 "Run the dashboard pages on the synthetic demo dataset")

Objective 3.5 closes the semester's work with a demonstration to SonarX. Bryan Orozco runs the demo, records the feedback in a meeting issue, and files an issue for each change SonarX asks for. [[feature:#102]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/102 "SonarX dashboard demo and feedback") [[task:#133]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/133 "Run the dashboard demo with SonarX and record their feedback in a meeting issue") [[task:#134]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/134 "File an issue for each change SonarX asks for")

#### Work that sits outside the objectives

Sprint 1 was mostly writing and setup. Justin Cox replaced the course setup guide with our team README and filled in the README and the assistant instructions, which Bryan Orozco later updated with the SNX-1 project details. Leila De Belen filled in the cover page and drafted the introduction, drawing on research by Kyle Quach on how prediction markets work and by Justin Cox on existing PNL and leaderboard tools. The team recorded the kickoff meeting with SonarX, and Bryan Orozco wrote the goals and objectives into this proposal and wrote the Sprint 1 review. [[task:#1]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/1 "Replace course setup guide README with team README template") [[task:#3]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/3 "Fill in team README.md and CLAUDE.md") [[task:#10]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/10 "README and CLAUDE.md") [[task:#11]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/11 "Fill proposal cover page and draft §1 Introduction: background") [[sub-task:#12]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/12 "Research: how prediction markets and Polymarket work") [[sub-task:#13]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/13 "Research: existing Polymarket PNL and leaderboard tools") [[task:#20]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/20 "SNX-1 Kickoff Meeting Notes (Oct 6, 2026)") [[task:#41]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/41 "Write §2 Goals and Objectives and §4 work item links into proposal.md") [[task:#42]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/42 "Write the Sprint 1 review (docs/sprint-reviews/sprint-1.md)")

Sprint 2 continued the proposal. Leila De Belen wrote §3, and Bryan Orozco filled in the development plan, replaced the template references with our sources, condensed the team's research into one project context document, cited the Sprint 2 work items in this section, and wrote the Sprint 2 review. The prototype stack was decided early in Sprint 3 and is recorded at the start of this section. [[task:#49]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/49 "Write §3 Proposed Approach in proposal.md") [[task:#50]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/50 "Fill in docs/development-plan.md") [[task:#51]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/51 "Fix §8 References in proposal.md") [[task:#63]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/63 "Write the team source of truth doc from today's research") [[task:#65]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/65 "Cite the Sprint 2 work items in proposal §4") [[task:#53]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/53 "Write the Sprint 2 review (docs/sprint-reviews/sprint-2.md)") [[task:#52]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/52 "Record the chosen prototype stack in CLAUDE.md and proposal §4")

In Sprint 3, Bryan Orozco brought the repository in line with the course's Sprint 3 guidance: pull requests merged into our integration branch now close their issues, every user story is broken into features and tasks, and this section describes the work in prose. [[task:#82]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/82 "Bring repo in line with Sprint 3 instructions: auto close, issue chain, §4 prose")

Later in Sprint 3, Bryan Orozco copied the full text of every specification and design document into this section, under the paragraph that indexes it, so the proposal can be read on its own; the documents in `docs/` remain the versions the team edits. Each summary now lives in its own document so every figure appears once, and CI checks that the copies match their sources. He is also writing the Sprint 3 review. [[task:#141]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/141 "Bring the full text of every spec and design document into proposal §4") [[task:#142]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/142 "Write the Sprint 3 review (docs/sprint-reviews/sprint-3.md)") [[task:#147]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/147 "Fix duplicate figures in proposal §4 and check the document copies in CI")

Bryan Orozco also drafted §5, §6 and §7 for the team to edit before report draft #2: the outcomes and what prototype v0 shows, the spring timeline for CPSC 491, and the AI usage disclosure. He updated the team's AI rules for the course's change on AI assisted proposal writing, and corrected who built each part of the Sprint 3 prototype in this section. At the end of Sprint 3 he releases the sprint's work to our main branch as version 0.4. He also got SonarX console access for the whole team, confirmed on November 28, 2026, and Justin Cox removes the blank review row placeholder from the data model design. [[task:#149]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/149 "Draft proposal §5 Project Outcomes, §6 Project Timeline and §7 AI Usage") [[task:#152]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/152 "Update our AI rules for the course change and fix stale facts in proposal §4") [[task:#154]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/154 "Release 0.4: merge develop into main for the Sprint 3 review and tag v0.4") [[task:#153]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/153 "Get SonarX console access and Snowflake credentials for all four members") [[task:#155]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/155 "Remove the blank review row placeholder in docs/design/data-model.md")

In Sprint 4, Bryan Orozco acted on the course's November 27 readiness check. He merged main back into develop, because the architecture revision had been merged into main directly and later pull requests were carrying it a second time. He replaced the Word converter with the course's November 18 version, which scales every picture to fit the page, and exported our issue titles so the issue tables in the appendix carry them. He is also expanding the environment and resources part of this section into one subsection per tool, and rewriting the abstract, related work and problem statements as full prose. Justin Cox gets Kyle Quach's extract and ranking pull requests ready to merge: their tests renamed so continuous integration runs them, the two ranking modules reconciled, and the branches brought up to date. Bryan Orozco also added the step that turns the rows the extract returns into the trade and resolution records the PNL code uses, so the pipeline can run on SonarX data once credentials arrive. He then added one command that runs every step in order and prints both leaderboards, which is what the demo runs. For the Preview Paper he also brought §5's description of the prototype up to date and fixed the header the Word converter reads for the cover page. [[task:#164]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/164 "Sync main back into develop so #157's architecture revision is on develop") [[task:#165]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/165 "Update the Word converter to the Nov 18 course version and export issues.json") [[task:#166]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/166 "Expand proposal §4 Environment and resources into a subsection per tool with reasons") [[task:#167]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/167 "Rewrite proposal §0 Abstract, §1.1 Related Work and §1.2 Problem Statements as full prose") [[task:#172]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/172 "Get the extract and ranking PRs (#158, #161, #162) [[task:#179]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/179 "Convert extracted trade and resolution rows into Trade and Resolution records") [[task:#181]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/181 "Add a command that runs the pipeline end to end and prints both leaderboards") ready to merge") [[task:#201]](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/201 "Update proposal §5 prototype paragraph and header block for the Preview")

## 5. Project Outcomes

> Describe the outcomes or deliverables, e.g., final project report, user
> manuals, source code, data or database files, etc.
>
> Note: the deliverables always include the team GitHub repository, which
> must already contain prototype v0 (a thin end-to-end proof-of-concept,
> however small, running when this proposal is submitted). Briefly describe
> what your v0 demonstrates and how to run it.

When the project is finished, SonarX will have a working profit and loss tool for Polymarket built on its own Polygon data in Snowflake. A SonarX client will be able to open the dashboard, see the most profitable traders over a chosen time window, sort and filter that leaderboard by total PNL or by return on investment, and open any wallet to see its open and closed positions, its realized and unrealized PNL, and the trading behaviors behind its results. Behind the dashboard sits a Python pipeline that reads Polymarket trades and market resolutions, groups them into positions, matches each sale against the oldest purchase first, and computes PNL, rankings and behavior metrics as of a stated time.

The deliverables are the team GitHub repository, which holds the pipeline, its tests, the specification and design documents and every sprint review; a validation report comparing our PNL for at least 25 wallets with Predicts.guru and Polymarket Analytics; a written comparison of the top 100 traders with all other wallets, with at least three observations; the dashboard, with every page loading in under 3 seconds on our demo data; a record of SonarX's feedback from the dashboard demo; and the final report.

The prototype lives in `prototype/` and runs today without Snowflake credentials. It turns trades and market resolutions into positions with a lot for every purchase, marks each position open or closed against its market's resolution, computes realized and unrealized PNL with exact decimal arithmetic, ranks wallets by total PNL and by return on investment, and computes each wallet's win rate, average entry price, holding period and market categories. It runs on two inputs: the worked example from our PNL specification, and a synthetic demo dataset of 151 made up wallets and about 6,600 trades, so it shows no SonarX data yet. A run can store its rankings and wallet summaries in a SQLite file, which a small results API serves, and the dashboard's leaderboard and wallet lookup pages run on the demo dataset for the 7, 30 and 90 day and all time windows. To run it, install Python 3.12, then from `prototype/` run `pip install -r requirements.txt`. `python src/app/run_pipeline.py --demo --store` runs the pipeline on the demo dataset and stores the results, `python src/app/leaderboard.py` starts the dashboard at http://127.0.0.1:8000/leaderboard, and `python -m pytest -q` runs the tests, each of which checks a requirement of our specifications. `prototype/README.md` covers the other options, the results API and the live smoke query for when credentials are set. §5.1 below is the user manual and installation guide.

### 5.1 User Manual and Installation Guide

This document is intended for a SonarX developer or someone interested in running the prototype on their own machine. All steps were completed on December 20, 2026. No SonarX credentials are required except for the final step.

**Requirements.** Python 3.12 (continuous integration uses 3.12; 3.13 also worked in our measurements), Git, and about 100 MB of disk space. The commands below are for macOS or Linux; on Windows, activate the environment with `.venv\Scripts\activate` and copy files with `copy` instead of `cp`.

**Install.**

```bash
git clone https://github.com/Bryancostco/CPSC490-G04-EpicEngineers.git
cd CPSC490-G04-EpicEngineers
git checkout develop
cd prototype
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

**Check the installation.** Run `python -m pytest -q`. The expected result is 276 passed and 1 skipped; the skipped test is the live Snowflake check, which runs only when credentials are set.

**Run the pipeline.** `python src/app/run_pipeline.py` runs the worked example from our PNL specification and prints the PNL and ROI leaderboards, with the as of time, thresholds and N it used. `python src/app/run_pipeline.py --demo --store` runs the same steps on the synthetic demo dataset of 151 wallets and stores the rankings and wallet summaries in `prototype/results.db`.

**Use the dashboard.** `python src/app/leaderboard.py` starts the dashboard; open http://127.0.0.1:8000/leaderboard in a browser and press Ctrl+C in the terminal to stop it. On the leaderboard page:

- The window links choose 7 days, 30 days, 90 days or all time.
- Clicking a column heading sorts by that column; total PNL is the default, and ROI shows only wallets that pass the minimum activity rules (10 markets, 30 trades and 1,000 USD spent).
- The minimum trades box keeps only wallets with at least that many trades in the window.
- Clicking a wallet, or typing an address into the search box, opens the wallet page.

The wallet page shows the wallet's realized, unrealized and total PNL, its open positions with their mark price, its closed positions with their realized PNL, and its trading behavior: win rate, average entry price, holding period, open and incomplete position counts and market categories. A dash means there is nothing to compute, never zero. An address that is not `0x` followed by 40 hexadecimal characters, or that has no stored results, shows a message and keeps the user on the page.

**Use the results API.** `python -m uvicorn main:app --app-dir src` starts the JSON API on http://127.0.0.1:8000. `/rankings/pnl` and `/rankings/roi` return the stored leaderboards, `/wallets/{address}` returns one wallet's summary, and `/docs` lists every endpoint. The API reads the latest snapshot in the SQLite results file, so run the pipeline with `--store` first.

**Connect to SonarX's Snowflake data.** Copy `.env.example` to `.env`, fill in the `SNOWFLAKE_` values that SonarX shares through its Slack channel, and run `python src/app/smoke_query.py`, which runs one read only query and prints where the session landed. Never commit `.env`. A live pipeline run, `python src/app/run_pipeline.py --live --as-of <time> --latest-price TOKEN=PRICE`, needs a latest price for every open position until the source of latest prices is settled.

**Troubleshooting.** If a run says `Missing Snowflake settings`, the `.env` file is missing a value. If Python reports `ModuleNotFoundError`, run the command from `prototype/` with the virtual environment active. If port 8000 is in use, stop the other server or add `--port 8001` to the uvicorn command. `prototype/README.md` has the full list.

## 6. Project Timeline

> Identifies tasks (project objectives) to be performed, milestones to be
> met, and the estimated number of hours for each task.

In CPSC 491 we build the objectives in §2 in the order the data flows: first the PNL of every proxy wallet, then validation and rankings, then the behavior analysis, with the dashboard built alongside the analysis so the two meet for the demo to SonarX. The spring semester is planned as 16 weeks; week 16 is kept for the final report and presentation.

| Task (objective) | Milestone | Owner | Est. hours | Spring phase |
|---|---|---|---|---|
| 1.1 Collect Polymarket trades and market resolutions from SonarX's Snowflake data | Extract queries return the 12 month window, checked against SonarX's schema documents | Justin Cox, Kyle Quach | 40 | Phase 1, weeks 1 to 4 |
| 1.2 Associate each wallet's trades with their market resolutions | Every position is marked open or closed on SonarX's data | Kyle Quach | 24 | Phase 1, weeks 1 to 4 |
| 1.3 Compute realized and unrealized PNL for each proxy wallet | Wallet PNL for the full window, with the worked example still passing | Justin Cox | 40 | Phase 1, weeks 1 to 4 |
| 1.4 Test the PNL of at least 25 wallets against Predicts.guru and Polymarket Analytics | Validation report with every discrepancy explained | Bryan Orozco | 24 | Phase 2, weeks 5 to 7 |
| 2.1 Compute PNL and ROI for each wallet and produce the leaderboard | PNL and ROI rankings with tie breaks and minimum activity rules | Kyle Quach | 24 | Phase 2, weeks 5 to 7 |
| 2.2 Analyze the trading behaviors of each ranked wallet | Win rate, average entry price, categories and holding period for every ranked wallet | Justin Cox | 40 | Phase 3, weeks 8 to 10 |
| 2.3 Compare the top 100 traders with all other wallets | At least three written observations on profitable versus unprofitable traders | Justin Cox, Bryan Orozco | 24 | Phase 3, weeks 8 to 10 |
| 3.1 Get the dashboard question list approved by SonarX | Done this fall: approved by our mentor on November 5, 2026 | Leila De Belen | 0 | Done in CPSC 490 |
| 3.2 Build the leaderboard page with filtering and sorting | Leaderboard answers the approved questions on the demo data | Leila De Belen | 24 | Phase 4, weeks 8 to 13 |
| 3.3 Build the wallet lookup page | Positions, PNL and behaviors shown for any wallet | Leila De Belen | 40 | Phase 4, weeks 8 to 13 |
| 3.4 Make every page load in under 3 seconds on the demo data | Measured load times recorded for every page | Kyle Quach | 16 | Phase 4, weeks 8 to 13 |
| 3.5 Show the dashboard to SonarX and record their feedback | Demo held, feedback recorded and an issue filed for each change | Bryan Orozco | 16 | Phase 5, weeks 14 and 15 |
| Final report and presentation | Final report submitted | Whole team | 40 | Week 16 |

The hours are estimates of 8 hours per story point on each objective's issue, plus the final report, about 350 hours in total or about 5 hours per member per week. The project was split so that tasks were split equally between owners, and the final report was split 4 ways. This equates to 122 hours for Justin Cox, 94 hours for Kyle Quach, 74 hours for Leila De Belen and 62 hours for Bryan Orozco. This split is uneven because the behavior analysis and Phase 1 are mostly Justin Cox's. However, during the first spring sprint planning we will discuss this split once we have a finalized velocity from this fall.

Our plan is based on the following assumptions. The group already has access to SonarX’s Console and schema files. All four team members must have functioning Snowflake authentication credentials by the beginning of the spring. If this is not the case, Phase 1 will slip by the same amount, and validation (1.4) will be reduced to fewer wallets before any later phase is cut. Our mentor at SonarX and SonarX's data owner stay available in the SonarX Slack channel. The data covers the last 12 months of Polygon data, as agreed at kickoff. We determined this fall both the FastAPI (used for the dashboard) and SQLite (used for storing the results) that will be utilized. Thus, Phase 4 may begin on the existing pages within the prototype. Mapping proxy wallets to their owners' wallets and real time data are SonarX's second phase and are outside the objectives in §2, so they are not scheduled here.

### 6.1 Conclusion

Our proposal aimed to address two questions that SonarX's clients have regarding Polymarket: exactly what profit or loss each wallet has made or lost and what the top performing users perform that the rest do not. For the fall we have converted these questions into three specifications that have specific enough requirements to test as well as a design for the data model, data flow and pipeline, architecture and both dashboard pages. A prototype exists that executes all steps from trades to the two dashboard pages. Currently these components are not running on SonarX data, however, the extraction queries, the PNL implementation verified using a hand solved example, the behavior metrics, the rankings, the storage for the results, and the entire pipeline exist as do the pages to address these questions in milliseconds using our example data and currently there are 276 passing tests.

Throughout this class the most important takeaways have been about whether the data can be trusted. Profit and loss may appear to be straightforward calculations, however, how two instruments align depends on the specified cost basis, use of exact decimals, and how incomplete positions are handled. Additionally, the context next to the top 100 wallets is important before this comparison is useful to a client. For this reason, before any observation or ranking is presented to a client, we first ensure that our PNL aligns using two separate tools and map SonarX's existing tables.

For CPSC 491, we will execute the pipeline using one year of SonarX data on Polygon, verify the pipeline using at least 25 wallets, rank the users and identify factors that contribute to their performance, and present the dashboard to SonarX for feedback. If this is achieved, SonarX will have a system to determine the profit and loss on Polymarket where all values can be linked back to the trades underlying that value.

## 7. AI Usage

> Per the course AI policy (see the syllabus, Use of AI Tools), disclose the
> AI tools used in preparing this proposal and the prototype: which tools,
> for what tasks (e.g., code generation, test writing, debugging,
> diagramming), and approximately what fraction of each artifact was
> AI-assisted.
>
> Reminder: the prose of this proposal must be your own writing. You remain
> fully responsible for the correctness of all AI-assisted work, including
> the prototype code.

The team used Claude (Anthropic), through Claude Code and the Claude app. The course first required the proposal's prose to be our own writing; in early November 2026 our instructor allowed assistants to help write it as well, provided the use is disclosed here, and `docs/development-plan.md` §3 records the conditions we follow. Every commit an assistant helped write carries an `Assisted-by: Claude` trailer, as `docs/git-workflow.md` asks, so the fractions below are measured from the repository: the share of each artifact's current lines whose latest change came from an AI assisted commit, as of November 7, 2026 for the documents and December 20, 2026 for the prototype code. The measure overstates AI use where an assistant only touched a line, for example to add a citation tag, so each author reviews the row for their own work. The final row represents updates made for the Final using feedback from the Preview. This entry is explained rather than quantified.

| Artifact | Written by | AI assisted share | What the assistant did |
|---|---|---|---|
| Proposal §0 and §1 | Leila De Belen, Justin Cox, Bryan Orozco | about 15% of the Preview §1, none of §0; the Final §1 is in the last row | Formatting in Justin's update to the introduction and problem statements |
| Proposal §2 | Bryan Orozco, from the goals and objectives the team locked on October 11 | most lines | Drafted the text from the locked goals and added the issue citation tags |
| Proposal §3 | Leila De Belen | none in the Final text | Claude drafted a first version for the Preview. For the Final, Leila rewrote all four approaches in her own words; Claude only gave feedback on facts and grammar |
| Proposal §4 dashboard paragraphs and `docs/specs/dashboard.md` prose | Leila De Belen | none in the Final text | Leila rewrote the FastAPI subsection, the Goal 3 work item paragraphs and the dashboard specification's explanatory paragraphs in her own words. Claude gave feedback on facts and grammar, added the existing citation links and showed where each paragraph goes; the code it describes was written with Claude in PRs #187 to #199 |
| Proposal §4 paragraphs and §5 to §7 | Bryan Orozco | most lines | Drafted the environment, work item and outcome paragraphs, the timeline and this section, which Bryan edited |
| `docs/specs/pnl-calculation.md` | Bryan Orozco | all | Drafted the specification and its worked example |
| `docs/specs/trader-ranking.md` | Justin Cox | tables and requirements only | Drafted the first version (PR #75). Justin rewrote all the prose for the Final (PR #210); Claude proofread it |
| `docs/specs/data-sources.md` | Justin Cox | tables and requirements only | Drafted the first version (commit ce06df5). Justin rewrote most of the prose for the Final (PR #215); Claude proofread it |
| `docs/specs/dashboard-questions.md` | Leila De Belen | part | Helped draft the questions clients would have about the website; Leila reworded the final questions we asked Erel Saul, and rewrote the document's explanatory paragraphs in her own words for the Final |
| `docs/design/architecture.md`, `implementation.md` | Kyle Quach | first drafts | Drafted the first version of `implementation.md` and the diagrams |
| `docs/design/pnl-pipeline.md` | Justin Cox | tables, diagram and one sentence in §5 | Drafted the first version and the diagram (PR #151). Justin wrote the figure paragraph and rewrote the rest of the prose for the Final (PR #208); Claude proofread it |
| `docs/design/data-model.md` | Justin Cox | tables and diagram only | Drafted the first version and the diagram (PR #136). Justin rewrote all the prose for the Final (PR #209); Claude proofread it |
| `docs/design/data-flow.md` | Bryan Orozco | all | Drafted the document and both data flow diagrams |
| `docs/design/dashboard-flow.md` | Leila De Belen | the figure only | Helped draft the original document and fix its image. Leila rewrote the text in her own words for the Final; Claude only checked it against the code and for consistency with its copy in §4 |
| `prototype/` settings, Snowflake client, smoke query, positions, resolutions, records, pipeline run, and their tests | Bryan Orozco | all (1,588 of 1,594 lines) | Wrote the code and tests |
| `prototype/` realized and unrealized PNL, wallet totals, trading metrics, entry price and categories, demo dataset generator, and their tests | Justin Cox | all (1,820 lines) | Wrote the code and tests |
| `prototype/` extract queries, SQLite storage and repositories, rankings, precompute, results API, and their tests | Kyle Quach | about 13% (266 of 2,121 lines) | Helped write the lines in its assisted commits |
| `prototype/` dashboard pages and templates, wallet behavior and positions, demo data, and their tests | Leila De Belen | all (2,013 lines) | Wrote the code and tests |
| `scripts/inline_docs.py` | Bryan Orozco | all | Wrote the script that copies the documents into §4 |
| Changes for the Final (Dec 20, 2026): §1, §4 Testing and results, §5.1, §6.1, §8, and the updates to the design documents and diagrams | Bryan Orozco, with Claude | most lines | Rewrote the introduction from the Preview feedback, cleared the pending and stale text in the design documents, ran the tests and measurements and drafted the Testing and results text from their output, and drafted the user guide, the conclusion and the added references |

We verified AI assisted work in four ways. Every change landed through a pull request approved by a teammate who did not write it, with continuous integration green. The prototype's tests check each requirement against the worked example in the PNL specification, whose expected results were computed by hand. The repository harness checks every cited issue, link and document against the repository. The metrics will also be checked by hand for three wallets by a teammate who did not write the code. All values in the Testing and results section (§4) come from the command referenced in that section. This command may be rerun by anyone. Additionally, all references added to §8 for the Final were compared to an online copy of the source.

## 8. References

[1] Polymarket. What is Polymarket. Polymarket Help Center. https://help.polymarket.com/en/articles/13364060-what-is-polymarket (accessed Oct. 4, 2026).

[2] Polygon. WTF is Polygon? Polygon Blog, Apr. 4, 2024. https://polygon.technology/blog/wtf-is-polygon (accessed Oct. 24, 2026).

[3] Polymarket. Polymarket 101. Polymarket Documentation. https://docs.polymarket.com/polymarket-101 (accessed Oct. 4, 2026).

[4] Polymarket Analytics. Polymarket Analytics: Prediction Market Data, Analytics and Trader Leaderboard. https://polymarketanalytics.com/ (accessed Oct. 4, 2026).

[5] Predicts.guru. https://www.predicts.guru/ (accessed Oct. 4, 2026).

[6] Polycopy. Polycopy: The Home for Copy Trading on Polymarket. https://polycopy.app/ (accessed Oct. 24, 2026).

[7] PolyTrack. PolyTrack: #1 Polymarket Whale Tracker and Copy Trading Platform. https://polytrackhq.app/ (accessed Oct. 24, 2026).

[8] J. Wolfers and E. Zitzewitz. Prediction markets. Journal of Economic Perspectives, vol. 18, no. 2, pp. 107 to 126, 2004. doi:10.1257/0895330041371321.

[9] C. F. Manski. Interpreting the predictions of prediction markets. Economics Letters, vol. 91, no. 3, pp. 425 to 429, Jun. 2006.

[10] Internal Revenue Service. Publication 550, Investment Income and Expenses, chapter 4, Basis of Investment Property. https://www.irs.gov/publications/p550 (accessed Dec. 20, 2026).

[11] D. Goldberg. What every computer scientist should know about floating point arithmetic. ACM Computing Surveys, vol. 23, no. 1, pp. 5 to 48, Mar. 1991.

[12] Python Software Foundation. decimal: Decimal fixed point and floating point arithmetic. Python 3.12 documentation. https://docs.python.org/3.12/library/decimal.html (accessed Dec. 20, 2026).
