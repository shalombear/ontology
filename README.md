# Wikipedia ZIM Knowledge Graph Crawler

This is a Python-based crawler for extracting Wikipedia article relationships from an offline ZIM archive and constructing a persistent knowledge graph using breadth-first search (BFS).

## Overview

This project explores the construction of navigable knowledge graphs from Wikipedia's internal hyperlink structure.

Starting from a specified Wikipedia article, the crawler traverses internal links breadth-first, identifies related articles, and stores the resulting directed graph in a SQLite database.

The architecture supports multiple independent seed articles, configurable traversal depths, and reuse of previously extracted article relationships.

## Benchmarking

The project is transitioning to Airspeed Velocity (ASV) for reproducible
performance benchmarking across Git revisions.

The benchmarking subsystem measures:

- Elapsed execution time.
- User and system CPU time.
- Peak process working-set memory.
- Database size.
- Net article and edge counts.

Each workload begins with a freshly initialized database.

Historical benchmark results and optimization reports for v0 through v10
are preserved under `benchmarks/archive/`.

## Architecture

The project consists of two core Python modules and a separate benchmarking subsystem.

### `runscript.py`

Implements the crawling workflow through three classes:

- `ZimReader`: Manages ZIM archive access, application plugs, path resolution, redirect detection, and HTML link extraction.
- `GraphStore`: Manages database queries, graph persistence, traversal state, and transaction batching.
- `Crawler`: Coordinates breadth-first traversal and concurrent article extraction.

The crawling workflow proceeds as follows:

1. Open the Wikipedia ZIM archive and initialize the path-resolution cache.
2. Accept a seed article and maximum traversal depth.
3. Resolve the seed article and initialize its traversal state.
4. Traverse articles breadth-first, reusing previously stored relationships where available.
5. Concurrently extract internal links from unscanned articles.
6. Normalize link destinations and resolve redirects.
7. Persist article relationships and update traversal state.
8. Record unresolved paths and unavailable articles in the database.

### `database.py`

Defines the SQLite database connection and relational schema using SQLAlchemy.

The database contains five tables:

| Table | Purpose |
|---|---|
| `articles` | Stores unique article paths and scanning status. |
| `edges` | Stores directed parent-child article relationships. |
| `seeds` | Registers traversal seeds and their maximum depths. |
| `seed_nodes` | Tracks article discovery depth and expansion state for each seed. |
| `crawl_errors` | Records unresolved article paths and unavailable ZIM articles, with deduplication and occurrence counting. |

Article relationships are stored globally, while traversal depth and expansion status are maintained independently for each seed.

This design permits overlapping crawls without unnecessarily repeating previously completed article extraction.

The module provides a mechanism for loading predefined article relationships at database initialization to compensate for missing or incorrect ZIM content.

### Benchmarking subsystem

- `asv.conf.json`: Configures Airspeed Velocity (ASV).
- `benchmarks/workloads.py`: Defines benchmark seeds and traversal depths.
- `benchmarks/runner.py`: Manages database initialization, crawler execution, and external performance measurement.
- `benchmarks/process_metrics.py`: Retrieves CPU time and peak memory usage through native Windows APIs.

## Project Structure

```text
projects/
├── data/
│   ├── wiki/
│   │   └── wikipedia_en_all_nopic_2026-06.zim
│   └── db/
│       └── wikipull.db
└── ontology/
    ├── .gitignore
    ├── asv.conf.json
    ├── app_plugs/
    ├── db_plugs/
    ├── benchmarks/
    │   ├── __init__.py
    │   ├── process_metrics.py
    │   ├── runner.py
    │   ├── workloads.py
    │   └── archive/
    │       └── v0-v10/
    │           ├── results.csv
    │           ├── v0_benchmark_results.md
    │           ├── v1_benchmark_results.md
    │           ├── v2_benchmark_results.md
    │           ├── v3_benchmark_results.md
    │           ├── v4_benchmark_results.md
    │           ├── v5_benchmark_results.md
    │           ├── v6_benchmark_results.md
    │           ├── v7_benchmark_results.md
    │           ├── v8_benchmark_results.md
    │           ├── v9_benchmark_results.md
    │           └── benchmark_results.md
    ├── database.py
    ├── runscript.py
    └── README.md
```

The Wikipedia ZIM archive and SQLite database reside outside the Git repository and are not version-controlled.

Historical benchmark measurements and optimization reports are preserved in `benchmarks/archive/v0-v10/`.

## Requirements

- Python 3.14
- SQLAlchemy 2.1.9
- libzim 4.1.0
- lxml 6.2.1

### Benchmarking

- Airspeed Velocity (ASV) 0.6.6

The benchmarking subsystem currently requires Windows for native process performance measurement.

## Current Status

Core extraction, traversal, persistence, and error logging have been implemented.

Comparative benchmarking through v10 is complete. Initial cold-crawl tests at depth 5 have been completed, and evaluation at depth 6 is underway.

A new ASV-based benchmarking subsystem is under development.

## Current Limitations

- Functional correctness has not been comprehensively validated.
- Automated recovery from ZIM content errors remains limited.
- Benchmark measurements have not been repeated to assess variability.
- Scalability at greater traversal depths requires further evaluation.
- Performance across overlapping seed graphs and previously populated databases requires further evaluation.

## Development Roadmap

1. Complete and validate the ASV benchmarking subsystem.
2. Establish reproducible functional tests.
3. Evaluate scalability at greater traversal depths.
4. Improve error classification and recovery.
5. Evaluate and optimize warm crawls and overlapping seed graphs.
6. Assess benchmark variability and identify remaining performance bottlenecks.
7. Investigate alternative graph storage and query architectures where justified.