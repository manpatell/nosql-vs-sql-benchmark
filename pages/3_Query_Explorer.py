"""
Query Explorer page.

Provides an interactive interface for running raw SQL queries against the
SQLite engine and JSON-based queries against the document store engine,
against a pre-seeded in-memory dataset.
"""

import json
import time
import traceback

import pandas as pd
import streamlit as st

from src.data.generator import DatasetGenerator
from src.database.sql_client import SQLClient
from src.database.nosql_client import NoSQLClient

st.set_page_config(page_title="Query Explorer", layout="wide")

st.markdown(
    """
    <style>
        .block-container { padding-top: 2rem; }
        hr { border-color: rgba(255,255,255,0.08); }
        .query-hint {
            background: rgba(28,30,46,0.8);
            border: 1px solid rgba(255,255,255,0.07);
            border-radius: 8px;
            padding: 0.9rem 1.1rem;
            font-size: 0.82rem;
            color: #94a3b8;
            font-family: 'JetBrains Mono', 'Fira Code', monospace;
            line-height: 1.6;
            margin-bottom: 0.5rem;
        }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("Query Explorer")
st.markdown(
    "Execute queries directly against an in-memory dataset. "
    "Both engines are pre-seeded with the same synthetic e-commerce data."
)
st.divider()

# ---------------------------------------------------------------------------
# Session-level dataset initialisation
# ---------------------------------------------------------------------------

@st.cache_resource
def _build_clients(seed: int, n_users: int, n_products: int, n_orders: int):
    gen     = DatasetGenerator(seed=seed)
    dataset = gen.generate(n_users=n_users, n_products=n_products, n_orders=n_orders)

    sql = SQLClient()
    sql.connect()
    sql.initialize_schema()
    sql.insert_users(dataset["users"])
    sql.insert_products(dataset["products"])
    sql.insert_orders(dataset["orders"], dataset["order_items"])

    nosql = NoSQLClient()
    nosql.connect()
    nosql.initialize_schema()
    nosql.insert_users(dataset["users"])
    nosql.insert_products(dataset["products"])
    nosql.insert_orders(dataset["orders"], dataset["order_items"])

    return sql, nosql, dataset


# Sidebar seed control
with st.sidebar:
    st.subheader("Explorer Dataset")
    exp_seed     = st.number_input("Seed", value=42, min_value=1, step=1)
    exp_n_users  = st.number_input("Users",    value=500,  min_value=100,   step=100)
    exp_n_prods  = st.number_input("Products", value=200,  min_value=50,    step=50)
    exp_n_orders = st.number_input("Orders",   value=1000, min_value=200,   step=200)
    st.caption("Changing these values rebuilds the dataset.")

sql_client, nosql_client, dataset = _build_clients(
    int(exp_seed), int(exp_n_users), int(exp_n_prods), int(exp_n_orders)
)

# Quick stats
s1, s2, s3, s4 = st.columns(4)
s1.metric("Users",       sql_client.count("users"))
s2.metric("Products",    sql_client.count("products"))
s3.metric("Orders",      sql_client.count("orders"))
s4.metric("Order Items", sql_client.count("order_items"))

st.divider()

# ---------------------------------------------------------------------------
# SQL Explorer
# ---------------------------------------------------------------------------

st.subheader("SQL Query (SQLite)")

sql_examples = {
    "-- Select an example query --": "",
    "Top 10 users by order count": (
        "SELECT u.username, u.country, COUNT(o.id) AS order_count\n"
        "FROM users u\n"
        "JOIN orders o ON o.user_id = u.id\n"
        "GROUP BY u.id\n"
        "ORDER BY order_count DESC\n"
        "LIMIT 10"
    ),
    "Revenue by category": (
        "SELECT p.category,\n"
        "       COUNT(DISTINCT o.id)              AS orders,\n"
        "       ROUND(SUM(oi.quantity * oi.unit_price), 2) AS revenue\n"
        "FROM order_items oi\n"
        "JOIN orders   o ON o.id = oi.order_id\n"
        "JOIN products p ON p.id = oi.product_id\n"
        "WHERE o.status != 'cancelled'\n"
        "GROUP BY p.category\n"
        "ORDER BY revenue DESC"
    ),
    "Active users in United States": (
        "SELECT id, username, email, city\n"
        "FROM users\n"
        "WHERE country = 'United States'\n"
        "  AND is_active = 1\n"
        "LIMIT 20"
    ),
    "Orders in last 90 days (by epoch)": (
        "SELECT id, user_id, total_amount, status\n"
        "FROM orders\n"
        "WHERE created_at >= (strftime('%s', 'now') - 90 * 86400)\n"
        "ORDER BY created_at DESC\n"
        "LIMIT 25"
    ),
    "Average order value by status": (
        "SELECT status,\n"
        "       COUNT(*)                          AS count,\n"
        "       ROUND(AVG(total_amount), 2)       AS avg_value,\n"
        "       ROUND(SUM(total_amount), 2)       AS total_value\n"
        "FROM orders\n"
        "GROUP BY status\n"
        "ORDER BY total_value DESC"
    ),
    "Products low in stock (< 20 units)": (
        "SELECT name, category, price, stock, rating\n"
        "FROM products\n"
        "WHERE stock < 20\n"
        "ORDER BY stock ASC"
    ),
}

sql_example_choice = st.selectbox("Load example", options=list(sql_examples.keys()), key="sql_example")

default_sql = sql_examples[sql_example_choice] if sql_example_choice != "-- Select an example query --" else (
    "SELECT * FROM users LIMIT 10"
)

sql_query = st.text_area(
    "SQL Statement",
    value=default_sql,
    height=160,
    key="sql_query_input",
    help="Write any SELECT statement. Only read operations are permitted.",
)

run_sql = st.button("Execute SQL", type="primary", key="run_sql")

if run_sql:
    stripped = sql_query.strip().upper()
    if not stripped.startswith("SELECT") and not stripped.startswith("WITH"):
        st.error("Only SELECT (and WITH ... SELECT) queries are permitted in the explorer.")
    else:
        try:
            rows, elapsed = sql_client.run_raw(sql_query)
            st.success(f"{len(rows)} row(s) returned in {elapsed:.3f} ms")
            if rows:
                st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
            else:
                st.info("Query executed successfully — no rows returned.")
        except Exception as exc:
            st.error(f"Query error: {exc}")

st.divider()

# ---------------------------------------------------------------------------
# NoSQL Explorer
# ---------------------------------------------------------------------------

st.subheader("Document Store Query")

nosql_examples = {
    "-- Select an example query --": {"collection": "users", "query": {}, "limit": 10},
    "Active users in Germany": {
        "collection": "users",
        "query":      {"country": "Germany", "is_active": 1},
        "limit":      20,
    },
    "Delivered orders": {
        "collection": "orders",
        "query":      {"status": "delivered"},
        "limit":      20,
    },
    "Orders with total > 200": {
        "collection": "orders",
        "query":      {"total_amount": {"$gt": 200}},
        "sort":       [["total_amount", -1]],
        "limit":      20,
    },
    "Electronics products, rating >= 4": {
        "collection": "products",
        "query":      {"category": "Electronics", "rating": {"$gte": 4.0}},
        "sort":       [["rating", -1]],
        "limit":      20,
    },
    "Users with username containing 'an'": {
        "collection": "users",
        "query":      {"username": {"$regex": "an"}},
        "limit":      15,
    },
    "Users aged 18-25": {
        "collection": "users",
        "query":      {"age": {"$gte": 18, "$lte": 25}},
        "sort":       [["age", 1]],
        "limit":      20,
    },
}

nosql_example_choice = st.selectbox(
    "Load example", options=list(nosql_examples.keys()), key="nosql_example"
)

if nosql_example_choice != "-- Select an example query --":
    ex = nosql_examples[nosql_example_choice]
else:
    ex = {"collection": "users", "query": {}, "limit": 10}

nq_col1, nq_col2 = st.columns([1, 3])

with nq_col1:
    collection_name = st.selectbox(
        "Collection",
        options=["users", "products", "orders"],
        index=["users", "products", "orders"].index(ex["collection"]),
        key="nosql_collection",
    )
    nosql_limit = st.number_input("Limit", value=ex.get("limit", 10), min_value=1, max_value=500, step=10)

with nq_col2:
    nosql_query_raw = st.text_area(
        "Query Filter (JSON)",
        value=json.dumps(ex.get("query", {}), indent=2),
        height=120,
        key="nosql_query_input",
        help=(
            "MongoDB-style filter document. Supported operators: "
            "$eq, $ne, $gt, $gte, $lt, $lte, $in, $nin, $regex, $and, $or, $exists"
        ),
    )

    sort_raw = st.text_input(
        "Sort (JSON, e.g. [[\"created_at\", -1]])",
        value=json.dumps(ex.get("sort", [])) if "sort" in ex else "[]",
        key="nosql_sort_input",
    )

run_nosql = st.button("Execute Query", type="primary", key="run_nosql")

if run_nosql:
    try:
        query_dict = json.loads(nosql_query_raw) if nosql_query_raw.strip() else {}
        sort_list  = json.loads(sort_raw) if sort_raw.strip() and sort_raw.strip() != "[]" else None
        # Convert sort list of lists to list of tuples
        sort_tuples = [tuple(s) for s in sort_list] if sort_list else None

        col = {
            "users":    nosql_client._users,
            "products": nosql_client._products,
            "orders":   nosql_client._orders,
        }.get(collection_name)

        if col is None:
            st.error(f"Collection '{collection_name}' not found.")
        else:
            t0 = time.perf_counter()
            docs = col.find(query=query_dict, sort=sort_tuples, limit=int(nosql_limit))
            elapsed = (time.perf_counter() - t0) * 1000

            st.success(f"{len(docs)} document(s) returned in {elapsed:.3f} ms")

            if docs:
                # Flatten nested 'items' for orders display
                flat_docs = []
                for d in docs:
                    fd = {k: v for k, v in d.items() if k != "items"}
                    if "items" in d:
                        fd["items_count"] = len(d["items"])
                    flat_docs.append(fd)
                st.dataframe(pd.DataFrame(flat_docs), use_container_width=True, hide_index=True)
            else:
                st.info("Query executed successfully — no documents matched.")

    except json.JSONDecodeError as exc:
        st.error(f"Invalid JSON in query or sort: {exc}")
    except Exception as exc:
        st.error(f"Query error: {exc}")
        st.code(traceback.format_exc(), language="python")

st.divider()

# ---------------------------------------------------------------------------
# Schema reference
# ---------------------------------------------------------------------------

st.subheader("Schema Reference")

schema_tab_sql, schema_tab_nosql = st.tabs(["SQL Tables", "Document Collections"])

with schema_tab_sql:
    st.markdown(
        """
        **users**
        | Column | Type | Notes |
        |--------|------|-------|
        | id | INTEGER PK | Auto-assigned sequential integer |
        | username | TEXT | |
        | email | TEXT UNIQUE | |
        | age | INTEGER | 18–75 |
        | city | TEXT | |
        | country | TEXT | 10 countries |
        | is_active | INTEGER | 0 or 1 |
        | created_at | REAL | Unix epoch float |

        **products**
        | Column | Type | Notes |
        |--------|------|-------|
        | id | INTEGER PK | |
        | name | TEXT | |
        | category | TEXT | 8 categories |
        | price | REAL | 4.99–999.99 |
        | stock | INTEGER | 0–500 |
        | rating | REAL | 1.0–5.0 |
        | created_at | REAL | |

        **orders** + **order_items**
        - `orders(id, user_id FK, total_amount, status, created_at)`
        - `order_items(id, order_id FK, product_id FK, quantity, unit_price)`
        """
    )

with schema_tab_nosql:
    st.markdown(
        """
        **users** — same fields as the SQL table.

        **products** — same fields as the SQL table.

        **orders** — extends the SQL model with an embedded `items` array:

        ```json
        {
          "_id": "...",
          "id": 42,
          "user_id": 7,
          "total_amount": 134.50,
          "status": "shipped",
          "created_at": 1704067200.0,
          "items": [
            { "product_id": 12, "quantity": 2, "unit_price": 49.99 },
            { "product_id": 38, "quantity": 1, "unit_price": 34.52 }
          ]
        }
        ```

        The embedded `items` array is the canonical document-store pattern.
        It eliminates the JOIN required in the relational model but requires
        an unwind step for aggregations across line items.
        """
    )
