# Benchmark Results (v7)

This report covers tests S1 through S4 following the migration of the
Wikipedia ZIM crawler to a new deployment environment. Unlike previous
versions, v7 introduces no algorithmic optimizations. The report compares
the two deployment environments and evaluates the resulting changes in
performance relative to v6. Raw measurements are recorded in
[results.csv](results.csv).

## Deployment Environments

| Component | v0-v6 Environment | v7+ Environment |
|---|---|---|
| **Processor** | | |
| Model | Intel Core i5-10300H | Intel Core Ultra 9 275HX |
| Physical cores | 4 | 24 (8P + 16E) |
| Threads | 8 | 24 |
| Base frequency (GHz) | 2.50 | 2.70 (P-core) |
| Maximum turbo frequency (GHz) | 4.50 | 5.40 |
| L3 cache (MiB) | 8 | 36 |
| Base power (W) | 45 | 55 |
| **Memory** | | |
| Capacity | 8 GiB | 32 GiB |
| Technology | DDR4 | DDR5 |
| Configured transfer rate (MT/s) | 2,933 | 5,600 |
| Populated 64-bit channels (inferred) | 1 | 2 |
| Theoretical bandwidth (GB/s) | 23.46 | 89.60 |
| **Storage** | | |
| Capacity | 256 GB | 2 TB |
| Interface | PCIe 3.0 NVMe | PCIe 4.0 NVMe |
| Rated sequential read throughput (MB/s) | 3,050 | 7,100 |
| Rated sequential write throughput (MB/s) | 1,550 | 6,000 |
| Rated random read (IOPS) | 270,000 | 1,000,000 |
| Rated random write (IOPS) | 335,000 | 1,000,000 |
| **Software** | | |
| Python | 3.9.6 | 3.14.0 |
| SQLite | 3.35.5 | 3.50.4 |
| libzim | 3.7.0 | 4.1.0 |
| lxml | 6.1.3 | 6.2.1 |
| SQLAlchemy | 2.0.55 | 2.1.9 |

## Results

### Total Execution Time

| Test | v6 elapsed (s) | v7 elapsed (s) | Time savings |
|---|---:|---:|---:|
| S1 | 106.48 | 57.72 | 45.79% |
| S2 | 3,548.19 | 1,333.07 | 62.43% |
| S3 | 238.38 | 90.54 | 62.02% |
| S4 | 5,829.21 | 2,295.42 | 60.62% |

### ZIM Operations

| Test | v6 operations | v7 operations | v6 ZIM time (s) | v7 ZIM time (s) | Time savings |
|---|---:|---:|---:|---:|---:|
| S1 | 41,669 | 41,693 | 97.65 | 48.50 | 50.34% |
| S2 | 1,353,850 | 1,353,309 | 3,176.08 | 1,019.56 | 67.90% |
| S3 | 97,054 | 97,044 | 220.34 | 72.08 | 67.29% |
| S4 | 2,261,613 | 2,261,520 | 5,067.29 | 1,619.31 | 68.04% |

### SQL Operations

| Test | v6 transaction time (s) | v7 transaction time (s) | Transaction time savings |
|---|---:|---:|---:|
| S1 | 3.60 | 3.18 | 11.58% |
| S2 | 177.44 | 130.28 | 26.58% |
| S3 | 8.30 | 8.42 | -1.51% |
| S4 | 341.83 | 242.40 | 29.09% |

### HTML Parsing

| Test | v6 parse time (s) | v7 parse time (s) | Time savings |
|---|---:|---:|---:|
| S1 | 1.72 | 1.03 | 39.90% |
| S2 | 78.63 | 41.18 | 47.62% |
| S3 | 3.37 | 1.81 | 46.16% |
| S4 | 168.26 | 89.25 | 46.96% |

### Peak Python Memory

| Test | v6 peak (MiB) | v7 peak (MiB) | Reduction |
|---|---:|---:|---:|
| S1 | 25.44 | 15.59 | 38.71% |
| S2 | 129.19 | 110.89 | 14.17% |
| S3 | 27.01 | 17.35 | 35.77% |
| S4 | 221.16 | 189.28 | 14.41% |

## Analysis

### Effect of the Deployment Environment Migration

The migration reduced elapsed time by 45.79% to 62.43% across the four tests. Performance improved substantially in ZIM operations and HTML parsing, while improvements in SQL transaction time were more modest.

ZIM operation counts changed by less than 0.06% in every test, indicating that the performance gains resulted predominantly from executing the existing workload more efficiently.

### ZIM Performance

ZIM execution time fell by 50.34% to 68.04% across the four tests, with the largest absolute reductions occurring in S2 and S4.

Improved storage throughput and access latency can reduce the cost of retrieving compressed clusters from the archive. Greater RAM capacity allows the operating system to cache a larger portion of the archive, potentially reducing physical storage accesses, while increased memory bandwidth can accelerate the movement of compressed and decompressed data.

The newer processor can reduce the cost of entry lookup, metadata processing, and cluster decompression.

Changes in libzim and its Python bindings may also affect lookup efficiency, cache management, decompression, and data transfer between C++ and Python.

These factors are interdependent, and the benchmark measurements do not isolate their individual contributions.

### Database and Parsing Performance

SQL transaction time fell by 11.58% in S1, 26.58% in S2, and 29.09% in S4, while increasing by 1.51% in S3. Faster storage I/O may account for part of these improvements. SQLite 3.48.0 introduced more efficient processing of large VALUES clauses, and SQLAlchemy 2.1 moved SQL cache-key generation into Cython. Both changes are relevant to the crawler's batched database operations.

HTML parsing time fell by 39.90% to 47.62% across the four tests. Improvements in processor performance and memory bandwidth may have contributed to these reductions.

### Memory Utilization

Peak Python memory fell by 14.17% to 38.71% across the four tests. CPython 3.11 introduced more compact dictionaries with string keys and smaller execution frames, while CPython 3.12 reduced the memory footprint of string objects.

These changes are particularly relevant to the crawler's extensive use of article path strings and dictionary-based caches.

The measurements reflect allocations tracked by tracemalloc rather than total process memory consumption.

### Remaining Bottlenecks

Despite the substantial reduction in ZIM execution time, ZIM operations remain the largest measured cost, accounting for 70.55% to 84.02% of elapsed time across the four tests.

Further optimization should investigate the individual costs of path lookup, redirect resolution, and content retrieval to determine where additional savings can be achieved.

### Measurement Limitations

The migration involved simultaneous changes to hardware, the Python
runtime, and software dependencies. The measurements therefore do not
isolate the performance contribution of individual components.

Filesystem cache conditions were not independently controlled across
the two environments. Furthermore, each benchmark configuration has
only one recorded measurement, leaving run-to-run variability
unquantified.

## Conclusion

The deployment migration reduced total benchmark suite runtime by 61.15%. ZIM operations accounted for most of the observed savings and remain the primary target for further optimization.

Version v7 establishes the performance baseline for subsequent optimizations in the new deployment environment.