# Prototype

> Epic: #24 · Stories: #25 · Feature: #84 · Task: #62

Proof of concept for SNX-1: Polymarket PNL per proxy wallet from SonarX's
Polygon data. The stack is recorded in `CLAUDE.md` (#52): Python 3.12 running
outside Snowflake, with `snowflake-connector-python` for reads, exact
decimals for money, and `pytest` on fixtures. The layout follows
`docs/design/implementation.md`.

```text
prototype/
├── .env.example        blank list of the Snowflake variables (copy to .env)
├── requirements.txt    pinned dependencies
├── pytest.ini          puts src/ on the import path for tests
├── src/
│   ├── config/         settings.py: reads and validates SNOWFLAKE_ variables
│   ├── database/       snowflake_client.py: the only code that talks to Snowflake
│   ├── services/       positions, PNL and ranking (no Snowflake imports)
│   └── app/            smoke_query.py and leaderboard.py: command line and web entry points
└── tests/
    ├── unit/           run anywhere, no credentials
    ├── integration/    live Snowflake tests, skipped unless credentials are set
    └── fixtures/       synthetic data, such as the specs' worked examples
```

## How to run

Prerequisites: Python 3.12 and the Snowflake credentials SonarX shares
through the Slack channel. Never commit them.

```bash
cd prototype
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
# fill in .env, then:
python src/app/smoke_query.py      # prints the row count and where the session landed
```

Without a complete `.env` the smoke run stops with exit code 2 and names the
missing variables. It never prints the password.

### Run the leaderboard page

```bash
cd prototype
python src/app/leaderboard.py      # then open http://127.0.0.1:8000/leaderboard
```

The page shows the five demo wallets from the ranking spec's worked example,
not SonarX data. `?sort=total_pnl` (the default) shows the PNL ranking and
`?sort=roi` shows the ROI ranking. It needs no Snowflake credentials. The page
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

```bash
cd prototype
python -m pytest -q
```

CI runs the same command on every pull request (job **Prototype build &
tests**). Unit tests use fakes and fixtures, so they need no credentials. The
live smoke test in `tests/integration/` is skipped unless every `SNOWFLAKE_`
variable is set.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `Missing Snowflake settings: ...` | Copy `.env.example` to `.env` in `prototype/` and fill in the named variables |
| `ModuleNotFoundError: config` when running a test file directly | Run `python -m pytest` from `prototype/`, which reads `pytest.ini` |
| Authentication or permission errors | Check the values with SonarX in Slack; do not paste credentials into an issue, a PR or a prompt |

## Status

| Sprint | Increment |
|---|---|
| Sprint 3 | v0 skeleton: settings from environment variables, Snowflake client, smoke query, tests without credentials (#62) |
| Sprint 3 | Position builder: trades grouped into positions with FIFO lots, chain order, incomplete flag, FR-1 to FR-5 tested on the spec's worked example (#108) |
| Sprint 3 | Resolution matching: each position open or closed as of T, with its market's resolution and payouts attached, FR-8 to FR-10 (#109) |
