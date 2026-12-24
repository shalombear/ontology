# Wikipedia ZIM Knowledge Graph Crawler

This is a Python-based system for extracting Wikipedia article relationships from an offline ZIM archive and constructing a persistent directed knowledge graph in SQLite.

## Overview

This project explores the construction of navigable knowledge graphs from Wikipedia's internal hyperlink structure.

The system scans the ZIM archive, extracts internal article relationships, resolves redirects, and stores the resulting directed graph in a SQLite database.

Article extraction is performed concurrently, with database writes grouped into batches.

## Benchmarking

The project uses Airspeed Velocity (ASV) for reproducible performance benchmarking across Git revisions.

The benchmarking subsystem measures total crawler wall time.

Each benchmark begins with a freshly initialized database and scans the entire ZIM archive.

Historical BFS benchmark results and optimization reports for v0 through v11 are preserved under `benchmarks/archive`.

## Architecture

The project consists of two core Python modules and a separate benchmarking subsystem.

### `runscript.py`

Implements the archive-scanning workflow through three classes:

- `ZimReader`: Manages ZIM archive access, application plugs, path resolution, redirect detection, and HTML link extraction using Selectolax with the Lexbor backend.
- `GraphStore`: Manages graph persistence, article ID caching, transaction batching, and error recording.
- `ArchiveScanner`: Coordinates archive iteration, concurrent article extraction, batch assembly, and database persistence through a dedicated writer thread.

The scanning workflow proceeds as follows:

1. Open the Wikipedia ZIM archive and initialize the path-resolution cache.
2. Load application plugs and identify articles covered by database plugs.
3. Iterate through eligible archive entries in efficient archive order.
4. Concurrently extract internal article links.
5. Normalize link destinations and resolve redirects.
6. Submit completed batches to a bounded queue for database persistence by a dedicated writer thread.
7. Record unresolved paths and unavailable articles in the database.

### `database.py`

Defines the SQLite database connection and relational schema using SQLAlchemy.

The database contains three tables:

| Table | Purpose |
|---|---|
| `articles` | Stores unique article paths, database identifiers, and associated ZIM entry identifiers. |
| `edges` | Stores directed parent-child article relationships. |
| `crawl_errors` | Records unresolved article paths and unavailable ZIM articles, with deduplication and occurrence counting. |

The module also loads predefined article relationships during database initialization to compensate for missing or incorrect ZIM content.

### Benchmarking subsystem

- `asv.conf.json`: Configures Airspeed Velocity (ASV).
- `benchmarks/bench_crawl.py`: Defines the ASV benchmark metrics.
- `benchmarks/runner.py`: Initializes the database, executes the crawler, and measures total wall time.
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
    │   ├── runner.py
    │   ├── results/
    │   │   ├── v12_benchmark_results.md
    │   │   ├── v13_benchmark_results.md
    │   │   └── v14_benchmark_results.md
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
- Selectolax 1.0.2

### Benchmarking

- Airspeed Velocity (ASV) 0.6.6

## Current Status

Archive-wide article extraction, concurrent processing, batched graph persistence through a dedicated writer thread, and error recording have been implemented.


## Current Limitations

Errors recorded in the database remain to be addressed.

## Development Roadmap

1. Address recorded extraction errors through corrective plugs.
2. Transition graph storage from SQLite to Neo4j.