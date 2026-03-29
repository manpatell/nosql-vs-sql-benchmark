"""
Synthetic e-commerce dataset generator.

Produces reproducible, Faker-based datasets at configurable scales.
The schema models a simplified e-commerce domain:

  users      — customers with demographic attributes
  products   — catalogue items grouped by category
  orders     — purchase transactions linked to users
  order_items — line items per order (for SQL's normalised model)

All timestamps are stored as Unix epoch floats so they can be compared
directly in both the SQL and document-store engines.
"""

import random
import time
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Tuple

from faker import Faker


_CATEGORIES = [
    "Electronics",
    "Clothing",
    "Books",
    "Home & Kitchen",
    "Sports & Outdoors",
    "Beauty & Personal Care",
    "Toys & Games",
    "Automotive",
]

_ORDER_STATUSES = ["pending", "processing", "shipped", "delivered", "cancelled"]
_STATUS_WEIGHTS = [0.05, 0.10, 0.20, 0.55, 0.10]

_COUNTRIES = [
    "United States", "United Kingdom", "Germany", "Canada", "France",
    "Australia", "Netherlands", "Sweden", "Japan", "Brazil",
]
_COUNTRY_WEIGHTS = [0.30, 0.12, 0.10, 0.09, 0.08, 0.07, 0.06, 0.05, 0.08, 0.05]


def _epoch(dt: datetime) -> float:
    return dt.replace(tzinfo=timezone.utc).timestamp()


class DatasetGenerator:
    """Generate a correlated set of benchmark tables / collections."""

    def __init__(self, seed: int = 42) -> None:
        self._seed = seed
        self._fake = Faker()
        Faker.seed(seed)
        random.seed(seed)

    def generate(
        self,
        n_users: int = 1_000,
        n_products: int = 500,
        n_orders: int = 2_000,
        avg_items_per_order: int = 3,
    ) -> Dict:
        """
        Return a dict with keys: users, products, orders, order_items.

        All integer IDs start from 1 and are contiguous to simplify
        random sampling during benchmark point-query tests.
        """
        users     = self._gen_users(n_users)
        products  = self._gen_products(n_products)
        orders, items = self._gen_orders(
            users, products, n_orders, avg_items_per_order
        )
        return {
            "users":       users,
            "products":    products,
            "orders":      orders,
            "order_items": items,
        }

    # ------------------------------------------------------------------
    # Private generators
    # ------------------------------------------------------------------

    def _gen_users(self, n: int) -> List[Dict]:
        fake   = self._fake
        now    = datetime.utcnow()
        users  = []
        for i in range(1, n + 1):
            created = now - timedelta(days=random.randint(1, 730))
            users.append(
                {
                    "id":         i,
                    "username":   fake.user_name(),
                    "email":      fake.email(),
                    "age":        random.randint(18, 75),
                    "city":       fake.city(),
                    "country":    random.choices(_COUNTRIES, weights=_COUNTRY_WEIGHTS)[0],
                    "is_active":  int(random.random() > 0.08),
                    "created_at": _epoch(created),
                }
            )
        return users

    def _gen_products(self, n: int) -> List[Dict]:
        fake     = self._fake
        now      = datetime.utcnow()
        products = []
        for i in range(1, n + 1):
            created = now - timedelta(days=random.randint(1, 1_000))
            products.append(
                {
                    "id":         i,
                    "name":       fake.catch_phrase(),
                    "category":   random.choice(_CATEGORIES),
                    "price":      round(random.uniform(4.99, 999.99), 2),
                    "stock":      random.randint(0, 500),
                    "rating":     round(random.uniform(1.0, 5.0), 1),
                    "created_at": _epoch(created),
                }
            )
        return products

    def _gen_orders(
        self,
        users: List[Dict],
        products: List[Dict],
        n: int,
        avg_items: int,
    ) -> Tuple[List[Dict], List[Dict]]:
        fake          = self._fake
        now           = datetime.utcnow()
        orders        = []
        items_flat    = []
        item_id_seq   = 1
        user_ids      = [u["id"] for u in users]
        product_pool  = products

        for i in range(1, n + 1):
            created   = now - timedelta(days=random.randint(0, 365))
            n_items   = max(1, int(random.gauss(avg_items, 1)))
            chosen    = random.sample(product_pool, min(n_items, len(product_pool)))

            line_items = []
            total      = 0.0
            for prod in chosen:
                qty   = random.randint(1, 5)
                price = round(prod["price"] * random.uniform(0.85, 1.05), 2)
                total += qty * price
                item  = {
                    "id":         item_id_seq,
                    "order_id":   i,
                    "product_id": prod["id"],
                    "quantity":   qty,
                    "unit_price": price,
                }
                items_flat.append(item)
                line_items.append(item)
                item_id_seq += 1

            orders.append(
                {
                    "id":           i,
                    "user_id":      random.choice(user_ids),
                    "total_amount": round(total, 2),
                    "status":       random.choices(
                        _ORDER_STATUSES, weights=_STATUS_WEIGHTS
                    )[0],
                    "created_at":   _epoch(created),
                }
            )

        return orders, items_flat

    # ------------------------------------------------------------------
    # Convenience
    # ------------------------------------------------------------------

    @staticmethod
    def date_range_epoch(
        days_ago_start: int = 90, days_ago_end: int = 30
    ) -> Tuple[float, float]:
        now   = datetime.utcnow()
        start = _epoch(now - timedelta(days=days_ago_start))
        end   = _epoch(now - timedelta(days=days_ago_end))
        return start, end
