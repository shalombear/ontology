# Benchmark Results (v5)

This report covers tests S1 through S4 for batching database writes across expanded articles, compared with v4. Raw measurements are recorded in [results.csv](results.csv).

## Results

### Total Execution Time

| Test | Seed | Depth | v4 elapsed (s) | v5 elapsed (s) | Saved vs. v4 (s) | Reduction from v4 |
|---|---|---:|---:|---:|---:|---:|
| S1 | Alphabet | 3 | 124.01 | 111.58 | 12.43 | 10.02% |
| S2 | Alphabet | 4 | 4,573.20 | 3,745.54 | 827.66 | 18.10% |
| S3 | Mathematics | 3 | 289.22 | 258.58 | 30.64 | 10.60% |
| S4 | Mathematics | 4 | 8,161.59 | 6,387.26 | 1,774.33 | 21.74% |

### SQL Operations

| Test | v4 read calls | v5 read calls | Read reduction | v4 write calls | v5 write calls | Write reduction |
|---|---:|---:|---:|---:|---:|---:|
| S1 | 434 | 224 | 48.39% | 1,078 | 33 | 96.94% |
| S2 | 31,324 | 15,959 | 49.05% | 78,289 | 1,428 | 98.18% |
| S3 | 998 | 513 | 48.60% | 2,488 | 68 | 97.27% |
| S4 | 76,555 | 38,926 | 49.15% | 191,357 | 3,153 | 98.35% |

### SQL Transaction Time

| Test | v4 transaction time (s) | v5 transaction time (s) | Saved vs. v4 (s) | Reduction from v4 |
|---|---:|---:|---:|---:|
| S1 | 15.64 | 3.51 | 12.13 | 77.55% |
| S2 | 1,037.08 | 180.71 | 856.36 | 82.57% |
| S3 | 37.15 | 8.33 | 28.82 | 77.59% |
| S4 | 2,193.26 | 367.39 | 1,825.87 | 83.25% |

### Peak Python Memory

| Test | v4 peak (MiB) | v5 peak (MiB) | Increase (MiB) | Increase from v4 |
|---|---:|---:|---:|---:|
| S1 | 6.81 | 25.62 | 18.81 | 276.28% |
| S2 | 109.91 | 142.66 | 32.74 | 29.79% |
| S3 | 11.10 | 27.05 | 15.95 | 143.68% |
| S4 | 201.39 | 254.17 | 52.78 | 26.21% |

Peak Python memory is measured with `tracemalloc`. Increases are calculated from the unrounded measurements.

### Share of Elapsed Time (v5)

| Test | ZIM | HTML parsing | Link processing | SQL transactions |
|---|---:|---:|---:|---:|
| S1 | 92.22% | 1.55% | 94.05% | 3.15% |
| S2 | 89.93% | 2.11% | 89.75% | 4.82% |
| S3 | 93.08% | 1.30% | 94.30% | 3.22% |
| S4 | 87.43% | 2.64% | 86.86% | 5.75% |

Link processing includes some ZIM operations, so the percentages overlap.

### Elapsed Time per Edge

| Test | Edges processed | v4 elapsed per edge (ms) | v5 elapsed per edge (ms) |
|---|---:|---:|---:|
| S1 | 36,693 | 3.3797 | 3.0409 |
| S2 | 2,060,873 | 2.2191 | 1.8175 |
| S3 | 86,122 | 3.3583 | 3.0024 |
| S4 | 4,247,882 | 1.9213 | 1.5036 |

Elapsed time per edge is total elapsed time divided by the number of edges processed. Each test processed the same number of edges in both versions.

## Analysis

### Effect of Batching SQL Operations

Version v5 batches database operations across expanded articles. SQL read calls fell by about half, and write calls fell by 96.94% to 98.35%. Each test processed the same number of edges in v4 and v5. In the depth-4 tests, SQL transaction time per edge fell from 0.5032 to 0.0877 ms in S2 and from 0.5163 to 0.0865 ms in S4.

Elapsed time fell by 10.02% to 21.74% across the four tests. The largest gains came in S2 and S4, where the reductions in SQL transaction time were close to the reductions in total elapsed time. In S4, SQL transaction time fell by 1,825.87 seconds, and total elapsed time fell by 1,774.33 seconds.

### Peak Python Memory Tradeoff

Batching keeps pending edges in memory until the crawler writes them to SQLite. Peak Python memory rose in all four tests, by 15.95 to 52.78 MiB. S1 had the largest percentage increase, from 6.81 to 25.62 MiB. S4 had the largest absolute increase, from 201.39 to 254.17 MiB.

For S4, the additional 52.78 MiB of peak Python memory accompanied a 21.74% reduction in elapsed time.

### Remaining ZIM Costs

ZIM operations accounted for 87.43% to 93.08% of elapsed time in v5. Operation counts changed by less than 0.05% in every test. In the depth-4 tests, measured ZIM time rose from 3,333.68 to 3,368.19 seconds in S2 and from 5,491.08 to 5,584.12 seconds in S4, even as total elapsed time fell.

Accessing the ZIM remains the largest measured cost. The ZIM timer includes path lookups, redirect lookups, and content retrieval, so the cost of path lookup alone remains unquantified.
