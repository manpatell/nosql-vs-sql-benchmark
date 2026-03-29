"""
In-memory document store engine.

This module implements a lightweight document-oriented database that follows
the MongoDB query / update operator conventions. All data is held in Python
dicts, making it a fair apples-to-apples comparison with the in-memory SQLite
client: neither incurs disk I/O during the benchmark.

Supported query operators : $eq  $ne  $gt  $gte  $lt  $lte  $in  $nin
                             $and $or  $exists  $regex (substring match)
Supported update operators : $set  $unset  $inc  $push  $pull
Aggregation pipeline stages: $match  $group  $sort  $limit  $project  $unwind
"""

from __future__ import annotations

import re
import time
import uuid
from collections import defaultdict
from copy import deepcopy
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _new_id() -> str:
    return uuid.uuid4().hex


def _matches(doc: Dict, query: Dict) -> bool:
    """Evaluate a query dict against a document."""
    for key, condition in query.items():
        if key == "$and":
            if not all(_matches(doc, sub) for sub in condition):
                return False
            continue
        if key == "$or":
            if not any(_matches(doc, sub) for sub in condition):
                return False
            continue

        value = doc.get(key)

        if not isinstance(condition, dict):
            # Plain equality shorthand.
            if value != condition:
                return False
            continue

        for op, operand in condition.items():
            if op == "$eq"  and value != operand:            return False
            elif op == "$ne"  and value == operand:          return False
            elif op == "$gt"  and not (value is not None and value >  operand): return False
            elif op == "$gte" and not (value is not None and value >= operand): return False
            elif op == "$lt"  and not (value is not None and value <  operand): return False
            elif op == "$lte" and not (value is not None and value <= operand): return False
            elif op == "$in"  and value not in operand:      return False
            elif op == "$nin" and value in operand:          return False
            elif op == "$exists":
                present = key in doc
                if operand and not present:  return False
                if not operand and present:  return False
            elif op == "$regex":
                if not isinstance(value, str):               return False
                if operand.lower() not in value.lower():     return False

    return True


def _apply_update(doc: Dict, update: Dict) -> None:
    """Mutate *doc* in-place according to an update spec."""
    for op, fields in update.items():
        if op == "$set":
            doc.update(fields)
        elif op == "$unset":
            for f in fields:
                doc.pop(f, None)
        elif op == "$inc":
            for f, delta in fields.items():
                doc[f] = doc.get(f, 0) + delta
        elif op == "$push":
            for f, val in fields.items():
                if f not in doc or not isinstance(doc[f], list):
                    doc[f] = []
                doc[f].append(val)
        elif op == "$pull":
            for f, val in fields.items():
                if isinstance(doc.get(f), list):
                    doc[f] = [x for x in doc[f] if x != val]


def _apply_projection(doc: Dict, projection: Dict) -> Dict:
    if not projection:
        return doc
    include = {k for k, v in projection.items() if v}
    exclude = {k for k, v in projection.items() if not v}
    if include:
        return {k: v for k, v in doc.items() if k in include or k == "_id"}
    return {k: v for k, v in doc.items() if k not in exclude}


# ---------------------------------------------------------------------------
# Hash index
# ---------------------------------------------------------------------------

class _HashIndex:
    """Maps field value -> set of document IDs."""

    def __init__(self, field: str) -> None:
        self.field = field
        self._idx: Dict[Any, set] = defaultdict(set)

    def add(self, doc_id: str, value: Any) -> None:
        self._idx[value].add(doc_id)

    def remove(self, doc_id: str, value: Any) -> None:
        self._idx[value].discard(doc_id)
        if not self._idx[value]:
            del self._idx[value]

    def get(self, value: Any) -> set:
        return self._idx.get(value, set())

    def rebuild(self, docs: Dict[str, Dict]) -> None:
        self._idx.clear()
        for doc_id, doc in docs.items():
            if self.field in doc:
                self.add(doc_id, doc[self.field])


# ---------------------------------------------------------------------------
# Collection
# ---------------------------------------------------------------------------

class Collection:
    """A named collection of BSON-like documents."""

    def __init__(self, name: str) -> None:
        self.name = name
        self._docs: Dict[str, Dict] = {}          # _id -> document
        self._indexes: Dict[str, _HashIndex] = {} # field -> index

    # ------------------------------------------------------------------
    # Index management
    # ------------------------------------------------------------------

    def create_index(self, field: str) -> None:
        if field in self._indexes:
            return
        idx = _HashIndex(field)
        idx.rebuild(self._docs)
        self._indexes[field] = idx

    def _index_add(self, doc: Dict) -> None:
        for field, idx in self._indexes.items():
            if field in doc:
                idx.add(doc["_id"], doc[field])

    def _index_remove(self, doc: Dict) -> None:
        for field, idx in self._indexes.items():
            if field in doc:
                idx.remove(doc["_id"], doc[field])

    # ------------------------------------------------------------------
    # Write operations
    # ------------------------------------------------------------------

    def insert_one(self, document: Dict) -> str:
        doc = deepcopy(document)
        doc.setdefault("_id", _new_id())
        self._docs[doc["_id"]] = doc
        self._index_add(doc)
        return doc["_id"]

    def insert_many(self, documents: Iterable[Dict]) -> List[str]:
        ids = []
        for document in documents:
            ids.append(self.insert_one(document))
        return ids

    def update_one(self, filter_: Dict, update: Dict) -> bool:
        for doc in self._docs.values():
            if _matches(doc, filter_):
                self._index_remove(doc)
                _apply_update(doc, update)
                self._index_add(doc)
                return True
        return False

    def update_many(self, filter_: Dict, update: Dict) -> int:
        count = 0
        for doc in list(self._docs.values()):
            if _matches(doc, filter_):
                self._index_remove(doc)
                _apply_update(doc, update)
                self._index_add(doc)
                count += 1
        return count

    def delete_one(self, filter_: Dict) -> bool:
        for doc_id, doc in list(self._docs.items()):
            if _matches(doc, filter_):
                self._index_remove(doc)
                del self._docs[doc_id]
                return True
        return False

    def delete_many(self, filter_: Dict) -> int:
        to_delete = [
            doc_id for doc_id, doc in self._docs.items()
            if _matches(doc, filter_)
        ]
        for doc_id in to_delete:
            self._index_remove(self._docs[doc_id])
            del self._docs[doc_id]
        return len(to_delete)

    def drop(self) -> None:
        self._docs.clear()
        for idx in self._indexes.values():
            idx._idx.clear()

    # ------------------------------------------------------------------
    # Read operations
    # ------------------------------------------------------------------

    def _candidate_ids(self, query: Dict) -> Optional[set]:
        """Return a pre-filtered set of IDs using available indexes, or None."""
        for field, idx in self._indexes.items():
            if field in query:
                cond = query[field]
                if not isinstance(cond, dict):
                    return idx.get(cond)
                if "$eq" in cond:
                    return idx.get(cond["$eq"])
        return None

    def find(
        self,
        query: Optional[Dict] = None,
        projection: Optional[Dict] = None,
        sort: Optional[List[Tuple[str, int]]] = None,
        limit: Optional[int] = None,
        skip: int = 0,
    ) -> List[Dict]:
        query = query or {}
        candidates = self._candidate_ids(query)
        if candidates is not None:
            docs = [self._docs[i] for i in candidates if i in self._docs]
        else:
            docs = list(self._docs.values())

        result = [deepcopy(d) for d in docs if _matches(d, query)]

        if sort:
            for field, direction in reversed(sort):
                result.sort(
                    key=lambda d, f=field: (d.get(f) is None, d.get(f)),
                    reverse=(direction == -1),
                )

        if skip:
            result = result[skip:]
        if limit is not None:
            result = result[:limit]
        if projection:
            result = [_apply_projection(d, projection) for d in result]

        return result

    def find_one(
        self, query: Optional[Dict] = None, projection: Optional[Dict] = None
    ) -> Optional[Dict]:
        query = query or {}
        candidates = self._candidate_ids(query)
        if candidates is not None:
            pool = (self._docs[i] for i in candidates if i in self._docs)
        else:
            pool = self._docs.values()
        for doc in pool:
            if _matches(doc, query):
                result = deepcopy(doc)
                return _apply_projection(result, projection) if projection else result
        return None

    def count_documents(self, query: Optional[Dict] = None) -> int:
        query = query or {}
        if not query:
            return len(self._docs)
        return sum(1 for d in self._docs.values() if _matches(d, query))

    # ------------------------------------------------------------------
    # Aggregation pipeline
    # ------------------------------------------------------------------

    def aggregate(self, pipeline: List[Dict]) -> List[Dict]:
        docs = [deepcopy(d) for d in self._docs.values()]

        for stage in pipeline:
            if "$match" in stage:
                docs = [d for d in docs if _matches(d, stage["$match"])]

            elif "$unwind" in stage:
                field = stage["$unwind"].lstrip("$")
                unwound = []
                for d in docs:
                    arr = d.get(field, [])
                    if not isinstance(arr, list):
                        arr = [arr]
                    for item in arr:
                        copy = {**d, field: item}
                        unwound.append(copy)
                docs = unwound

            elif "$group" in stage:
                spec = stage["$group"]
                id_field = spec.get("_id")
                groups: Dict[Any, Dict] = {}

                for d in docs:
                    key = d.get(id_field.lstrip("$"), None) if isinstance(id_field, str) else id_field

                    if key not in groups:
                        groups[key] = {"_id": key}

                    bucket = groups[key]
                    for out_field, expr in spec.items():
                        if out_field == "_id":
                            continue
                        if not isinstance(expr, dict):
                            continue
                        op, src = next(iter(expr.items()))
                        src_val = d.get(src.lstrip("$"), 0) if isinstance(src, str) else 0

                        if op == "$sum":
                            bucket[out_field] = bucket.get(out_field, 0) + (src_val if src != 1 else 1)
                        elif op == "$count":
                            bucket[out_field] = bucket.get(out_field, 0) + 1
                        elif op == "$avg":
                            bucket.setdefault(f"__sum_{out_field}", 0)
                            bucket.setdefault(f"__cnt_{out_field}", 0)
                            bucket[f"__sum_{out_field}"] += src_val
                            bucket[f"__cnt_{out_field}"] += 1
                            bucket[out_field] = (
                                bucket[f"__sum_{out_field}"]
                                / bucket[f"__cnt_{out_field}"]
                            )
                        elif op == "$min":
                            prev = bucket.get(out_field)
                            bucket[out_field] = src_val if prev is None else min(prev, src_val)
                        elif op == "$max":
                            prev = bucket.get(out_field)
                            bucket[out_field] = src_val if prev is None else max(prev, src_val)

                # Clean up internal accumulator keys
                docs = []
                for b in groups.values():
                    docs.append({k: v for k, v in b.items() if not k.startswith("__")})

            elif "$sort" in stage:
                sort_spec = stage["$sort"]
                for field, direction in reversed(list(sort_spec.items())):
                    docs.sort(
                        key=lambda d, f=field: (d.get(f) is None, d.get(f)),
                        reverse=(direction == -1),
                    )

            elif "$limit" in stage:
                docs = docs[: stage["$limit"]]

            elif "$project" in stage:
                docs = [_apply_projection(d, stage["$project"]) for d in docs]

            elif "$skip" in stage:
                docs = docs[stage["$skip"]:]

        return docs


# ---------------------------------------------------------------------------
# Document store (database)
# ---------------------------------------------------------------------------

class DocumentStore:
    """Top-level document store; holds multiple named collections."""

    def __init__(self) -> None:
        self._collections: Dict[str, Collection] = {}

    def get_collection(self, name: str) -> Collection:
        if name not in self._collections:
            self._collections[name] = Collection(name)
        return self._collections[name]

    def drop_collection(self, name: str) -> None:
        if name in self._collections:
            self._collections[name].drop()
            del self._collections[name]

    def clear_all(self) -> None:
        for col in self._collections.values():
            col.drop()
        self._collections.clear()

    def collection_names(self) -> List[str]:
        return list(self._collections.keys())


# ---------------------------------------------------------------------------
# NoSQL client (benchmark-facing API)
# ---------------------------------------------------------------------------

class NoSQLClient:
    """
    High-level client used by the benchmark runner.

    Each public method mirrors the contract of SQLClient so the runner can
    invoke both engines with identical call signatures.
    """

    def __init__(self) -> None:
        self.db = DocumentStore()
        self._users: Optional[Collection] = None
        self._products: Optional[Collection] = None
        self._orders: Optional[Collection] = None

    def connect(self) -> None:
        pass  # Nothing to open for an in-memory store.

    def close(self) -> None:
        self.db.clear_all()

    def initialize_schema(self) -> None:
        self._users    = self.db.get_collection("users")
        self._products = self.db.get_collection("products")
        self._orders   = self.db.get_collection("orders")

        self._users.create_index("id")
        self._users.create_index("country")
        self._users.create_index("is_active")
        self._products.create_index("id")
        self._products.create_index("category")
        self._orders.create_index("id")
        self._orders.create_index("user_id")
        self._orders.create_index("status")

    def clear_data(self) -> None:
        for col in (self._users, self._products, self._orders):
            if col is not None:
                col.drop()

    # ------------------------------------------------------------------
    # Bulk inserts
    # ------------------------------------------------------------------

    def insert_users(self, users: List[Dict[str, Any]]) -> float:
        t0 = time.perf_counter()
        self._users.insert_many(users)
        return (time.perf_counter() - t0) * 1000

    def insert_products(self, products: List[Dict[str, Any]]) -> float:
        t0 = time.perf_counter()
        self._products.insert_many(products)
        return (time.perf_counter() - t0) * 1000

    def insert_orders(
        self,
        orders: List[Dict[str, Any]],
        items: List[Dict[str, Any]],
    ) -> float:
        """
        Orders are stored as documents with an embedded 'items' array —
        the canonical NoSQL pattern that avoids a separate collection join.
        """
        # Group items by order_id.
        from collections import defaultdict
        items_by_order: Dict[int, List] = defaultdict(list)
        for item in items:
            items_by_order[item["order_id"]].append(
                {
                    "product_id": item["product_id"],
                    "quantity":   item["quantity"],
                    "unit_price": item["unit_price"],
                }
            )

        docs = []
        for o in orders:
            doc = {**o, "items": items_by_order.get(o["id"], [])}
            docs.append(doc)

        t0 = time.perf_counter()
        self._orders.insert_many(docs)
        return (time.perf_counter() - t0) * 1000

    # ------------------------------------------------------------------
    # Benchmark operations
    # ------------------------------------------------------------------

    def query_user_by_id(self, user_id: int) -> Tuple[Optional[Dict], float]:
        t0 = time.perf_counter()
        doc = self._users.find_one({"id": user_id})
        elapsed = (time.perf_counter() - t0) * 1000
        return doc, elapsed

    def query_orders_by_date_range(
        self, start: float, end: float
    ) -> Tuple[List[Dict], float]:
        t0 = time.perf_counter()
        docs = self._orders.find(
            {"created_at": {"$gte": start, "$lte": end}}
        )
        elapsed = (time.perf_counter() - t0) * 1000
        return docs, elapsed

    def query_users_by_country(self, country: str) -> Tuple[List[Dict], float]:
        t0 = time.perf_counter()
        docs = self._users.find({"country": country, "is_active": 1})
        elapsed = (time.perf_counter() - t0) * 1000
        return docs, elapsed

    def aggregate_revenue_by_category(self) -> Tuple[List[Dict], float]:
        """
        Unwind the embedded items array and join product data client-side.
        This is the standard approach when product details live in a separate
        collection; it demonstrates the NoSQL lookup cost.
        """
        t0 = time.perf_counter()

        # Build a product-id -> category map (O(n) scan, cached inline).
        product_cat: Dict[int, str] = {
            p["id"]: p["category"] for p in self._products.find()
        }

        result = self._orders.aggregate([
            {"$match": {"status": {"$ne": "cancelled"}}},
            {"$unwind": "$items"},
        ])

        revenue: Dict[str, Dict] = {}
        for row in result:
            item = row["items"]
            cat  = product_cat.get(item.get("product_id"), "Unknown")
            if cat not in revenue:
                revenue[cat] = {
                    "category":       cat,
                    "order_count":    0,
                    "total_revenue":  0.0,
                    "avg_item_price": [],
                }
            revenue[cat]["order_count"]    += 1
            revenue[cat]["total_revenue"]  += item["quantity"] * item["unit_price"]
            revenue[cat]["avg_item_price"].append(item["unit_price"])

        final = []
        for cat, data in revenue.items():
            prices = data.pop("avg_item_price")
            data["avg_item_price"] = sum(prices) / len(prices) if prices else 0
            final.append(data)

        final.sort(key=lambda x: x["total_revenue"], reverse=True)
        elapsed = (time.perf_counter() - t0) * 1000
        return final, elapsed

    def query_orders_with_users(self, limit: int = 100) -> Tuple[List[Dict], float]:
        """
        Simulate a JOIN by fetching orders and enriching with user data.
        With embedded documents this would be unnecessary; here we keep user
        data normalised to create a comparable workload to the SQL JOIN.
        """
        t0 = time.perf_counter()

        orders = self._orders.find(
            {}, sort=[("created_at", -1)], limit=limit
        )
        user_ids = {o["user_id"] for o in orders}
        users_map = {
            u["id"]: u
            for u in self._users.find({"id": {"$in": list(user_ids)}})
        }
        result = []
        for o in orders:
            u = users_map.get(o["user_id"], {})
            result.append({
                "order_id":    o["id"],
                "total_amount": o["total_amount"],
                "status":      o["status"],
                "created_at":  o["created_at"],
                "username":    u.get("username"),
                "email":       u.get("email"),
                "country":     u.get("country"),
            })

        elapsed = (time.perf_counter() - t0) * 1000
        return result, elapsed

    def update_user_email(self, user_id: int, new_email: str) -> Tuple[int, float]:
        t0 = time.perf_counter()
        ok = self._users.update_one({"id": user_id}, {"$set": {"email": new_email}})
        elapsed = (time.perf_counter() - t0) * 1000
        return int(ok), elapsed

    def bulk_update_order_status(
        self, start: float, end: float, new_status: str
    ) -> Tuple[int, float]:
        t0 = time.perf_counter()
        n = self._orders.update_many(
            {"created_at": {"$gte": start, "$lte": end}},
            {"$set": {"status": new_status}},
        )
        elapsed = (time.perf_counter() - t0) * 1000
        return n, elapsed

    def delete_user(self, user_id: int) -> Tuple[int, float]:
        t0 = time.perf_counter()
        ok = self._users.delete_one({"id": user_id})
        elapsed = (time.perf_counter() - t0) * 1000
        return int(ok), elapsed

    def full_text_search_users(self, pattern: str) -> Tuple[List[Dict], float]:
        t0 = time.perf_counter()
        docs = self._users.find({"username": {"$regex": pattern}})
        elapsed = (time.perf_counter() - t0) * 1000
        return docs, elapsed

    def count(self, collection: str) -> int:
        col = self.db._collections.get(collection)
        return col.count_documents() if col else 0
