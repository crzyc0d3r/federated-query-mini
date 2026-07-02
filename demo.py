"""Run one logical query across three heterogeneous sources.

Question: "Which accounts generate the most completed revenue, who owns
them, and which product categories drive it?"

- accounts  live in SQLite   (CRM)
- orders    live in a CSV    (warehouse export)
- products  live in JSON     (catalog API dump)

The engine answers it with a single plan, and the EXPLAIN trace shows
exactly which work was pushed down into each source.
"""

from __future__ import annotations

from pathlib import Path

from federated import CSVSource, F, FederatedEngine, JSONSource, Q, SQLiteSource
from federated.engine import format_trace

import make_data

DATA = Path(__file__).parent / "data"


def build_engine() -> FederatedEngine:
    engine = FederatedEngine()
    engine.register("crm", SQLiteSource(DATA / "crm.db"))
    engine.register("warehouse", CSVSource(DATA))
    engine.register("catalog", JSONSource(DATA))
    return engine


def top_accounts_plan() -> Q:
    orders = Q.scan(
        "warehouse",
        "orders",
        columns=["order_id", "account_id", "product_id", "amount"],
        filters=[F("status", "==", "completed")],
    )
    accounts = Q.scan("crm", "accounts", columns=["account_id", "name", "segment", "owner"])
    return (
        orders.join(accounts, on=("account_id", "account_id"))
        .groupby(["name", "segment", "owner"], revenue=("amount", "sum"), n_orders=("order_id", "count"))
        .sort("revenue", ascending=False)
        .limit(5)
    )


def category_revenue_plan() -> Q:
    orders = Q.scan(
        "warehouse",
        "orders",
        columns=["order_id", "product_id", "amount"],
        filters=[F("status", "==", "completed"), F("amount", ">=", 500.0)],
    )
    products = Q.scan("catalog", "products", columns=["product_id", "category"])
    return (
        orders.join(products, on=("product_id", "product_id"))
        .groupby(["category"], revenue=("amount", "sum"), n_orders=("order_id", "count"))
        .sort("revenue", ascending=False)
    )


def main() -> None:
    if not (DATA / "crm.db").exists():
        make_data.main()

    engine = build_engine()

    print("=" * 72)
    print("Q1: top accounts by completed revenue (SQLite CRM + CSV warehouse)")
    print("=" * 72)
    result, trace = engine.execute(top_accounts_plan())
    print(format_trace(trace))
    print()
    print(result.to_string(index=False))

    print()
    print("=" * 72)
    print("Q2: big-ticket revenue by product category (CSV warehouse + JSON catalog)")
    print("=" * 72)
    result, trace = engine.execute(category_revenue_plan())
    print(format_trace(trace))
    print()
    print(result.to_string(index=False))

    # ------------------------------------------------------------------
    print()
    print("=" * 72)
    print("Pushdown vs. no pushdown (rows shipped from sources into the engine)")
    print("=" * 72)
    for name, plan in [("Q1", top_accounts_plan()), ("Q2", category_revenue_plan())]:
        _, t_push = engine.execute(plan, pushdown=True)
        _, t_full = engine.execute(plan, pushdown=False)
        pushed = engine.rows_transferred(t_push)
        full = engine.rows_transferred(t_full)
        saved = 100.0 * (1 - pushed / full) if full else 0.0
        print(f"  {name}: pushdown={pushed:>5} rows   no-pushdown={full:>5} rows   ({saved:.0f}% fewer rows moved)")


if __name__ == "__main__":
    main()
