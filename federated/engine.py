"""The federated execution engine.

Walks a logical plan, dispatches Scan nodes to registered source adapters
(with or without pushdown), and performs joins / aggregation / sorting in
pandas. Every execution returns the result plus an EXPLAIN trace.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, List, Tuple

import pandas as pd

from .query import Aggregate, Join, Limit, Q, Scan, Sort, apply_filters
from .sources import Source


@dataclass
class TraceEntry:
    step: str
    detail: str
    rows_out: int


class FederatedEngine:
    def __init__(self) -> None:
        self.sources: dict[str, Source] = {}

    def register(self, name: str, source: Source) -> None:
        self.sources[name] = source

    # ------------------------------------------------------------------
    def execute(self, plan: Q, pushdown: bool = True) -> Tuple[pd.DataFrame, List[TraceEntry]]:
        trace: List[TraceEntry] = []
        result = self._exec(plan.node, trace, pushdown)
        return result.reset_index(drop=True), trace

    def rows_transferred(self, trace: List[TraceEntry]) -> int:
        """Total rows shipped from sources into the engine (scan outputs)."""
        return sum(t.rows_out for t in trace if t.step == "scan")

    # ------------------------------------------------------------------
    def _exec(self, node: Any, trace: List[TraceEntry], pushdown: bool) -> pd.DataFrame:
        if isinstance(node, Scan):
            source = self.sources[node.source]
            if pushdown:
                df, physical = source.scan(node.table, node.columns, node.filters)
                detail = f"{node.source}.{node.table} | {physical}"
            else:
                # Ship everything, then filter/project inside the engine.
                df, physical = source.scan(node.table, None, [])
                detail = (
                    f"{node.source}.{node.table} | NO PUSHDOWN: fetched full table "
                    f"({len(df)} rows), filtering in engine"
                )
                df = apply_filters(df, node.filters)
                if node.columns is not None:
                    df = df[node.columns]
            trace.append(TraceEntry("scan", detail, len(df)))
            return df

        if isinstance(node, Join):
            left = self._exec(node.left, trace, pushdown)
            right = self._exec(node.right, trace, pushdown)
            lkey, rkey = node.on
            df = left.merge(right, left_on=lkey, right_on=rkey, how=node.how)
            trace.append(
                TraceEntry("join", f"{lkey} = {rkey} ({node.how}) in engine", len(df))
            )
            return df

        if isinstance(node, Aggregate):
            child = self._exec(node.child, trace, pushdown)
            named = {out: pd.NamedAgg(column=col, aggfunc=fn) for out, (col, fn) in node.aggs.items()}
            df = child.groupby(node.group_by, as_index=False).agg(**named)
            trace.append(
                TraceEntry("aggregate", f"group by {node.group_by} -> {list(node.aggs)}", len(df))
            )
            return df

        if isinstance(node, Sort):
            child = self._exec(node.child, trace, pushdown)
            df = child.sort_values(node.by, ascending=node.ascending)
            trace.append(TraceEntry("sort", f"by {node.by} asc={node.ascending}", len(df)))
            return df

        if isinstance(node, Limit):
            child = self._exec(node.child, trace, pushdown)
            df = child.head(node.n)
            trace.append(TraceEntry("limit", f"n={node.n}", len(df)))
            return df

        raise TypeError(f"unknown plan node: {type(node)!r}")


def format_trace(trace: List[TraceEntry]) -> str:
    lines = ["EXPLAIN"]
    for i, t in enumerate(trace, 1):
        lines.append(f"  {i:>2}. [{t.step:<9}] {t.detail}  => {t.rows_out} rows")
    return "\n".join(lines)
