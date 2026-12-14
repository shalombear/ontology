# Wikipedia ZIM Knowledge Graph Crawler

This is a Python-based crawler for extracting Wikipedia article relationships from an offline ZIM archive and constructing a persistent knowledge graph using breadth-first search (BFS).

## Overview

This project explores the construction of navigable knowledge graphs from Wikipedia's internal hyperlink structure.

Starting from a specified Wikipedia article, the crawler traverses internal links breadth-first, identifies related articles, and stores the resulting directed graph in a SQLite database.

The architecture supports multiple independent seed articles, configurable traversal depths, and reuse of previously extracted article relationships.

Implemented optimizations include path-resolution caching, direct HTML parsing with `lxml`, single-pass link extraction that skips excluded HTML subtrees, batched and sorted database insertions, reusable UPSERT statements, elimination of redundant writes, `WITHOUT ROWID` tables for composite primary keys, and SQLite page-cache and page-size tuning.
## Features

- Offline Wikipedia article extraction from ZIM archives.
- Breadth-first traversal with configurable seed article and depth.
- Internal hyperlink extraction and deduplication, with filtering of navigational elements, references, and other non-content HTML.
- Wikipedia redirect resolution, including HTML meta-refresh redirects.
- Persistent article and directed-edge storage in SQLite.
- Support for overlapping seed graphs with independent discovery-depth and expansion tracking.
- Reuse of previously extracted article relationships.
- Persistent logging of unresolved article paths and unavailable ZIM articles, with deduplication and occurrence counting.
 
## Benchmarking

- Performance instrumentation for ZIM operations, HTML parsing, link processing, and database operations.
- Tracking of traversal counts, database cache usage, execution time, peak Python memory allocation, and database size.
- Automated benchmark execution with controlled database resets.
- CSV recording of benchmark measurements, test identifiers, and optimization versions.
- Automated cross-version analysis comparing each version with both the original baseline and its immediate predecessor.

## Architecture

The project consists of two Python modules, a Windows batch script, and a PowerShell benchmark analyzer:

### `runscript.py`

Implements the crawling workflow through four classes:

- `Benchmark`: Collects, aggregates, and records performance measurements.
- `ZimReader`: Manages ZIM archive access, application plugs, path resolution, redirect detection, and HTML link extraction.
- `GraphStore`: Manages database queries, article identifiers, graph persistence, traversal state, and transaction batching.
- `Crawler`: Coordinates breadth-first traversal and article expansion.

The crawling workflow proceeds as follows:

1. Open the Wikipedia ZIM archive and initialize the path-resolution cache with application plugs.
2. Accept a seed article, maximum traversal depth, and optional benchmark version and test identifier.
3. Resolve the seed article and initialize its traversal state.
4. Traverse articles breadth-first, retrieving stored relationships and article identifiers in batches.
5. For unscanned articles, parse the HTML with `lxml`, locate the article container with XPath, and collect internal links in a single traversal that skips excluded HTML subtrees.
6. Resolve link destinations using cached paths, native ZIM redirects, and size-based meta-refresh detection.
7. Persist newly extracted article relationships in batches and update discovery depth and expansion status for the current seed.
8. Buffer unresolved article paths and unavailable article records during extraction, and persist them within existing database batch transactions.
9. Collect performance metrics throughout execution and append the benchmark measurements to the results CSV upon completion.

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

The module also loads database plugs at initialization, inserting article paths and predefined relationships to compensate for missing or incorrect ZIM content.

The `edges` and `seed_nodes` tables use SQLite's `WITHOUT ROWID` storage architecture to reduce redundant index maintenance and database size.

SQLite is configured with a 4 GiB page cache and a 16 KiB database page size to accommodate larger traversal workloads.

### `runtest.bat`

Automates the benchmark suite across multiple traversal configurations.

1. Accept an optimization version identifier or retrieve the current Git commit hash.
2. Run the configured benchmark cases.
3. Reset the SQLite database between independent test cases.
4. Preserve database state between consecutive crawls within paired tests.
5. Pass the version and test identifier to `runscript.py`.
6. Stop execution if a test fails.

### `analyze_benchmarks.ps1`

Analyzes benchmark measurements collected in
`benchmarks/archive/results.csv`.

1. Read benchmark results across optimization versions.
2. Match executions by test identifier.
3. Compare each version against the v0 baseline.
4. Compare each version against its immediate predecessor.
5. Calculate absolute measurements and percentage changes.
6. Report missing test results and reject duplicate records.
7. Generate `benchmarks/archive/benchmark_results.md`.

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
    ├── analyze_benchmarks.ps1
    ├── benchmarks/
    │   ├── results.csv
    │   ├── v0_benchmark_results.md
    │   ├── v1_benchmark_results.md 
    │   ├── v2_benchmark_results.md
    │   ├── v3_benchmark_results.md  
    │   ├── v4_benchmark_results.md
    │   ├── v5_benchmark_results.md
    │   ├── v6_benchmark_results.md
    │   ├── v7_benchmark_results.md
    │   ├── v8_benchmark_results.md
    │   ├── v9_benchmark_results.md
    │   └── benchmark_results.md
    ├── database.py
    ├── runscript.py
    ├── runtest.bat
    ├── app_plugs/
    ├── db_plugs/
    └── README.md
```

The Wikipedia ZIM archive and SQLite database reside outside the Git repository and are not version-controlled.

Benchmark findings and optimization decisions are documented in version-specific reports under `benchmarks/`. The analyzer generates `benchmarks/archive/benchmark_results.md` from the recorded measurements.

## Requirements

- Python 3.14
- SQLAlchemy 2.1.9
- libzim 4.1.0
- lxml 6.2.1

## Current Status

Core extraction, traversal, persistence, error logging, performance instrumentation, automated benchmark execution, and comparative benchmark analysis have been implemented.

Comparative benchmarking for S1 through S4 is complete through v9. Cold-crawl database optimization is provisionally complete, with subsequent optimization efforts focused on ZIM access and link processing.

The project remains under active development and is not considered production-ready.

## Current Limitations

- Functional correctness has not been comprehensively validated.
- Repeated benchmark measurements are needed to establish statistical significance.
- Error logging has been implemented, but error classification and automated recovery require further development.
- ZIM access and link processing remain the dominant performance bottlenecks.
- Scalability at greater traversal depths remains to be established.
- Performance across overlapping seed graphs and previously populated databases requires further evaluation.

## Development Roadmap

1. Optimize ZIM access, path resolution, and link processing.
2. Establish reproducible functional tests.
3. Improve error classification and recovery.
4. Evaluate scalability at greater traversal depths.
5. Optimize warm crawls and reuse of previously extracted article relationships.
6. Repeat benchmark measurements to assess variability and validate performance improvements.
7. Investigate alternative graph storage and query architectures where justified by benchmark results.