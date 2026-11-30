# Prototype

> Epic: #24 · Stories: #25 · Feature: #84 · Task: #62

Proof of concept for SNX-1: Polymarket PNL per proxy wallet from SonarX's Polygon data. The stack is recorded in `CLAUDE.md` (#52): Python 3.12 running outside Snowflake, with `snowflake-connector-python` for reads, exact decimals for money, and `pytest` on fixtures. The layout follows `docs/design/implementation.md`.

```text
prototype/
├── .env.example        blank list of the Snowflake variables (copy to .env)
├── requirements.txt    pinned dependencies
├── pytest.ini          puts src/ on the import path for tests
├── src/
    ├── main.py         FastAPI application entry point
│   ├── config/         settings.py: reads and validates SNOWFLAKE_ variables
│   ├── database/       Snowflake connection and repository functions
│   ├── services/       positions, PNL, rankings and precomputation
│   ├── app/
│   │   └── routes/     API endpoints for rankings and wallets
│   ├── database/       snowflake_client.py: the only code that talks to Snowflake
│   ├── services/       positions, PNL and ranking (no Snowflake imports)
│   └── app/            smoke_query.py and leaderboard.py: command line and web entry points
└── tests/
    ├── unit/           run anywhere, no credentials
    ├── integration/    live Snowflake tests, skipped unless credentials are set
    └── fixtures/       synthetic data, such as the specs' worked examples
```

## How to run

Prerequisites: Python 3.12 and the Snowflake credentials SonarX shares through the Slack channel. Never commit them.

```bash
cd prototype
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
# fill in .env, then:
python src/app/smoke_query.py      # prints the row count and where the session landed
```

Without a complete `.env` the smoke run stops with exit code 2 and names the missing variables. It never prints the password.

## How to start the API

The prototype also provides a FastAPI application for retrieving precomputed wallet rankings and summaries.

From the `prototype/` directory, start the development server:

```bash
python -m uvicorn main:app --app-dir src --reload
```

The API will be available at:

```text
http://127.0.0.1:8000
```

The `--reload` option automatically restarts the server when source files change.

### API documentation

Open the interactive FastAPI documentation in your browser:

```text
http://127.0.0.1:8000/docs
```

You can use this page to view and test the available endpoints.

### Available API endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/` | Check whether the API is running |
| GET | `/health` | API health check |
| GET | `/rankings/pnl` | Retrieve the precomputed PNL leaderboard |
| GET | `/rankings/roi` | Retrieve the precomputed ROI leaderboard |
| GET | `/wallets/{wallet_address}` | Retrieve an individual wallet summary |

### API behavior

- PNL rankings are ordered by total PNL.
- ROI rankings apply the configured minimum activity thresholds before ranking wallets.
- Both leaderboards retrieve precomputed results from Snowflake.
- Wallet summary endpoints retrieve stored aggregate statistics.
- API requests do not recalculate PNL or ROI.

Actual leaderboard results require valid Snowflake credentials and a published snapshot containing both PNL and ROI rankings.

### Stopping the API

To stop the development server, press `Ctrl + C` in the terminal running Uvicorn.

### Run the leaderboard page

```bash
cd prototype
python src/app/leaderboard.py          # synthetic demo dataset (#196); open http://127.0.0.1:8000/leaderboard
python src/app/leaderboard.py --spec   # the ranking spec's five example wallets instead
```

By default the pages run on the synthetic demo dataset in
`tests/fixtures/demo_dataset.json` (#196): 151 made up wallets and about
6,600 trades, with the pipeline run once per window (7d, 30d, 90d, all time)
when the server starts, so every window has results. Every figure is
invented, not SonarX data. With the dataset, the ROI ranking is empty for 7,
30 and 90 days, because no wallet reaches the specification's thresholds
(10 markets, 30 trades, 1,000 USD) in that time.

With `--spec`, the page shows the five demo wallets from the ranking spec's
worked example, not SonarX data. `?sort=total_pnl` (the default) shows the PNL ranking and
`?sort=roi` shows the ROI ranking. `?window=` picks the time window: `7d`,
`30d`, `90d` or `all` (the default), the windows the approved question list
settled (#127). The demo has results for all-time only, so the other windows
say they have not been computed yet. It needs no Snowflake credentials.

Every column heading sorts the table (`?sort=` total_pnl, roi, realized_pnl,
unrealized_pnl, win_rate or wallet), `?min_trades=N` keeps only wallets with at
least N trades in the window, and clicking a wallet opens its lookup page at
`/wallet/<address>` with its stored figures (#35). In the demo only wallet W
has a win rate, the 50% from the ranking spec's worked example.

The search box on either page opens a wallet's lookup page, which lists its
open positions (mark price, unrealized PNL) and closed positions (realized
PNL) separately (#128). An address that is not `0x` and 40 hexadecimal
characters, or is not in the stored results, shows a message and keeps you on
the page. The demo wallets have made up addresses: V is `0x111…1`, W `0x222…2`,
X `0x333…3`, Y `0x444…4` and Z `0x555…5` (40 digits each). Only W has stored
positions, A and B from the position spec's worked example. The wallet page also shows the
wallet's trading behavior: win rate, average entry price, holding period,
open and incomplete position counts and the market categories it traded
(#129). W's values are the ranking spec's "Metrics for wallet W"; a dash means
there is nothing to compute, never zero. The page
is a FastAPI router (`create_router` in `src/app/leaderboard.py`), so the
results API app (#130) can include it next to its JSON endpoints.

## Run the pipeline end to end

```bash
cd prototype
python src/app/run_pipeline.py                      # the spec's worked example, M1 unresolved
python src/app/run_pipeline.py --case m1_resolved   # same wallet after M1 resolves
python src/app/run_pipeline.py --live --as-of 2026-11-28T00:00:00+00:00 --latest-price TOKEN=0.55
```

It runs every step in order (positions, statuses, realized and unrealized PNL,
both rankings) and prints the PNL and ROI leaderboards with the as of time,
thresholds and N it used. The worked example needs no `.env`. `--live` reads
from Snowflake and needs a `--latest-price` for every open position's token,
because no latest price source is chosen yet (Q3 in #107).

## How to test

Run all tests from the `prototype/` directory:

```bash
python -m pytest -q
```

To run only unit tests:

```bash
python -m pytest tests/unit -v
```

CI runs the same full test command on every pull request (job **Prototype build & tests**). Unit tests use fakes and fixtures, so they need no credentials. API tests also mock database connections, allowing endpoints to be tested without connecting to Snowflake.

The live smoke test in `tests/integration/` is skipped unless every `SNOWFLAKE_` variable is set.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `Missing Snowflake settings: ...` | Copy `.env.example` to `.env` in `prototype/` and fill in the named variables |
| `ModuleNotFoundError: config` when running a test file directly | Run `python -m pytest` from `prototype/`, which reads `pytest.ini` |
| Authentication or permission errors | Check the values with SonarX in Slack; do not paste credentials into an issue, a PR or a prompt |
| API returns HTTP 500 | Check that the `.env` file contains all required Snowflake credentials and that Snowflake is accessible |
| `ModuleNotFoundError: uvicorn` | Run `pip install -r requirements.txt` |
| API server address already in use | Stop the other server or use a different port with `--port` |

## Status

| Sprint | Increment |
|---|---|
| Sprint 3 | v0 skeleton: settings from environment variables, Snowflake client, smoke query, tests without credentials (#62) |
| Sprint 3 | Position builder: trades grouped into positions with FIFO lots, chain order, incomplete flag, FR-1 to FR-5 tested on the spec's worked example (#108) |
| Sprint 3 | Resolution matching: each position open or closed as of T, with its market's resolution and payouts attached, FR-8 to FR-10 (#109) |