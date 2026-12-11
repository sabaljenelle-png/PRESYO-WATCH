# PresyoWatch: Render + Supabase

PostgreSQL support and local-data migration are complete. Render deployment has not been performed.

The private presyowatch schema uses TLS certificate verification. No Supabase publishable or secret API key is required. DATABASE_URL selects PostgreSQL; blank selects local SQLite.

Migrated: 20 markets, 20 commodities, 60 accounts, 1,641 observations, 140 alerts, 1,653 audit records and 22 pipeline runs. Every value, including password hashes, was compared. The local database and an ignored backup are preserved.

## Render

Push this folder to GitHub, excluding .env, .venv and database files. Use render.yaml as a Blueprint, or create a Python web service:

- Build: `pip install -r requirements-lock.txt`
- Start: `python app.py`
- Health: `/api/health`
- Free instance; records persist in Supabase.

Set environment variables:

```dotenv
PYTHON_VERSION=3.14.7
HOST=0.0.0.0
APP_ENV=production
TRUST_PROXY=1
COOKIE_SECURE=1
PGSSLROOTCERT=certs/supabase-ca.crt
SECRET_KEY=GENERATE_A_RANDOM_SECRET_AT_LEAST_32_CHARACTERS
DATABASE_URL=PASTE_YOUR_SAVED_SUPABASE_CONNECTION_STRING
```

Render supplies PORT. No Xendit keys or public/app origin variables are needed.

The database is already migrated. Do not seed or import during every deployment. For a separate empty project, use `python -m scripts.migrate` and then `python -m scripts.import_local` with IMPORT_CONFIRM=EMPTY_PRESYOWATCH_DATABASE. Import refuses nonempty destinations and commits atomically.

## Verification

24 local tests passed, plus one PostgreSQL integration test using an isolated temporary schema. Coverage includes permissions, publication, duplicates, import rollback, filters and exports.

After deployment, verify /api/health, each role, encoding, publication and CSV export over HTTPS. Record the actual live URL afterward.

Python version configuration: https://render.com/docs/python-version

## Live updates

The public board, encoding desk and import history check for authorized changes every three seconds while visible. Changed data refreshes without reloading the page. Public visitors track published prices only; administrators track their permitted market. Filters, selected files and unfinished editors are retained. Hidden tabs pause checks and retry when visible or back online. This uses backend polling over the existing verified PostgreSQL connection, not Supabase Realtime subscriptions; no additional keys or dashboard switches are needed.
