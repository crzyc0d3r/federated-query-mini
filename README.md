# federated-query-mini

A tiny federated query engine: one logical query answered across **three
heterogeneous sources** — a SQLite database, a CSV file, and a JSON document —
with **predicate and projection pushdown** into each source.

## Why

Real organizations rarely keep their data in one place: the CRM is an API, the
warehouse exports CSVs, the product catalog is a document store. The naive way
to query across them is to dump every table into memory and join — which ships
far more rows than needed. A federated engine instead keeps a *logical* plan
separate from the *physical* work, and pushes filters and column projections
down to whichever source can execute them natively:

- **SQLite** receives a real `SELECT ... WHERE ...` statement, so filtering
  happens inside the database (full pushdown).
- **CSV** gets projection pushed into the parser (`usecols`) and predicates
  applied in the adapter, before rows reach the engine.
- **JSON** applies predicates and projection in the adapter.

Joins, aggregation, sorting, and limits happen in the engine (pandas). Every
execution returns an `EXPLAIN` trace showing what each source actually did,
and the demo quantifies how many fewer rows pushdown ships across the wire.

This is the same architectural idea behind production federated engines such
as [Trino](https://github.com/trinodb/trino) and
[MindsDB](https://github.com/mindsdb/mindsdb), reduced to a couple hundred
lines so the mechanics are easy to read.

## Code map

| Path | What it does |
|---|---|
| `federated/query.py` | Logical plan nodes (`Scan`, `Join`, `Aggregate`, `Sort`, `Limit`), the `F` predicate, and the fluent `Q` builder |
| `federated/sources.py` | Source adapters: `SQLiteSource` (compiles predicates to SQL), `CSVSource` (`usecols` + adapter-side filters), `JSONSource` |
| `federated/engine.py` | `FederatedEngine`: walks the plan, dispatches scans (pushdown on/off), joins and aggregates in pandas, records the EXPLAIN trace |
| `make_data.py` | Generates the three sample sources under `data/` |
| `demo.py` | Two cross-source queries + a pushdown vs. no-pushdown comparison |

## How it fits together

```mermaid
flowchart LR
    subgraph Logical
        P["Q plan<br/>scan → join → groupby → sort → limit"]
    end
    subgraph Engine
        E[FederatedEngine]
        X[EXPLAIN trace]
    end
    subgraph Sources
        S1["SQLiteSource<br/>(SQL pushdown)"]
        S2["CSVSource<br/>(usecols + adapter filters)"]
        S3["JSONSource<br/>(adapter filters)"]
    end
    P --> E
    E -->|"scan(accounts)"| S1
    E -->|"scan(orders)"| S2
    E -->|"scan(products)"| S3
    S1 --> E
    S2 --> E
    S3 --> E
    E --> X
    E --> R[Result DataFrame]
```

## Run it

```bash
pip install -r requirements.txt
python demo.py          # generates data/ on first run, then executes queries
```

Expected output: an EXPLAIN trace per query (showing the exact SQL pushed to
SQLite and the adapter work for CSV/JSON), the result tables, and a final
comparison like:

```
Q1: pushdown=  252 rows   no-pushdown=  412 rows   (39% fewer rows moved)
```

You can also regenerate the sample data with `python make_data.py`.
