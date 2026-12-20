Epic: #24, #29, #33 · Stories: #25, #26 · Task: #61

# Prototype Structure, Setup, and Implementation Plan

## 1. Purpose

Our first working PNL system is found in the `prototype/` folder. This allowed us to create a small system that we could test. We were able to confirm our stack, connect to Snowflake, and show the overall process from start to finish prior to the full implementation in CPSC 491.

**Stack (decided).** The selection of our stack was completed November 5, 2026 in [Issue #52](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/52). The pipeline uses Python 3.12 outside of Snowflake using the snowflake-connector-python to read from Snowflake. The storage for the results was selected on November 28, 2026 (SQLite, #177) and the stack for the dashboard on November 29, 2026 (FastAPI and using Jinja templates). This document originally was created while Issue #52 was open. Currently this document details the implementation and order used in our system.

## 2. Directory Structure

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

### Directory responsibilities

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

## 3. Configuration and Secret Management

### Security requirement

**Snowflake passwords are always supplied through environment variables. They are never hardcoded, committed to the repository, or included in logs, screenshots, error messages or documentation.**

The prototype fails safely when required configuration is missing instead of falling back to credentials in source code, and the unit tests in `tests/unit/test_settings.py` check that the password is never printed.

### Environment variables

| Variable | Purpose |
|---|---|
| `SNOWFLAKE_ACCOUNT` | Snowflake account identifier |
| `SNOWFLAKE_USER` | Snowflake username |
| `SNOWFLAKE_PASSWORD` | Snowflake password |
| `SNOWFLAKE_WAREHOUSE` | Warehouse used for queries |
| `SNOWFLAKE_DATABASE` | Database that holds SonarX's Polymarket tables |
| `SNOWFLAKE_SCHEMA` | Schema that holds those tables |
| `SNOWFLAKE_ROLE` | Role used by the connection, if required |

### Local setup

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

### Git protections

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

## 4. How to Run the Prototype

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

## 5. Implementation Order

We built the prototype incrementally and validated each stage before moving on.

### Phase 1: Resolve the stack decision (done Nov 5, 2026)

- Resolved [Issue #52](https://github.com/Bryancostco/CPSC490-G04-EpicEngineers/issues/52) and recorded the stack in `CLAUDE.md` and proposal §4.

**Exit criterion met:** the team agreed on the stack and documented a reproducible environment.

### Phase 2: Establish the project foundation (done, #62)

- Created the prototype directory, `requirements.txt`, `.env.example` and the settings loader.
- Added a minimal entry point and the pytest setup.

**Exit criterion met:** a member can install dependencies, validate configuration and run the tests without exposing secrets.

### Phase 3: Implement Snowflake connectivity (done, #62)

- Wrote one reusable connection module that reads its settings from environment variables.
- Added safe error handling for missing settings and tests with mocked connections.
- Added the optional live smoke test.

**Exit criterion met:** the connection is tested on its own, and no credentials appear in code or logs.

### Phase 4: Build the core data workflow (done, #108 to #111, #116 to #119, #179, #181)

- Wrote the extract queries and the conversion from rows to records.
- Built positions and FIFO lots, resolution matching, realized and unrealized PNL, both rankings and the behavior metrics, each tested on the worked example.
- Added the synthetic demo dataset (#196) and stored each run in SQLite (#177).

**Exit criterion met:** the workflow returns the hand computed results and has repeatable tests.

### Phase 5: Build the application interface (done, #126, #128, #129, #130)

- Built the leaderboard and wallet lookup pages and the results API on the stored results.
- Added address validation and messages for empty windows and unknown wallets.

**Exit criterion met:** a member can demonstrate the workflow from trades to the leaderboard.

### Phase 6: Validate and document (CPSC 491)

- Run the extract on SonarX's real tables once the columns are mapped (Objective 1.1).
- Compare our PNL for at least 25 wallets with Predicts.guru and Polymarket Analytics (Objective 1.4).
- Measure page load times on the full data (Objective 3.4) and record the limitations that remain.

**Exit criterion:** another member can configure, run, test and demonstrate the prototype from the README alone, on SonarX data.

## 6. Development Principles

- **Security first:** credentials come only from environment variables or a secret manager.
- **Incremental delivery:** one layer at a time, each with its tests, rather than the whole application at once.
- **Separation of concerns:** configuration, data access, business rules and presentation are tested independently.
- **Reproducibility:** exact, pinned versions and verified commands.
- **Minimal scope:** only what the specifications require.
- **Safe database access:** read only queries against SonarX's data.
- **Document decisions:** every stack decision is recorded in `CLAUDE.md`, proposal §4 and the architecture design.

## 7. Open Dependencies and Completion Criteria

Our stack is no longer a limiting factor. What is still open relates to SonarX’s data and not our implementations:

- Which SonarX tables and columns hold each field our specifications need (`docs/specs/data-sources.md`, #25).
- Where the latest price of an open position comes from (Q3 in #107).
- Hosting and a refresh schedule for the dashboard, if SonarX wants it deployed.

Our prototype could be presented when the overall process was completed from start to finish, the tests were complete and a teammate could replicate the setup without any steps lacking documentation. By November 29, 2026 these were all true using the demo data.

## 8. Implementation Diagram

```mermaid
%% High level module diagram of the prototype
flowchart TD
    User["User"]

    subgraph App["Polymarket PNL prototype"]
        UI["Application interface<br/>pages, API, command line"]
        Services["Services<br/>positions, PNL, rankings"]
        DB["Database access<br/>Snowflake and SQLite"]
        Config["Configuration"]

        UI --> Services
        Services --> DB
        Config -. "Provides environment variables" .-> UI
        Config -. "Provides connection settings" .-> DB
    end

    Snowflake[("Snowflake database")]

    User --> UI
    DB --> Snowflake

    subgraph Tests["Testing"]
        UnitTests["Unit tests"]
        IntegrationTests["Integration tests"]
        Fixtures["Test fixtures<br/>tests/fixtures/"]
    end

    UnitTests -. "Tests modules" .-> Services
    UnitTests -. "Tests modules" .-> Config
    IntegrationTests -. "Tests connectivity and queries" .-> DB
    Fixtures -. "Provides synthetic data" .-> UnitTests
    Fixtures -. "Provides synthetic data" .-> IntegrationTests

    classDef external fill:#e8f3ff,stroke:#3478b8,color:#111827
    classDef module fill:#f0fdf4,stroke:#32945b,color:#111827
    classDef testing fill:#fff7ed,stroke:#c47a25,color:#111827

    class User,Snowflake external
    class UI,Services,DB,Config module
    class UnitTests,IntegrationTests,Fixtures testing
```
