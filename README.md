# PresyoWatch

Basic Commodity Price Monitoring and Trend Report

## 1. Project and live URL

**PresyoWatch** — ELEC 4 · CS-18: Basic Commodity Price Monitoring and Trend Report.

Local URL: http://127.0.0.1:5101. Live URL: **pending; deployment deferred**. This is a new separate group. Group identities and repository owner are intentionally pending. No Supabase account is needed for this SQLite version.

## 2. Problem, objectives and users

Consumers and LGU monitors cannot easily compare commodity prices across markets and weeks. The app gives consumers a published price board, market administrators an assigned-market draft desk, and LGU monitors review/publication and configurable study references. Objectives: valid comparable observations, reproducible summaries and reviewable price-increase alerts.

## 3. Features and screenshots

Weekly observation CRUD; Monday/unit/ceiling validation; Decimal-to-integer cents; draft/publication workflow; assigned-market permissions; configured ceiling and alert thresholds; published min/average/max; matched-market week change; native Python SVG trends; alerts; six-stage CSV pipeline; CSV export and exchange reference.

![Desktop](docs/evidence/after-desktop.png)

[Phone](docs/evidence/after-phone.png) · [Architecture](docs/architecture.html) · [Before & after](docs/compare.html). Screenshots show fictional seeded data. Open HTML pages through the running app for their relative assets.

## 4. Tech stack and installed modules

Python 3.11+; Flask/Jinja, Werkzeug password hashing, sqlite3, csv, statistics, Decimal, abc, logging-style measured reports, unittest/mock; Requests for external HTTP, python-dotenv, Waitress. All server logic, data processing, chart computation and tests are Python. requirements.txt defines compatible dependencies; requirements-lock.txt records the tested environment. Browser JavaScript handles interaction only.

Fonts: bundled DM Sans, OFL license included beside the font. Interface illustrations use CSS; no paid media dependencies.

## 5. System architecture

```mermaid
flowchart LR
 B[Browser HTML/CSS] -->|Forms / own REST API| F[Flask routes]
 F --> V[Python domain + repository]
 F --> P[Python six-stage pipeline]
 P --> V
 V --> D[(SQLite)]
 F --> C[Python SVG chart]
 F -->|Indicative PHP reference| E[Frankfurter v2]
```

App route `/architecture` and [docs/architecture.html](docs/architecture.html) describe all layers, authentication boundaries, connectors, two runtime flows and planned deployment. Both architecture and comparison pages adapt to light/dark system preference. See [schema.sql](docs/schema.sql) and [ERD](docs/ERD.md).

## 6. Processing pipeline

[docs/pipeline.md](docs/pipeline.md) documents Acquire → Validate → Clean → Process → Store → Serve, its Mermaid diagram, inputs, failures, logs and CLI. Base class inheritance and overridden execute methods share a private run counter. A recursive nested grouping count is used in the Process stage. No partial prices persist when validation or any Store transaction fails. The seed contains 20 actual historical pipeline runs and 20 draft observations.

## 7. Course topics map

| Topic | Actual implementation |
|---|---|
| Dictionaries/lists and loops | domain.summarize/trend and seed catalog |
| Functions and exceptions | money_cents/week_start/PriceObservation.validate; ValidationError/CeilingExceeded |
| File I/O | Acquire CSV, scripts.seed sample CSV, CLI JSON and CSV export |
| Modules | observatory, pipeline and scripts packages |
| Classes/inheritance/polymorphism | abstract Stage → six overridden execute implementations |
| Private/protected attributes | Stage.__runs property and _name |
| Recursion and base case | hierarchy_count nested market/commodity groups → list length |
| Database/REST | Repository transactions and Flask API |
| Testing/mocking | unittest and unittest.mock for exchange, stage boundaries and HTTP client |

## 8. REST API

| Method | Path | Access / purpose |
|---|---|---|
| GET | /api/session, /api/catalog | Public session/CSRF and market/commodity references |
| POST | /login, /logout | HTML authentication; public registration consumer only |
| GET | /api/prices | Public published / staff scoped rows; limit=1..250, offset, week, market_id, status |
| POST | /api/prices | Monitor or assigned market admin creates validated draft |
| GET, PUT, DELETE | /api/prices/:id | Authorized detail / editable draft only |
| POST | /api/prices/:id/publish, /api/prices/:id/retract | Monitor only |
| PUT | /api/commodities/:id | Monitor: ceiling in PHP and alert_pct |
| GET | /api/summary?week=YYYY-MM-DD | Published commodity min/mean/max and matched-market change |
| GET | /api/trends/:id | Published weekly commodity trend |
| GET | /api/alerts | Published price-increase review alerts |
| GET | /api/exchange?currency=USD | Frankfurter reference rate (USD/EUR/JPY/SGD) |
| POST | /api/pipeline/import | Staff, JSON rows field CSV string or list |
| GET | /api/pipeline/runs | Own runs, monitor all |
| GET | /export.csv | Public published or staff authorized export |
| GET | /api/health | Database health |


Full contract, status codes, CSRF, access and request examples: [docs/API.md](docs/API.md).

## 9. External APIs and payments

Frankfurter v2: backend GET https://api.frankfurter.dev/v2/rate/PHP/USD (also EUR/JPY/SGD). Six-second timeout, rate and currency validation, one-hour cache, friendly failure and unittest mocks. [Official documentation](https://frankfurter.dev/). Indicative reference only; stored commodity prices and ceilings stay in PHP. The main app works when the network is down.

This study neither charges fees nor sells anything, so no payment gateway is applicable. No unnecessary payment screen is included.

## 10. Installation and local run

```powershell
cd F:\Desktop\activities\cs1_py
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m scripts.seed
.\.venv\Scripts\python.exe app.py
```
Open http://127.0.0.1:5101. Python 3.11+ is required. No activation or PowerShell execution-policy change is needed. Stop with Ctrl+C. Initial dependency installation needs internet.

Tests: `.\.venv\Scripts\python.exe -m unittest discover -s tests -v`.
CSV CLI: `.\.venv\Scripts\python.exe -m pipeline.run data/raw/prices.csv`.
Comparison: `.\.venv\Scripts\python.exe scripts/compare.py`.

[START-HERE.txt](START-HERE.txt) has copyable commands. [docs/LOCAL-TESTING.md](docs/LOCAL-TESTING.md) walks through roles. Shared fictional password: `StudyOnly!2026`. Use `resident01`, `secretary01`, `captain01` @example.test for Node; `monitor01`, `market_admin01`, `consumer01` @example.test for Python. Each role has users 01–20. Never use these shared credentials with real personal data.

## 11. Environment variables

| Variable | Local default / purpose |
|---|---|
| HOST / PORT | 127.0.0.1 / 5101 |
| DATABASE_FILE | data/prices.sqlite; used when DATABASE_URL is blank |
| DATABASE_URL | Supabase PostgreSQL connection string; backend only |
| PGSSLROOTCERT | certs/supabase-ca.crt for verified TLS |
| APP_ENV / TRUST_PROXY | production / 1 on Render |
| SECRET_KEY | generated persistent ignored data/session.key if absent |
| COOKIE_SECURE | 0 local HTTP; 1 only over HTTPS |

Copy `.env.example` to `.env` only when overriding defaults; the app runs locally without that copy. Do not commit `.env` or secrets. Restart after changing configuration.

## 12. Database and sample data

`python -m scripts.seed` creates or preserves 20 accounts per role (60), 20 markets, 20 commodities, 1,600 published observations across four weeks, 20 older drafts through 20 genuine pipeline runs, and more than 20 alert/audit rows on a fresh database. It also writes data/raw/prices.csv for an unoccupied older week. Passwords are scrypt hashes. Seed is repeatable and preserves records; it is not a reset command.

One observation per market/commodity/Monday. Prices use integer cents; configured ceiling is snapshotted at entry. Published observations require retraction before edit/delete. A monitor publishes and manages configured references; assigned market administrators encode only their market; consumers read published data. Week changes use only markets present in both adjacent weeks. Missing prior values produce no false percentage. Sample ceilings are fictional study references, never legal controls. Alerts are review signals.

Data files are ignored by Git. Back up before any manual reset. Reinstalling dependencies does not delete data. See [docs/ERD.md](docs/ERD.md).

## 13. Testing and evidence

`python -m unittest discover -s tests -v`: **23 local tests plus one opt-in PostgreSQL integration test**, standard unittest/unittest.mock. Separate fixture database per test; cover Decimal boundaries, roles/scope, draft CRUD, publication/alerts, price snapshots, six-stage pipeline, atomic conflict rollback, pagination/export, external exchange cache/errors and repeatable seed.

[Native test output](docs/evidence/native-tests.txt) · [Browser checks](docs/evidence/browser-checks.json) · [Baseline contract results](docs/evidence/comparison.json). Browser evidence includes real role actions, 1440 px desktop and 390 px phone layouts, architecture and comparison pages. Comparison baselines intentionally fail their demonstrated contract while final implementations pass. Re-run commands to verify current results; timestamps reflect actual runs.

## 14. Deployment handoff

[docs/DEPLOYMENT-HANDOFF.md](docs/DEPLOYMENT-HANDOFF.md). No deployment was performed. Render configuration and Supabase support are prepared; see the handoff for environment settings. [docs/GITHUB.md](docs/GITHUB.md) provides commands without assuming ownership.

## 15. AI first pass versus engineered

[ai-slop/](ai-slop/) preserves the deliberately limited baseline and [docs/compare.html](docs/compare.html) shows actual same-viewport captures. Baseline created **during this implementation** for reproducible review; it is not a historical student submission or proof of earlier commits. `python scripts/compare.py` compares a cross-week/draft average with the final selected published-week average. The app does not expose baseline executables.

## 16. AI usage disclosure

These source files, tests, interface and draft documentation were produced with Codex assistance. The actual group must read, verify and understand the implementation, revise it as needed, and disclose assistance under instructor policy. No claim is made that group members authored this initial code unaided. Native suites and browser evidence record executed checks; mocked provider tests are distinct from real external or payment verification. Do not fabricate contributor roles or commit history.

## 17. Contributors

**Pending — different group.** The requesting user is not a member. Fill [docs/GROUP-MEMBERS.txt](docs/GROUP-MEMBERS.txt) after the actual group names and GitHub usernames are provided. Record real tasks, commits, pull requests and reviews only after those actions occur. See [presentation outline](docs/PRESENTATION.md) for a rehearsal guide; explain the implementation in your own words.
