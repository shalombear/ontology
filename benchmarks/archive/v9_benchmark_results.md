# Benchmark Results (v9)

This report covers tests S1 through S4 for database optimizations implemented following v8, including increased transaction batch sizes, ordered insertions, reusable UPSERT statements, and changes to SQLite storage and cache configuration. The report compares v9 with v8 and examines the results of intermediate optimization experiments. Raw measurements are recorded in [results.csv](results.csv).

## Results

### Total Execution Time

| Test | v8 elapsed (s) | v9 elapsed (s) | Time savings |
|---|---:|---:|---:|
| S1 | 15.18 | 10.80 | 28.81% |
| S2 | 595.36 | 380.78 | 36.04% |
| S3 | 32.05 | 25.17 | 21.46% |
| S4 | 1,186.43 | 781.95 | 34.09% |

### SQL Reads

| Test | v8 read calls | v9 read calls | Call reduction | v8 read time (s) | v9 read time (s) | Time reduction |
|---|---:|---:|---:|---:|---:|---:|
| S1 | 11 | 7 | 36.36% | 0.133 | 0.099 | 25.52% |
| S2 | 360 | 93 | 74.17% | 5.455 | 4.105 | 24.75% |
| S3 | 19 | 9 | 52.63% | 0.291 | 0.337 | -15.52% |
| S4 | 817 | 201 | 75.40% | 8.663 | 6.552 | 24.37% |

### SQL Writes

| Test | v8 write calls | v9 write calls | Call reduction | v8 write time (s) | v9 write time (s) | Time reduction |
|---|---:|---:|---:|---:|---:|---:|
| S1 | 33 | 18 | 45.45% | 3.451 | 0.574 | 83.36% |
| S2 | 1,473 | 309 | 79.02% | 138.997 | 31.527 | 77.32% |
| S3 | 68 | 25 | 63.24% | 7.834 | 1.826 | 76.70% |
| S4 | 3,318 | 584 | 82.40% | 229.656 | 59.737 | 73.99% |

### SQL Transaction Time

| Test | v8 transaction time (s) | v9 transaction time (s) | Saved vs. v8 (s) | Reduction from v8 |
|---|---:|---:|---:|---:|
| S1 | 3.660 | 0.697 | 2.963 | 80.96% |
| S2 | 159.077 | 37.208 | 121.869 | 76.61% |
| S3 | 8.323 | 2.220 | 6.103 | 73.33% |
| S4 | 273.685 | 70.085 | 203.600 | 74.39% |

### Peak Python Memory

| Test | v8 peak (MiB) | v9 peak (MiB) | Increase (MiB) | Increase from v8 |
|---|---:|---:|---:|---:|
| S1 | 14.19 | 16.94 | 2.75 | 19.39% |
| S2 | 109.62 | 128.42 | 18.80 | 17.15% |
| S3 | 17.37 | 28.55 | 11.19 | 64.41% |
| S4 | 189.69 | 209.39 | 19.70 | 10.39% |

### Database Size

| Test | v8 size (bytes) | v9 size (bytes) | Reduction from v8 |
|---|---:|---:|---:|
| S1 | 2,412,544 | 1,654,784 | 31.41% |
| S2 | 109,899,776 | 61,718,528 | 43.84% |
| S3 | 5,906,432 | 3,850,240 | 34.81% |
| S4 | 210,477,056 | 111,951,872 | 46.81% |

### Share of Elapsed Time (v9)

| Test | ZIM | HTML parsing | Link processing | SQL transactions |
|---|---:|---:|---:|---:|
| S1 | 52.42% | 7.24% | 81.20% | 6.45% |
| S2 | 42.66% | 10.09% | 71.43% | 9.77% |
| S3 | 46.60% | 7.69% | 77.32% | 8.82% |
| S4 | 37.19% | 10.37% | 70.08% | 8.96% |

Link processing includes some ZIM operations, so the percentages overlap.

### Elapsed Time per Edge

| Test | Edges processed | v8 elapsed per edge (ms) | v9 elapsed per edge (ms) |
|---|---:|---:|---:|
| S1 | 36,693 | 0.4136 | 0.2944 |
| S2 | 2,064,599 | 0.2884 | 0.1844 |
| S3 | 86,122 | 0.3722 | 0.2923 |
| S4 | 4,251,742 | 0.2790 | 0.1839 |

## Analysis

### Effect of Increased Transaction Batch Sizes

Version v9 increases the transaction batch limits from 64 to 1,024 parent articles and from 7,500 to 120,000 edges. Larger batches reduce the frequency of SQL statement executions and transaction commits.

Across the four tests, SQL read calls fell by 74.32% and write calls by 80.87%. The larger batches also allow article identifiers and pending graph relationships to be processed collectively.

These reductions are consistent with the increased batch limits, although the benchmark results do not isolate their contribution to the overall reduction in SQL transaction time.

### Effect of Ordered Database Insertions

Version v9 sorts article paths before inserting new articles and sorts edges by parent and child identifiers before inserting graph relationships. These insertion orders correspond to the respective database index keys.

Ordered insertions improve locality when accessing B-tree pages and can reduce the frequency of page splits and cache misses, particularly during large batch insertions.

The benchmark results do not isolate the performance contribution of ordered insertions from the other database optimizations introduced in v9.

### Reusable UPSERT Statements

Version v9 constructs the UPSERT statement for `seed_nodes` once and reuses it across transactions. Previously, the crawler constructed a new statement for each batch.

Reusing the statement eliminates repeated SQLAlchemy statement construction and reduces associated Python processing overhead. The benchmark measurements do not quantify these savings independently of the other database optimizations.

### WITHOUT ROWID Tables

Version v9 defines the `edges` and `seed_nodes` tables using SQLite's `WITHOUT ROWID` configuration. Both tables have composite primary keys, allowing SQLite to store rows directly in primary-key order without maintaining a separate rowid B-tree.

Database size fell by 31.41% to 46.81% across the four tests, despite unchanged traversal and edge counts.

Eliminating redundant B-tree structures reduces storage requirements and the work associated with maintaining indexes. The measurements do not isolate these savings from the effects of ordered insertions and database page-size changes.

### Resource Tradeoffs

Peak Python memory increased across all four tests, reflecting the additional data retained in memory between transactions. The increase accompanied substantial reductions in SQL transaction time and database size.

Version v9 also increases SQLite's page-cache limit from approximately 2 MiB to 4 GiB and its database page size from 4 KiB to 16 KiB. Neither change demonstrated a substantial independent performance benefit across the test suite, but both were retained in anticipation of larger workloads.

The reported peak memory measurements exclude SQLite's page cache and other native allocations. Consequently, the increase in total process memory consumption remains unquantified.

### Remaining Bottlenecks

SQL transaction time fell by 75.22% across the four tests and now accounts for 9.19% of aggregate execution time, compared with 24.32% in v8.

Measured ZIM execution time also fell by 23.97%, despite unchanged operation counts. The available measurements do not establish whether this reduction resulted indirectly from the database optimizations or from other execution conditions.

Link processing remains the largest measured execution region, with ZIM operations constituting a substantial portion of its cost. Further substantial reductions in cold-crawl runtime will likely require renewed optimization of ZIM extraction.

### Measurement Limitations

Version v9 combines several database optimizations, and the final benchmark results do not isolate their individual performance contributions. Run-to-run variability also remains unquantified.

Article counts, edge counts, frontier sizes, cache statistics, and ZIM operation counts remained identical between v8 and v9. These matching counts do not establish graph equivalence.

The test suite primarily measures cold-crawl performance. The effects of the database optimizations on workloads with substantial reuse of stored article relationships remain to be evaluated separately.
