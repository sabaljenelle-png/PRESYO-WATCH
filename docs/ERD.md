# Entity relationships

```mermaid
erDiagram
 MARKETS ||--o{ PRICES : observed_at
 COMMODITIES ||--o{ PRICES : describes
 USERS ||--o{ PRICES : encodes
 PRICES ||--o{ ALERTS : triggers
 USERS ||--o{ PIPELINE_RUNS : imports
 USERS ||--o{ AUDIT_LOGS : performs
 MARKETS ||--o{ USERS : assigned
```

Foreign keys are enforced by SQLite. Audit logs retain activity identifiers even when an allowed draft/request deletion removes the business row. See schema.sql for actual columns and constraints.
