# NoSQL vs SQL Benchmark Suite

A systematic, in-process performance comparison between a **relational engine** (SQLite) and a **document-oriented engine** (custom in-memory document store) across a realistic e-commerce workload.

---

## Overview

This project benchmarks ten distinct database operations — ranging from bulk inserts and indexed point queries to multi-table aggregations and full-text searches — and presents the results through a professional Streamlit dashboard with interactive Plotly visualisations.

Both engines operate entirely in memory, eliminating disk I/O as a confounding variable and isolating paradigm-level algorithmic differences.

---

## Features

- **10 benchmarked operations** covering the full CRUD spectrum and analytical workloads
- **Statistically rigorous protocol** — warm-up run excluded, mean / p95 / std reported per operation
- **Four dataset scale presets** from 500 to 5 000 users and up to 20 000 orders
- **Custom document store engine** with MongoDB-compatible query operators, update operators, and aggregation pipeline — implemented from scratch for full transparency
- **Interactive Query Explorer** — run raw SQL and JSON-based document queries side-by-side
- **Six chart types** — grouped bar, speedup ratio, box plot, radar, heatmap, p95 tail latency
- **CSV export** of raw timing data

---

## Tech Stack

| Component | Library / Version |
|-----------|-------------------|
| UI framework | Streamlit >= 1.32 |
| Relational engine | SQLite (stdlib `sqlite3`) |
| Document engine | Custom pure-Python implementation |
| Data generation | Faker >= 22 |
| Visualisation | Plotly >= 5.18 |
| Data manipulation | Pandas >= 2.2, NumPy >= 1.26 |

---

## Project Structure

```
nosql-vs-sql-benchmark/
├── app.py                        # Home page / overview
├── requirements.txt
├── .streamlit/
│   └── config.toml               # Dark theme configuration
├── src/
│   ├── benchmarks/
│   │   └── runner.py             # Benchmark orchestration and result containers
│   ├── database/
│   │   ├── sql_client.py         # SQLite wrapper
│   │   └── nosql_client.py       # Document store engine + client
│   ├── data/
│   │   └── generator.py          # Faker-based e-commerce dataset generator
│   └── visualization/
│       └── charts.py             # Plotly chart builders
└── pages/
    ├── 1_Benchmark_Runner.py     # Configure and run benchmarks
    ├── 2_Results_Analysis.py     # Charts and statistical tables
    ├── 3_Query_Explorer.py       # Interactive SQL and document queries
    └── 4_Methodology.py          # Experimental design and limitations
```

---

## Getting Started

### Prerequisites

- Python 3.10 or later
- pip

### Installation

```bash
git clone https://github.com/manpatell/nosql-vs-sql-benchmark.git
cd nosql-vs-sql-benchmark
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### Running the App

```bash
streamlit run app.py
```

The app opens at `http://localhost:8501`.

---

## Benchmark Protocol

1. A synthetic e-commerce dataset is generated with [Faker](https://faker.readthedocs.io) using a configurable random seed.
2. Both engines are initialised with identical data before each operation family.
3. Each operation is executed *N + 1* times; the first run is discarded as a warm-up.
4. Timing uses `time.perf_counter()` for sub-microsecond resolution.
5. Results report mean, median, standard deviation, min, max, and p95 latency in milliseconds.

### Dataset Domain — E-commerce

| Entity | SQL | NoSQL |
|--------|-----|-------|
| Users | `users` table | `users` collection |
| Products | `products` table | `products` collection |
| Orders | `orders` + `order_items` tables (normalised) | `orders` collection with embedded `items` array |

The embedded-document pattern in the NoSQL model is used for the order-items relationship, demonstrating the key schema design trade-off between the two paradigms.

---

## Interpreting Results

- **SQL advantages** are typically most pronounced in multi-table aggregations and JOIN-heavy queries, where the query planner can exploit B-tree indexes and compiled execution plans.
- **Document store advantages** emerge in point queries with direct index hits, and in workloads that map closely to the embedded-document structure (avoiding cross-collection lookups).
- The in-process, single-threaded nature of this benchmark means results should not be extrapolated directly to production deployments with network overhead, connection pooling, or multi-client concurrency.

See the **Methodology** page in the app for a full discussion of scope and limitations.

---

## License

MIT
