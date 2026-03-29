"""
Methodology page.

Documents the experimental design, benchmark protocol, engine configurations,
known limitations, and guidance on interpreting results.
"""

import streamlit as st

st.set_page_config(page_title="Methodology", layout="wide")

st.markdown(
    """
    <style>
        .block-container { padding-top: 2rem; }
        hr { border-color: rgba(255,255,255,0.08); }
        .method-section {
            background: rgba(28,30,46,0.6);
            border: 1px solid rgba(255,255,255,0.07);
            border-radius: 10px;
            padding: 1.4rem 1.8rem;
            margin-bottom: 1.2rem;
        }
        .method-section h4 {
            color: #93c5fd;
            margin-top: 0;
            font-size: 1.05rem;
        }
        .method-section p, .method-section li {
            font-size: 0.88rem;
            color: #94a3b8;
            line-height: 1.65;
        }
        .warning-box {
            background: rgba(217,119,6,0.12);
            border-left: 3px solid #d97706;
            border-radius: 0 8px 8px 0;
            padding: 0.8rem 1.1rem;
            font-size: 0.88rem;
            color: #fcd34d;
            line-height: 1.55;
        }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("Methodology")
st.markdown(
    "This page documents the experimental design, the choices made for each engine, "
    "and the constraints that apply when interpreting the results."
)
st.divider()

# ---------------------------------------------------------------------------
# Experimental design
# ---------------------------------------------------------------------------

col1, col2 = st.columns(2)

with col1:
    st.markdown(
        """
        <div class="method-section">
        <h4>Experimental Design</h4>
        <p>
        The benchmark is designed to measure <strong>paradigm-level differences</strong>
        between a relational engine and a document-oriented engine, not raw hardware
        throughput. To that end:
        </p>
        <ul>
            <li>Both engines operate entirely <strong>in memory</strong>, eliminating
                disk I/O as a confounding variable.</li>
            <li>The same synthetic dataset is ingested by both engines before each
                benchmark session, ensuring identical workload sizes.</li>
            <li>Each operation is executed <em>N + 1</em> times, where the first run
                serves as a <strong>warm-up</strong> and is excluded from statistics.
                This removes cold-start effects such as Python's function lookup caching
                and SQLite's query plan compilation overhead.</li>
            <li>Timing is performed with <code>time.perf_counter()</code>, which
                provides sub-microsecond resolution on all major platforms.</li>
            <li>Random sampling of IDs and date ranges uses a fixed seed, making
                benchmark runs fully reproducible.</li>
        </ul>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown(
        """
        <div class="method-section">
        <h4>Dataset Generation</h4>
        <p>
        Synthetic data is generated with the <a href="https://faker.readthedocs.io"
        style="color:#93c5fd">Faker</a> library using a configurable seed for
        reproducibility. The e-commerce domain was chosen because it exercises a
        broad range of query patterns:
        </p>
        <ul>
            <li><strong>Users</strong> — demographic attributes, country filtering,
                activity flags, and username substring search.</li>
            <li><strong>Products</strong> — categorical grouping, price range queries,
                and stock-level filters.</li>
            <li><strong>Orders</strong> — date-range scans, status aggregation, JOIN
                depth (order &rarr; user), and embedded array handling in the NoSQL
                model.</li>
            <li><strong>Order Items</strong> — multi-table aggregation in SQL;
                embedded document unwind in the document store.</li>
        </ul>
        <p>
        Value distributions (country weights, order status probabilities, price ranges)
        are calibrated to produce realistic skew rather than uniform random distributions,
        which would otherwise flatten index cardinality effects.
        </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

with col2:
    st.markdown(
        """
        <div class="method-section">
        <h4>SQL Engine — SQLite</h4>
        <p>
        <strong>Version:</strong> System Python's bundled SQLite (typically 3.40+).<br>
        <strong>Mode:</strong> In-memory (<code>:memory:</code>).<br>
        </p>
        <p>The following pragmas are set at connection time:</p>
        <ul>
            <li><code>PRAGMA journal_mode=WAL</code> — enables concurrent readers
                (no practical effect in single-threaded benchmarks but reflects a
                production-appropriate configuration).</li>
            <li><code>PRAGMA synchronous=NORMAL</code> — reduces fsync calls; safe
                for in-memory databases.</li>
            <li><code>PRAGMA cache_size=-32768</code> — 32 MiB page cache.</li>
            <li><code>PRAGMA temp_store=MEMORY</code> — keeps temporary sort tables
                in RAM.</li>
        </ul>
        <p>
        All queries use parameterised statements (<code>executemany</code> for bulk
        inserts, <code>?</code> placeholders for all predicates) to prevent injection
        and to allow the query planner to cache execution plans across iterations.
        </p>
        <p>
        Indexes are created on all foreign keys and on the most frequently queried
        non-key columns (<code>country</code>, <code>is_active</code>,
        <code>created_at</code>, <code>status</code>, <code>category</code>).
        </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown(
        """
        <div class="method-section">
        <h4>Document Store Engine</h4>
        <p>
        The document store is a purpose-built, pure-Python in-memory engine.
        It was written from scratch rather than using an existing library (such as
        TinyDB or MongoMock) to provide full transparency and to avoid hidden
        optimisations that would bias the comparison.
        </p>
        <p><strong>Data structure:</strong> each collection is a Python
        <code>dict[str, dict]</code> keyed by <code>_id</code> (a UUID hex string).
        This provides O(1) document retrieval by <code>_id</code>.</p>
        <p><strong>Indexing:</strong> hash indexes are implemented as
        <code>dict[Any, set[str]]</code> mapping field values to sets of document IDs.
        Index hints are automatically applied when a query's top-level equality
        predicate matches an indexed field.</p>
        <p><strong>Query operators:</strong>
        <code>$eq</code>, <code>$ne</code>, <code>$gt</code>, <code>$gte</code>,
        <code>$lt</code>, <code>$lte</code>, <code>$in</code>, <code>$nin</code>,
        <code>$regex</code>, <code>$exists</code>, <code>$and</code>, <code>$or</code>.
        </p>
        <p><strong>Update operators:</strong>
        <code>$set</code>, <code>$unset</code>, <code>$inc</code>,
        <code>$push</code>, <code>$pull</code>.
        </p>
        <p><strong>Aggregation pipeline stages:</strong>
        <code>$match</code>, <code>$unwind</code>, <code>$group</code>,
        <code>$sort</code>, <code>$limit</code>, <code>$project</code>, <code>$skip</code>.
        </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

st.divider()

# ---------------------------------------------------------------------------
# Operations reference
# ---------------------------------------------------------------------------

st.subheader("Operations Reference")

ops_data = [
    {
        "Operation": "Bulk Insert",
        "Category": "Write",
        "SQL Implementation": "executemany() for users, products, orders, order_items",
        "NoSQL Implementation": "insert_many() with embedded items array in orders",
        "What it measures": "Ingestion throughput including index build cost",
    },
    {
        "Operation": "Point Query (by ID)",
        "Category": "Read",
        "SQL Implementation": "SELECT * FROM users WHERE id = ? (index seek)",
        "NoSQL Implementation": "find_one({'id': uid}) with hash index",
        "What it measures": "Single-record retrieval latency via primary index",
    },
    {
        "Operation": "Range Query (date)",
        "Category": "Read",
        "SQL Implementation": "SELECT * FROM orders WHERE created_at BETWEEN ? AND ?",
        "NoSQL Implementation": "find({'created_at': {'$gte': s, '$lte': e}})",
        "What it measures": "Range predicate evaluation (full scan in NoSQL, B-tree range in SQL)",
    },
    {
        "Operation": "Filtered Scan (country)",
        "Category": "Read",
        "SQL Implementation": "SELECT * FROM users WHERE country = ? AND is_active = 1",
        "NoSQL Implementation": "find({'country': c, 'is_active': 1})",
        "What it measures": "Compound predicate evaluation with one indexed and one unindexed field",
    },
    {
        "Operation": "Aggregation (revenue/category)",
        "Category": "Analytical",
        "SQL Implementation": "JOIN order_items + products, GROUP BY category, SUM/AVG",
        "NoSQL Implementation": "$match + $unwind items + Python dict accumulation + product map lookup",
        "What it measures": "Multi-collection aggregation; highlights embedded-document vs JOIN cost",
    },
    {
        "Operation": "JOIN / Lookup",
        "Category": "Analytical",
        "SQL Implementation": "SELECT ... FROM orders JOIN users ON user_id ORDER BY created_at DESC LIMIT 200",
        "NoSQL Implementation": "find orders (sorted) then batch-fetch users by user_id set",
        "What it measures": "Cross-entity relationship traversal",
    },
    {
        "Operation": "Single Update",
        "Category": "Write",
        "SQL Implementation": "UPDATE users SET email = ? WHERE id = ?",
        "NoSQL Implementation": "update_one({'id': uid}, {'$set': {'email': v}})",
        "What it measures": "Atomic single-document write with index maintenance",
    },
    {
        "Operation": "Bulk Update",
        "Category": "Write",
        "SQL Implementation": "UPDATE orders SET status = ? WHERE created_at BETWEEN ? AND ?",
        "NoSQL Implementation": "update_many({'created_at': {'$gte': s, '$lte': e}}, {'$set': {'status': v}})",
        "What it measures": "Full-collection scan with conditional mutation",
    },
    {
        "Operation": "Single Delete",
        "Category": "Write",
        "SQL Implementation": "DELETE FROM users WHERE id = ?",
        "NoSQL Implementation": "delete_one({'id': uid})",
        "What it measures": "Atomic delete with index cleanup",
    },
    {
        "Operation": "Full-text Search (LIKE)",
        "Category": "Read",
        "SQL Implementation": "SELECT * FROM users WHERE username LIKE '%an%'",
        "NoSQL Implementation": "find({'username': {'$regex': 'an'}})",
        "What it measures": "Linear scan with substring match (no FTS index on either engine)",
    },
]

import pandas as pd
ops_df = pd.DataFrame(ops_data)
st.dataframe(ops_df, use_container_width=True, hide_index=True)

st.divider()

# ---------------------------------------------------------------------------
# Limitations
# ---------------------------------------------------------------------------

st.subheader("Limitations and Scope")

st.markdown(
    """
    <div class="warning-box">
    <strong>Important caveats before citing these results:</strong><br>
    The benchmark measures single-threaded, in-process performance. Production databases
    operate in multi-threaded, multi-client environments where concurrency control,
    WAL management, and network overhead change the performance picture significantly.
    </div>
    """,
    unsafe_allow_html=True,
)

lim1, lim2 = st.columns(2)

with lim1:
    st.markdown(
        """
        **What this benchmark does NOT capture:**

        - Network round-trip latency (client-server architecture)
        - Multi-client concurrency and lock contention
        - Durability cost (fsync, replication lag)
        - Query plan cache warm-up in production systems
        - Compression and storage-layer optimisations
        - Connection pooling overhead
        - Production-grade document stores (MongoDB, Couchbase)
          employ B-tree or WiredTiger storage engines with significantly
          different performance characteristics than this Python implementation
        """
    )

with lim2:
    st.markdown(
        """
        **What the results are useful for:**

        - Understanding the algorithmic complexity of each operation type
          in the respective paradigm
        - Identifying which access patterns are structurally favoured by
          relational vs document models
        - Evaluating the cost of schema design choices (embedded arrays vs
          normalised tables, indexed vs unindexed fields)
        - Comparing relative performance across operation categories
          (Read vs Write vs Analytical)
        - Demonstrating the trade-offs involved in the JOIN vs embedded-document
          decision at design time
        """
    )

st.divider()

# ---------------------------------------------------------------------------
# Reproducibility
# ---------------------------------------------------------------------------

st.subheader("Reproducibility")

st.markdown(
    """
    All results are deterministic given the same inputs:

    | Input | Effect |
    |-------|--------|
    | Random seed | Controls Faker data generation and per-run ID sampling |
    | Dataset scale preset | Determines table/collection sizes |
    | Iterations | Controls how many timed runs feed the statistics |
    | Python version | CPython 3.11+ recommended; PyPy may show different characteristics |

    To reproduce a specific result, set the same seed and scale on the Benchmark Runner page.
    The warm-up run is always the first iteration and is excluded regardless of iteration count.
    """
)

st.divider()

# ---------------------------------------------------------------------------
# References
# ---------------------------------------------------------------------------

st.subheader("Further Reading")

st.markdown(
    """
    - Stonebraker, M. (2010). *SQL databases v. NoSQL databases*. CACM 53(4).
    - Cattell, R. (2011). *Scalable SQL and NoSQL data stores*. SIGMOD Record 39(4).
    - Abadi, D. et al. (2019). *The Seattle Report on Database Research*. SIGMOD Record 48(4).
    - SQLite documentation — [https://www.sqlite.org/optoverview.html](https://www.sqlite.org/optoverview.html)
    - MongoDB Query Operators — [https://www.mongodb.com/docs/manual/reference/operator/query/](https://www.mongodb.com/docs/manual/reference/operator/query/)
    - Kleppmann, M. (2017). *Designing Data-Intensive Applications*. O'Reilly Media. Chapter 2.
    """
)
