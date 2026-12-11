# Price observation processing pipeline

Both the CLI and staff Import pipeline page call `pipeline.run.run_pipeline`. It processes observations in Python; browser JavaScript only submits and displays results.

```mermaid
flowchart LR
 A[Acquire CSV or list: 1–500 rows] --> V[Validate every row]
 V --> C[Clean: remove exact repeated keys]
 C --> P[Process: previous-week changes and hierarchy count]
 P --> S[Store: one atomic draft transaction]
 S --> R[Serve: counts and review notice]
```

| Stage | Implemented responsibility | Failure behavior |
|---|---|---|
| Acquire | CSV header parsing or list, bounded number of rows | Empty, malformed or oversized input stops the run |
| Validate | Decimal cents, Monday, units, configured ceiling, actor role and market | Any invalid row stops all storage; rejected details recorded |
| Clean | Remove repeated market/commodity/week keys within the batch | Logs removed duplicate count; existing database keys remain conflicts |
| Process | Compare previous published week, recursively count market → commodity → rows | Missing previous observations have no false increase |
| Store | One transaction writes drafts with ceiling snapshot and audit | A late uniqueness conflict rolls back all rows |
| Serve | Return stage result counts and monitor review instructions | Drafts are never automatically published |

`Stage` is an abstract base class. Each subclass overrides `execute` (polymorphism), inherits protected `_name`, and uses the base private `__runs` execution counter through a read-only property. Recursion in `hierarchy_count` handles nested market/commodity groups; its base case is a list and invalid leaves raise a validation error.

Every run persists actor, timestamp, success/failure, rejected details and per-stage records in/out and milliseconds. A failed run contains the stages reached through the failure, not fictitious success entries for stages never executed. Logs are visible to their owner and monitors. At most 500 rows per run; request body bounded at 512 KB.

Run from project root:

```powershell
.\.venv\Scripts\python.exe -m scripts.seed
.\.venv\Scripts\python.exe -m pipeline.run data/raw/prices.csv
```

The seed writes a fresh sample file for an older unoccupied week. First import succeeds; repeated import conflicts without overwriting observations. Use another valid unoccupied combination to demonstrate another success. Normal app and CLI share `DATABASE_FILE` and `.env`. CLI exits nonzero on a failed pipeline.
