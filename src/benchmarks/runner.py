"""
Benchmark orchestration layer.

Each benchmark operation is executed *iterations* times. The first run is
treated as a warm-up and excluded from statistics to avoid cold-start bias
(page-cache misses, Python's function-lookup caches, etc.).

Results are returned as a list of OperationResult dataclass instances.
"""

from __future__ import annotations

import random
import statistics
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

from src.data.generator import DatasetGenerator
from src.database.sql_client import SQLClient
from src.database.nosql_client import NoSQLClient


# ---------------------------------------------------------------------------
# Result container
# ---------------------------------------------------------------------------

@dataclass
class OperationResult:
    operation:   str
    engine:      str          # "SQL" | "NoSQL"
    iterations:  int
    timings_ms:  List[float]  # wall-clock ms per run (warm-up excluded)

    @property
    def mean_ms(self) -> float:
        return statistics.mean(self.timings_ms) if self.timings_ms else 0.0

    @property
    def median_ms(self) -> float:
        return statistics.median(self.timings_ms) if self.timings_ms else 0.0

    @property
    def std_ms(self) -> float:
        return statistics.stdev(self.timings_ms) if len(self.timings_ms) > 1 else 0.0

    @property
    def min_ms(self) -> float:
        return min(self.timings_ms) if self.timings_ms else 0.0

    @property
    def max_ms(self) -> float:
        return max(self.timings_ms) if self.timings_ms else 0.0

    @property
    def p95_ms(self) -> float:
        if not self.timings_ms:
            return 0.0
        sorted_t = sorted(self.timings_ms)
        idx = int(len(sorted_t) * 0.95)
        return sorted_t[min(idx, len(sorted_t) - 1)]

    def to_dict(self) -> Dict:
        return {
            "operation":  self.operation,
            "engine":     self.engine,
            "iterations": self.iterations,
            "mean_ms":    round(self.mean_ms,   3),
            "median_ms":  round(self.median_ms, 3),
            "std_ms":     round(self.std_ms,    3),
            "min_ms":     round(self.min_ms,    3),
            "max_ms":     round(self.max_ms,    3),
            "p95_ms":     round(self.p95_ms,    3),
        }


# ---------------------------------------------------------------------------
# Scale configuration
# ---------------------------------------------------------------------------

SCALE_PRESETS = {
    "XS  —  500 users / 200 products / 1 000 orders":  {
        "n_users": 500,   "n_products": 200,  "n_orders": 1_000,
    },
    "S   —  1 000 users / 500 products / 2 000 orders": {
        "n_users": 1_000, "n_products": 500,  "n_orders": 2_000,
    },
    "M   —  3 000 users / 1 000 products / 8 000 orders": {
        "n_users": 3_000, "n_products": 1_000, "n_orders": 8_000,
    },
    "L   —  5 000 users / 2 000 products / 20 000 orders": {
        "n_users": 5_000, "n_products": 2_000, "n_orders": 20_000,
    },
}

OPERATIONS = [
    "bulk_insert",
    "point_query",
    "range_query",
    "country_filter",
    "aggregation",
    "join_lookup",
    "update_single",
    "update_bulk",
    "delete_single",
    "text_search",
]

OPERATION_LABELS = {
    "bulk_insert":   "Bulk Insert",
    "point_query":   "Point Query (by ID)",
    "range_query":   "Range Query (date)",
    "country_filter":"Filtered Scan (country)",
    "aggregation":   "Aggregation (revenue/category)",
    "join_lookup":   "JOIN / Lookup",
    "update_single": "Single Update",
    "update_bulk":   "Bulk Update",
    "delete_single": "Single Delete",
    "text_search":   "Full-text Search (LIKE)",
}

OPERATION_CATEGORIES = {
    "bulk_insert":    "Write",
    "point_query":    "Read",
    "range_query":    "Read",
    "country_filter": "Read",
    "aggregation":    "Analytical",
    "join_lookup":    "Analytical",
    "update_single":  "Write",
    "update_bulk":    "Write",
    "delete_single":  "Write",
    "text_search":    "Read",
}


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------

class BenchmarkRunner:
    """
    Drives the benchmark suite against both engines.

    Usage
    -----
    runner = BenchmarkRunner(scale_key="S", iterations=5)
    results = runner.run(ops=OPERATIONS, progress_cb=st.progress)
    """

    def __init__(
        self,
        scale_key: str = "S   —  1 000 users / 500 products / 2 000 orders",
        iterations: int = 5,
        seed: int = 42,
    ) -> None:
        preset        = SCALE_PRESETS[scale_key]
        self.n_users  = preset["n_users"]
        self.n_prods  = preset["n_products"]
        self.n_orders = preset["n_orders"]
        self.iterations = iterations
        self.seed     = seed

        self._generator = DatasetGenerator(seed=seed)
        self._dataset: Optional[Dict] = None

        self.sql   = SQLClient()
        self.nosql = NoSQLClient()

    # ------------------------------------------------------------------
    # Public
    # ------------------------------------------------------------------

    def prepare_dataset(self) -> None:
        self._dataset = self._generator.generate(
            n_users=self.n_users,
            n_products=self.n_prods,
            n_orders=self.n_orders,
        )

    def run(
        self,
        ops: List[str] = None,
        progress_cb: Optional[Callable[[float], None]] = None,
    ) -> List[OperationResult]:
        if ops is None:
            ops = OPERATIONS
        if self._dataset is None:
            self.prepare_dataset()

        results: List[OperationResult] = []
        total_steps = len(ops) * 2  # SQL + NoSQL per op
        step = 0

        for op in ops:
            sql_result   = self._run_op(op, "SQL")
            nosql_result = self._run_op(op, "NoSQL")
            results.extend([sql_result, nosql_result])
            step += 2
            if progress_cb:
                progress_cb(step / total_steps)

        self._teardown()
        return results

    # ------------------------------------------------------------------
    # Engine lifecycle
    # ------------------------------------------------------------------

    def _setup_sql(self) -> None:
        self.sql.connect()
        self.sql.initialize_schema()

    def _setup_nosql(self) -> None:
        self.nosql.connect()
        self.nosql.initialize_schema()

    def _teardown(self) -> None:
        try:
            self.sql.close()
        except Exception:
            pass
        try:
            self.nosql.close()
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Per-operation dispatch
    # ------------------------------------------------------------------

    def _run_op(self, op: str, engine: str) -> OperationResult:
        handler = getattr(self, f"_bench_{op}")
        timings: List[float] = []
        warm_up_done = False

        for iteration in range(self.iterations + 1):  # +1 for warm-up
            self._setup_sql() if engine == "SQL" else self._setup_nosql()

            # For insert benchmarks, data is loaded fresh each run.
            # For query benchmarks, pre-load data before timing.
            elapsed = handler(engine)

            self._teardown_engine(engine)

            if not warm_up_done:
                warm_up_done = True
                continue  # discard warm-up
            timings.append(elapsed)

        return OperationResult(
            operation=op,
            engine=engine,
            iterations=self.iterations,
            timings_ms=timings,
        )

    def _teardown_engine(self, engine: str) -> None:
        if engine == "SQL":
            try:
                self.sql.close()
            except Exception:
                pass
        else:
            try:
                self.nosql.close()
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Benchmark implementations
    # ------------------------------------------------------------------

    def _bench_bulk_insert(self, engine: str) -> float:
        d = self._dataset
        if engine == "SQL":
            self.sql.connect()
            self.sql.initialize_schema()
            t  = self.sql.insert_users(d["users"])
            t += self.sql.insert_products(d["products"])
            t += self.sql.insert_orders(d["orders"], d["order_items"])
            return t
        else:
            self.nosql.connect()
            self.nosql.initialize_schema()
            t  = self.nosql.insert_users(d["users"])
            t += self.nosql.insert_products(d["products"])
            t += self.nosql.insert_orders(d["orders"], d["order_items"])
            return t

    def _load_data_if_needed(self, engine: str) -> None:
        """Ensure data is present for query benchmarks."""
        d = self._dataset
        if engine == "SQL":
            self.sql.connect()
            self.sql.initialize_schema()
            if self.sql.count("users") == 0:
                self.sql.insert_users(d["users"])
                self.sql.insert_products(d["products"])
                self.sql.insert_orders(d["orders"], d["order_items"])
        else:
            self.nosql.connect()
            self.nosql.initialize_schema()
            if self.nosql.count("users") == 0:
                self.nosql.insert_users(d["users"])
                self.nosql.insert_products(d["products"])
                self.nosql.insert_orders(d["orders"], d["order_items"])

    def _bench_point_query(self, engine: str) -> float:
        self._load_data_if_needed(engine)
        uid = random.randint(1, self.n_users)
        if engine == "SQL":
            _, elapsed = self.sql.query_user_by_id(uid)
        else:
            _, elapsed = self.nosql.query_user_by_id(uid)
        return elapsed

    def _bench_range_query(self, engine: str) -> float:
        self._load_data_if_needed(engine)
        start, end = self._generator.date_range_epoch(90, 30)
        if engine == "SQL":
            _, elapsed = self.sql.query_orders_by_date_range(start, end)
        else:
            _, elapsed = self.nosql.query_orders_by_date_range(start, end)
        return elapsed

    def _bench_country_filter(self, engine: str) -> float:
        self._load_data_if_needed(engine)
        country = random.choice(["United States", "Germany", "United Kingdom"])
        if engine == "SQL":
            _, elapsed = self.sql.query_users_by_country(country)
        else:
            _, elapsed = self.nosql.query_users_by_country(country)
        return elapsed

    def _bench_aggregation(self, engine: str) -> float:
        self._load_data_if_needed(engine)
        if engine == "SQL":
            _, elapsed = self.sql.aggregate_revenue_by_category()
        else:
            _, elapsed = self.nosql.aggregate_revenue_by_category()
        return elapsed

    def _bench_join_lookup(self, engine: str) -> float:
        self._load_data_if_needed(engine)
        if engine == "SQL":
            _, elapsed = self.sql.query_orders_with_users(limit=200)
        else:
            _, elapsed = self.nosql.query_orders_with_users(limit=200)
        return elapsed

    def _bench_update_single(self, engine: str) -> float:
        self._load_data_if_needed(engine)
        uid = random.randint(1, self.n_users)
        new_email = f"updated_{uid}@bench.io"
        if engine == "SQL":
            _, elapsed = self.sql.update_user_email(uid, new_email)
        else:
            _, elapsed = self.nosql.update_user_email(uid, new_email)
        return elapsed

    def _bench_update_bulk(self, engine: str) -> float:
        self._load_data_if_needed(engine)
        start, end = self._generator.date_range_epoch(60, 30)
        if engine == "SQL":
            _, elapsed = self.sql.bulk_update_order_status(start, end, "shipped")
        else:
            _, elapsed = self.nosql.bulk_update_order_status(start, end, "shipped")
        return elapsed

    def _bench_delete_single(self, engine: str) -> float:
        self._load_data_if_needed(engine)
        uid = random.randint(1, self.n_users)
        if engine == "SQL":
            _, elapsed = self.sql.delete_user(uid)
        else:
            _, elapsed = self.nosql.delete_user(uid)
        return elapsed

    def _bench_text_search(self, engine: str) -> float:
        self._load_data_if_needed(engine)
        pattern = "an"  # Short pattern to return a realistic result set.
        if engine == "SQL":
            _, elapsed = self.sql.full_text_search_users(pattern)
        else:
            _, elapsed = self.nosql.full_text_search_users(pattern)
        return elapsed
