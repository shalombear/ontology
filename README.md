# Wikipedia ZIM Knowledge Graph Crawler

This is a Python-based system for extracting Wikipedia article relationships from an offline ZIM archive and constructing a persistent directed knowledge graph in SQLite.

## Overview

This project explores the construction of navigable knowledge graphs from Wikipedia's internal hyperlink structure.

The system scans the ZIM archive, extracts internal article relationships, resolves redirects, and stores the resulting directed graph in a SQLite database.

Article extraction is performed concurrently, with database writes grouped into batches.

## Benchmarking

The project uses Airspeed Velocity (ASV) for reproducible performance benchmarking across Git revisions.

The benchmarking subsystem measures:

- Archive scanning and total crawler execution time.
- User and system CPU time.
- Peak process working-set memory.
- Database size.
- Net article and edge counts.
- Extracted article and edge counts.
- Database write time.
- Extraction wait time.

Each benchmark begins with a freshly initialized database and scans the entire ZIM archive.

Historical BFS benchmark results and optimization reports for v0 through v11 are preserved under `benchmarks/archive`.

## Architecture

The project consists of two core Python modules and a separate benchmarking subsystem.

### `runscript.py`

Implements the archive-scanning workflow through three classes:

- `ZimReader`: Manages ZIM archive access, application plugs, path resolution, redirect detection, and HTML link extraction.
- `GraphStore`: Manages graph persistence, article ID caching, transaction batching, and error recording.
- `ArchiveScanner`: Coordinates archive iteration, concurrent article extraction, and batched database writes.

The scanning workflow proceeds as follows:

1. Open the Wikipedia ZIM archive and initialize the path-resolution cache.
2. Load application plugs and identify articles covered by database plugs.
3. Iterate through eligible archive entries in efficient archive order.
4. Concurrently extract internal article links.
5. Normalize link destinations and resolve redirects.
6. Persist articles and directed relationships in batches.
7. Record unresolved paths and unavailable articles in the database.
8. Report extraction and performance metrics.

### `database.py`

Defines the SQLite database connection and relational schema using SQLAlchemy.

The database contains three tables:

| Table | Purpose |
|---|---|
| `articles` | Stores unique article paths and their database identifiers. |
| `edges` | Stores directed parent-child article relationships. |
| `crawl_errors` | Records unresolved article paths and unavailable ZIM articles, with deduplication and occurrence counting. |

The module also loads predefined article relationships during database initialization to compensate for missing or incorrect ZIM content.

### Benchmarking subsystem

- `asv.conf.json`: Configures Airspeed Velocity (ASV).
- `benchmarks/bench_crawl.py`: Defines the ASV benchmark metrics.
- `benchmarks/runner.py`: Manages database initialization, archive scanning, and performance measurement.
- `benchmarks/process_metrics.py`: Retrieves CPU time and peak memory usage through native Windows APIs.
- `benchmarks/results/extract_results.ps1`: Converts ASV benchmark results into Markdown tables.
- `runtest.ps1`: Coordinates benchmark execution and results extraction.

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
    │   ├── bench_crawl.py
    │   ├── process_metrics.py
    │   ├── runner.py
    │   ├── results/
    │   │   └── extract_results.ps1
    │   └── archive/
    ├── database.py
    ├── runscript.py
    ├── runtest.ps1
    └── README.md
```

The Wikipedia ZIM archive and SQLite database reside outside the Git repository and are not version-controlled.

Historical benchmark measurements and optimization reports are preserved in `benchmarks/archive/`.

## Requirements

- Python 3.14
- SQLAlchemy 2.1.9
- libzim 4.1.0
- lxml 6.2.1

### Benchmarking

- Airspeed Velocity (ASV) 0.6.6

The benchmarking subsystem currently requires Windows for native process performance measurement.

## Current Status

Archive-wide article extraction, concurrent processing, batched graph persistence, and error recording have been implemented.

The ASV benchmarking subsystem has been adapted to the archive-scanning architecture.

## Current Limitations

- Functional correctness has not been comprehensively validated.
- Automated recovery from ZIM content errors remains limited.
- Benchmark measurements have not been repeated to assess variability.
- Full-archive resource requirements and performance remain to be established.

## Development Roadmap

1. Identify and optimize remaining performance bottlenecks.
2. Improve error classification and recovery.
3. Incorporate archive-versioned ZIM entry identifiers.
4. Validate full-archive extraction and persistence.
5. Establish reproducible functional tests.
6. Establish baseline performance and assess benchmark variability.
7. Transition graph storage to Neo4j.