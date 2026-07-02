"""Generate the three heterogeneous sample sources under ./data/.

- data/crm.db        SQLite  : accounts (the "CRM")
- data/orders.csv    CSV     : orders   (the "warehouse export")
- data/products.json JSON    : products (the "catalog API dump")
"""

from __future__ import annotations

import csv
import json
import random
import sqlite3
from pathlib import Path

DATA = Path(__file__).parent / "data"

ACCOUNTS = [
    (1, "Northwind Traders", "enterprise", "EMEA", "Dana"),
    (2, "Acme Corp", "enterprise", "AMER", "Lee"),
    (3, "Globex", "mid-market", "AMER", "Dana"),
    (4, "Initech", "mid-market", "EMEA", "Sam"),
    (5, "Umbrella Labs", "startup", "APAC", "Lee"),
    (6, "Stark Industries", "enterprise", "AMER", "Sam"),
    (7, "Wayne Enterprises", "enterprise", "AMER", "Dana"),
    (8, "Hooli", "startup", "AMER", "Lee"),
    (9, "Pied Piper", "startup", "AMER", "Sam"),
    (10, "Wonka Foods", "mid-market", "EMEA", "Dana"),
    (11, "Tyrell Corp", "enterprise", "APAC", "Lee"),
    (12, "Cyberdyne", "mid-market", "APAC", "Sam"),
]

PRODUCTS = [
    {"product_id": 101, "name": "Ingest Runner", "category": "pipelines", "unit_price": 120.0},
    {"product_id": 102, "name": "Query Cache", "category": "performance", "unit_price": 250.0},
    {"product_id": 103, "name": "Vector Index", "category": "search", "unit_price": 340.0},
    {"product_id": 104, "name": "Audit Trail", "category": "governance", "unit_price": 90.0},
    {"product_id": 105, "name": "Schema Sync", "category": "pipelines", "unit_price": 150.0},
    {"product_id": 106, "name": "Anomaly Watch", "category": "monitoring", "unit_price": 410.0},
    {"product_id": 107, "name": "Access Broker", "category": "governance", "unit_price": 200.0},
    {"product_id": 108, "name": "Trace Explorer", "category": "monitoring", "unit_price": 175.0},
]

STATUSES = ["completed", "completed", "completed", "pending", "refunded"]


def main(n_orders: int = 400, seed: int = 7) -> None:
    rng = random.Random(seed)
    DATA.mkdir(exist_ok=True)

    # --- SQLite: CRM accounts -----------------------------------------
    db_path = DATA / "crm.db"
    if db_path.exists():
        db_path.unlink()
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "CREATE TABLE accounts ("
            "account_id INTEGER PRIMARY KEY, name TEXT, segment TEXT, "
            "region TEXT, owner TEXT)"
        )
        conn.executemany("INSERT INTO accounts VALUES (?, ?, ?, ?, ?)", ACCOUNTS)

    # --- CSV: warehouse orders ----------------------------------------
    with open(DATA / "orders.csv", "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["order_id", "account_id", "product_id", "amount", "status", "order_date"])
        for order_id in range(1, n_orders + 1):
            account_id = rng.choice(ACCOUNTS)[0]
            product = rng.choice(PRODUCTS)
            qty = rng.randint(1, 12)
            amount = round(product["unit_price"] * qty * rng.uniform(0.85, 1.1), 2)
            status = rng.choice(STATUSES)
            month = rng.randint(1, 12)
            day = rng.randint(1, 28)
            writer.writerow(
                [order_id, account_id, product["product_id"], amount, status, f"2025-{month:02d}-{day:02d}"]
            )

    # --- JSON: product catalog ----------------------------------------
    with open(DATA / "products.json", "w", encoding="utf-8") as fh:
        json.dump(PRODUCTS, fh, indent=2)

    print(f"wrote {db_path}")
    print(f"wrote {DATA / 'orders.csv'} ({n_orders} orders)")
    print(f"wrote {DATA / 'products.json'} ({len(PRODUCTS)} products)")


if __name__ == "__main__":
    main()
