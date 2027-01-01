# Offline boundaries

```mermaid
flowchart LR
  A[Generic JSON] --> D[Validate local joins]
  B[Griffin extract] --> D
  C[Starling settled feed] --> D
  D --> E[Observation prefixes]
  E --> F[Resource handler]
  E --> G[Read-only outbound projection]
  E --> H[UK reconciliation]
  G --> I[Existing evaluator]
  F --> J[Scorer]
  I --> J
  H --> J
  K[Separate author truth] --> J
  J --> L[JSON report]
  H --> M[Static demo snapshots]
```

Each prefix includes only records observed by that simulated second. Occurrence time orders status evidence. The account object holds unmatched cash once. Each instruction carries gross effects, signed errors and concurrent findings. The scorer alone consumes truth. All data stays local.

## UK16 event flow

```mermaid
sequenceDiagram
    participant C as Sponsor cash
    participant R as Reconciler
    participant L as Customer ledger
    C->>R: t1 debit 10000p
    L->>R: t2 debit 10000p
    C-->>R: t3 delivered status
    C->>R: t5 return x4 4000p
    L->>R: t7 posting to x4 3000p
    C->>R: t9 return x6 6000p
    L->>R: t11 posting to x6 7000p
    Note over R: t20 net zero, x4 short 1000p, x6 excess 1000p
```

The clock measures simulated observation delays. Nothing here sends payments or posts corrections.
