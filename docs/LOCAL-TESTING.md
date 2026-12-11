# Run and demonstrate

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

## Demo walkthrough

1. Open the public board. Choose a Monday and commodity; inspect min/average/max, matched-market change and trend.
2. Sign in as market_admin01@example.test. Its assigned market is Sample Market 01. Encode a new draft for an unoccupied market/commodity/week combination.
3. Try a value above the configured study ceiling: it must fail without saving. Other markets are forbidden for that account.
4. Sign in as monitor01@example.test. Publish the draft, inspect the public board and alerts. Retract before editing or deleting.
5. Visit Import pipeline and upload data/raw/prices.csv after seed. Inspect the six stage counts/timings. Re-importing the same keys fails atomically; it does not overwrite observations.
6. Monitor can change configured study ceilings and alert thresholds. Historical snapshots remain unchanged.
7. Load an indicative reference exchange rate (internet needed). These references never alter stored PHP prices.

## Accounts

Password `StudyOnly!2026`. Twenty users per role; email role01@example.test through role20@example.test. These are fictional test identities, not group members.

Use a new private browser window to test another role without sharing a session. Test databases are isolated from normal app data. Save screenshots only from fictional data.
