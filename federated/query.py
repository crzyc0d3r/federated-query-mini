"""Logical query plan primitives.

A query is a small tree of plan nodes (Scan, Join, Aggregate, Sort, Limit).
The engine walks the tree; Scan nodes are handed to source adapters, which
may push filters and projections down into the underlying storage.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd


@dataclass(frozen=True)
class F:
    """A simple predicate: column <op> value.

    Supported ops: ==, !=, <, <=, >, >=, in
    """

    column: str
    op: str
    value: Any

    def __str__(self) -> str:
        return f"{self.column} {self.op} {self.value!r}"


def apply_filters(df: pd.DataFrame, filters: List[F]) -> pd.DataFrame:
    """Apply predicates to an in-memory DataFrame (used when a source
    cannot push down, or when pushdown is disabled)."""
    for flt in filters:
        col = df[flt.column]
        if flt.op == "==":
            mask = col == flt.value
        elif flt.op == "!=":
            mask = col != flt.value
        elif flt.op == "<":
            mask = col < flt.value
        elif flt.op == "<=":
            mask = col <= flt.value
        elif flt.op == ">":
            mask = col > flt.value
        elif flt.op == ">=":
            mask = col >= flt.value
        elif flt.op == "in":
            mask = col.isin(flt.value)
        else:
            raise ValueError(f"unsupported op: {flt.op}")
        df = df[mask]
    return df


# ---------------------------------------------------------------------------
# Plan nodes
# ---------------------------------------------------------------------------


@dataclass
class Scan:
    source: str
    table: str
    columns: Optional[List[str]] = None
    filters: List[F] = field(default_factory=list)


@dataclass
class Join:
    left: Any
    right: Any
    on: Tuple[str, str]
    how: str = "inner"


@dataclass
class Aggregate:
    child: Any
    group_by: List[str]
    aggs: Dict[str, Tuple[str, str]]  # out_name -> (column, pandas agg fn)


@dataclass
class Sort:
    child: Any
    by: str
    ascending: bool = True


@dataclass
class Limit:
    child: Any
    n: int


# ---------------------------------------------------------------------------
# Fluent builder
# ---------------------------------------------------------------------------


class Q:
    """Fluent wrapper around plan nodes.

    Example:
        plan = (
            Q.scan("warehouse", "orders", filters=[F("status", "==", "completed")])
            .join(Q.scan("crm", "accounts"), on=("account_id", "account_id"))
            .groupby(["name"], revenue=("amount", "sum"))
            .sort("revenue", ascending=False)
            .limit(5)
        )
    """

    def __init__(self, node: Any):
        self.node = node

    @staticmethod
    def scan(
        source: str,
        table: str,
        columns: Optional[List[str]] = None,
        filters: Optional[List[F]] = None,
    ) -> "Q":
        return Q(Scan(source, table, columns, filters or []))

    def join(self, other: "Q", on: Tuple[str, str], how: str = "inner") -> "Q":
        return Q(Join(self.node, other.node, on, how))

    def groupby(self, group_by: List[str], **aggs: Tuple[str, str]) -> "Q":
        return Q(Aggregate(self.node, group_by, dict(aggs)))

    def sort(self, by: str, ascending: bool = True) -> "Q":
        return Q(Sort(self.node, by, ascending))

    def limit(self, n: int) -> "Q":
        return Q(Limit(self.node, n))
