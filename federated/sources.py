"""Source adapters.

Each adapter exposes one method:

    scan(table, columns, filters) -> (DataFrame, physical_description)

The `physical_description` string reports what the adapter actually did,
so EXPLAIN output can show which work was pushed down into the source
versus done by the engine.
"""

from __future__ import annotations

import abc
import json
import sqlite3
from pathlib import Path
from typing import List, Optional, Tuple

import pandas as pd

from .query import F, apply_filters

_SQL_OPS = {"==": "=", "!=": "<>", "<": "<", "<=": "<=", ">": ">", ">=": ">="}


class Source(abc.ABC):
    """Base class for all federated sources."""

    @abc.abstractmethod
    def scan(
        self,
        table: str,
        columns: Optional[List[str]],
        filters: List[F],
    ) -> Tuple[pd.DataFrame, str]:
        raise NotImplementedError


class SQLiteSource(Source):
    """A relational source. Projections AND predicates are compiled to SQL,
    so filtering happens inside the database engine (full pushdown)."""

    def __init__(self, db_path: str | Path):
        self.db_path = str(db_path)

    def scan(self, table, columns, filters):
        cols = ", ".join(columns) if columns else "*"
        clauses, params = [], []
        for flt in filters:
            if flt.op == "in":
                marks = ", ".join("?" for _ in flt.value)
                clauses.append(f"{flt.column} IN ({marks})")
                params.extend(list(flt.value))
            else:
                clauses.append(f"{flt.column} {_SQL_OPS[flt.op]} ?")
                params.append(flt.value)
        sql = f"SELECT {cols} FROM {table}"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        with sqlite3.connect(self.db_path) as conn:
            df = pd.read_sql_query(sql, conn, params=params)
        return df, f"SQL pushdown -> {sql} params={params}"


class CSVSource(Source):
    """A file source backed by a directory of CSV files (<table>.csv).

    Projection is pushed into the parser via `usecols`; predicates are
    applied inside the adapter immediately after parsing, before rows
    ever reach the engine.
    """

    def __init__(self, root: str | Path):
        self.root = Path(root)

    def scan(self, table, columns, filters):
        path = self.root / f"{table}.csv"
        needed = None
        if columns is not None:
            needed = sorted(set(columns) | {f.column for f in filters})
        df = pd.read_csv(path, usecols=needed)
        total = len(df)
        df = apply_filters(df, filters)
        if columns is not None:
            df = df[columns]
        desc = (
            f"CSV scan {path.name} usecols={needed or 'ALL'}; "
            f"{len(filters)} predicate(s) applied in adapter, kept {len(df)}/{total} rows"
        )
        return df, desc


class JSONSource(Source):
    """An API-like source backed by JSON documents (<table>.json holding a
    list of records). Predicates and projection are applied in the adapter."""

    def __init__(self, root: str | Path):
        self.root = Path(root)

    def scan(self, table, columns, filters):
        path = self.root / f"{table}.json"
        with open(path, "r", encoding="utf-8") as fh:
            records = json.load(fh)
        df = pd.DataFrame.from_records(records)
        total = len(df)
        df = apply_filters(df, filters)
        if columns is not None:
            df = df[columns]
        desc = (
            f"JSON scan {path.name}; {len(filters)} predicate(s) applied in adapter, "
            f"kept {len(df)}/{total} records; projected {columns or 'ALL'}"
        )
        return df, desc
