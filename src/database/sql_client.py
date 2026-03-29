"""
SQLite relational database client.

Uses an in-memory SQLite database to eliminate I/O variance from benchmark
measurements. All queries are executed via parameterised statements to prevent
injection and to allow the SQLite query planner to cache execution plans.
"""

import sqlite3
import time
from typing import Any, Dict, List, Optional, Tuple


_DDL = """
CREATE TABLE IF NOT EXISTS users (
    id          INTEGER PRIMARY KEY,
    username    TEXT    NOT NULL,
    email       TEXT    NOT NULL UNIQUE,
    age         INTEGER,
    city        TEXT,
    country     TEXT,
    is_active   INTEGER DEFAULT 1,
    created_at  REAL    NOT NULL
);

CREATE TABLE IF NOT EXISTS products (
    id          INTEGER PRIMARY KEY,
    name        TEXT    NOT NULL,
    category    TEXT    NOT NULL,
    price       REAL    NOT NULL,
    stock       INTEGER NOT NULL DEFAULT 0,
    rating      REAL,
    created_at  REAL    NOT NULL
);

CREATE TABLE IF NOT EXISTS orders (
    id              INTEGER PRIMARY KEY,
    user_id         INTEGER NOT NULL REFERENCES users(id),
    total_amount    REAL    NOT NULL,
    status          TEXT    NOT NULL DEFAULT 'pending',
    created_at      REAL    NOT NULL
);

CREATE TABLE IF NOT EXISTS order_items (
    id          INTEGER PRIMARY KEY,
    order_id    INTEGER NOT NULL REFERENCES orders(id),
    product_id  INTEGER NOT NULL REFERENCES products(id),
    quantity    INTEGER NOT NULL,
    unit_price  REAL    NOT NULL
);
"""

_INDEXES = """
CREATE INDEX IF NOT EXISTS idx_users_country   ON users(country);
CREATE INDEX IF NOT EXISTS idx_users_active    ON users(is_active);
CREATE INDEX IF NOT EXISTS idx_orders_user_id  ON orders(user_id);
CREATE INDEX IF NOT EXISTS idx_orders_status   ON orders(status);
CREATE INDEX IF NOT EXISTS idx_orders_created  ON orders(created_at);
CREATE INDEX IF NOT EXISTS idx_products_cat    ON products(category);
CREATE INDEX IF NOT EXISTS idx_items_order     ON order_items(order_id);
CREATE INDEX IF NOT EXISTS idx_items_product   ON order_items(product_id);
"""


class SQLClient:
    """Thin wrapper around an in-memory SQLite connection."""

    def __init__(self, db_path: str = ":memory:"):
        self.db_path = db_path
        self.conn: Optional[sqlite3.Connection] = None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def connect(self) -> None:
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        # Performance pragmas appropriate for an in-memory benchmark.
        self.conn.executescript(
            "PRAGMA journal_mode=WAL;"
            "PRAGMA synchronous=NORMAL;"
            "PRAGMA cache_size=-32768;"   # 32 MiB page cache
            "PRAGMA temp_store=MEMORY;"
        )

    def close(self) -> None:
        if self.conn:
            self.conn.close()
            self.conn = None

    def initialize_schema(self) -> None:
        assert self.conn, "Call connect() first."
        self.conn.executescript(_DDL)
        self.conn.executescript(_INDEXES)
        self.conn.commit()

    def clear_data(self) -> None:
        assert self.conn
        self.conn.executescript(
            "DELETE FROM order_items;"
            "DELETE FROM orders;"
            "DELETE FROM products;"
            "DELETE FROM users;"
        )
        self.conn.commit()

    # ------------------------------------------------------------------
    # Bulk inserts (return wall-clock milliseconds)
    # ------------------------------------------------------------------

    def insert_users(self, users: List[Dict[str, Any]]) -> float:
        sql = (
            "INSERT INTO users (id, username, email, age, city, country,"
            " is_active, created_at) VALUES (?,?,?,?,?,?,?,?)"
        )
        rows = [
            (
                u["id"], u["username"], u["email"], u["age"],
                u["city"], u["country"], int(u["is_active"]), u["created_at"],
            )
            for u in users
        ]
        t0 = time.perf_counter()
        self.conn.executemany(sql, rows)
        self.conn.commit()
        return (time.perf_counter() - t0) * 1000

    def insert_products(self, products: List[Dict[str, Any]]) -> float:
        sql = (
            "INSERT INTO products (id, name, category, price, stock, rating,"
            " created_at) VALUES (?,?,?,?,?,?,?)"
        )
        rows = [
            (
                p["id"], p["name"], p["category"], p["price"],
                p["stock"], p["rating"], p["created_at"],
            )
            for p in products
        ]
        t0 = time.perf_counter()
        self.conn.executemany(sql, rows)
        self.conn.commit()
        return (time.perf_counter() - t0) * 1000

    def insert_orders(
        self,
        orders: List[Dict[str, Any]],
        items: List[Dict[str, Any]],
    ) -> float:
        order_sql = (
            "INSERT INTO orders (id, user_id, total_amount, status, created_at)"
            " VALUES (?,?,?,?,?)"
        )
        item_sql = (
            "INSERT INTO order_items (id, order_id, product_id, quantity, unit_price)"
            " VALUES (?,?,?,?,?)"
        )
        order_rows = [
            (o["id"], o["user_id"], o["total_amount"], o["status"], o["created_at"])
            for o in orders
        ]
        item_rows = [
            (i["id"], i["order_id"], i["product_id"], i["quantity"], i["unit_price"])
            for i in items
        ]
        t0 = time.perf_counter()
        self.conn.executemany(order_sql, order_rows)
        self.conn.executemany(item_sql, item_rows)
        self.conn.commit()
        return (time.perf_counter() - t0) * 1000

    # ------------------------------------------------------------------
    # Benchmark operations
    # ------------------------------------------------------------------

    def query_user_by_id(self, user_id: int) -> Tuple[Optional[Dict], float]:
        t0 = time.perf_counter()
        row = self.conn.execute(
            "SELECT * FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        elapsed = (time.perf_counter() - t0) * 1000
        return (dict(row) if row else None), elapsed

    def query_orders_by_date_range(
        self, start: float, end: float
    ) -> Tuple[List[Dict], float]:
        t0 = time.perf_counter()
        rows = self.conn.execute(
            "SELECT * FROM orders WHERE created_at BETWEEN ? AND ?",
            (start, end),
        ).fetchall()
        elapsed = (time.perf_counter() - t0) * 1000
        return [dict(r) for r in rows], elapsed

    def query_users_by_country(self, country: str) -> Tuple[List[Dict], float]:
        t0 = time.perf_counter()
        rows = self.conn.execute(
            "SELECT * FROM users WHERE country = ? AND is_active = 1",
            (country,),
        ).fetchall()
        elapsed = (time.perf_counter() - t0) * 1000
        return [dict(r) for r in rows], elapsed

    def aggregate_revenue_by_category(self) -> Tuple[List[Dict], float]:
        sql = """
            SELECT
                p.category,
                COUNT(DISTINCT o.id)        AS order_count,
                SUM(oi.quantity * oi.unit_price) AS total_revenue,
                AVG(oi.unit_price)          AS avg_item_price
            FROM order_items  oi
            JOIN orders       o  ON o.id  = oi.order_id
            JOIN products     p  ON p.id  = oi.product_id
            WHERE o.status != 'cancelled'
            GROUP BY p.category
            ORDER BY total_revenue DESC
        """
        t0 = time.perf_counter()
        rows = self.conn.execute(sql).fetchall()
        elapsed = (time.perf_counter() - t0) * 1000
        return [dict(r) for r in rows], elapsed

    def query_orders_with_users(self, limit: int = 100) -> Tuple[List[Dict], float]:
        sql = """
            SELECT
                o.id            AS order_id,
                o.total_amount,
                o.status,
                o.created_at,
                u.username,
                u.email,
                u.country
            FROM orders o
            JOIN users  u ON u.id = o.user_id
            ORDER BY o.created_at DESC
            LIMIT ?
        """
        t0 = time.perf_counter()
        rows = self.conn.execute(sql, (limit,)).fetchall()
        elapsed = (time.perf_counter() - t0) * 1000
        return [dict(r) for r in rows], elapsed

    def update_user_email(self, user_id: int, new_email: str) -> Tuple[int, float]:
        t0 = time.perf_counter()
        cur = self.conn.execute(
            "UPDATE users SET email = ? WHERE id = ?", (new_email, user_id)
        )
        self.conn.commit()
        elapsed = (time.perf_counter() - t0) * 1000
        return cur.rowcount, elapsed

    def bulk_update_order_status(
        self, start: float, end: float, new_status: str
    ) -> Tuple[int, float]:
        t0 = time.perf_counter()
        cur = self.conn.execute(
            "UPDATE orders SET status = ? WHERE created_at BETWEEN ? AND ?",
            (new_status, start, end),
        )
        self.conn.commit()
        elapsed = (time.perf_counter() - t0) * 1000
        return cur.rowcount, elapsed

    def delete_user(self, user_id: int) -> Tuple[int, float]:
        t0 = time.perf_counter()
        cur = self.conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
        self.conn.commit()
        elapsed = (time.perf_counter() - t0) * 1000
        return cur.rowcount, elapsed

    def full_text_search_users(self, pattern: str) -> Tuple[List[Dict], float]:
        t0 = time.perf_counter()
        rows = self.conn.execute(
            "SELECT * FROM users WHERE username LIKE ?", (f"%{pattern}%",)
        ).fetchall()
        elapsed = (time.perf_counter() - t0) * 1000
        return [dict(r) for r in rows], elapsed

    # ------------------------------------------------------------------
    # Utility
    # ------------------------------------------------------------------

    def count(self, table: str) -> int:
        return self.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]

    def run_raw(self, sql: str) -> Tuple[List[Dict], float]:
        t0 = time.perf_counter()
        try:
            rows = self.conn.execute(sql).fetchall()
            elapsed = (time.perf_counter() - t0) * 1000
            return [dict(r) for r in rows], elapsed
        except Exception as exc:
            return [], 0.0
