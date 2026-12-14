# Benchmark Results (v10)

This report covers tests S1 through S4 for the optimizations implemented following v9, including positional SQL parameters, negative path-resolution caching, elimination of redundant path resolutions and database updates, increased worker count, and removal of path-cache locking. The report compares v10 with v9. Raw measurements are recorded in [results.csv](results.csv).

## Results

### Total Execution Time

| Test | Seed | Depth | v9 elapsed (s) | v10 elapsed (s) | Time savings |
|---|---|---:|---:|---:|---:|
| S1 | Alphabet | 3 | 10.80 | 9.39 | 13.06% |
| S2 | Alphabet | 4 | 380.78 | 296.08 | 22.24% |
| S3 | Mathematics | 3 | 25.17 | 18.27 | 27.40% |
| S4 | Mathematics | 4 | 781.95 | 633.76 | 18.95% |

### SQL Execution Times

| Test | v9 read time (s) | v10 read time (s) | v9 write time (s) | v10 write time (s) | v9 transaction time (s) | v10 transaction time (s) |
|---|---:|---:|---:|---:|---:|---:|
| S1 | 0.099 | 0.112 | 0.574 | 0.085 | 0.697 | 0.243 |
| S2 | 4.105 | 3.868 | 31.527 | 40.654 | 37.208 | 48.147 |
| S3 | 0.337 | 0.268 | 1.826 | 0.195 | 2.220 | 0.562 |
| S4 | 6.552 | 6.321 | 59.737 | 62.236 | 70.085 | 77.119 |

### Peak Python Memory

| Test | v9 peak (MiB) | v10 peak (MiB) | Reduction |
|---|---:|---:|---:|
| S1 | 16.94 | 12.34 | 27.16% |
| S2 | 128.42 | 126.21 | 1.72% |
| S3 | 28.55 | 27.55 | 3.51% |
| S4 | 209.39 | 206.65 | 1.31% |

### Elapsed Time per Edge

| Test | Edges processed | v9 elapsed per edge (ms) | v10 elapsed per edge (ms) |
|---|---:|---:|---:|
| S1 | 36,693 | 0.2944 | 0.2559 |
| S2 | 2,064,599 | 0.1844 | 0.1434 |
| S3 | 86,122 | 0.2923 | 0.2122 |
| S4 | 4,251,742 | 0.1839 | 0.1491 |

## Analysis

### Effect of Incremental Optimizations

Version v10 reduced elapsed time across all four tests relative to v9, with reductions ranging from 13.06% to 27.40%. Total benchmark suite runtime fell by approximately 20%. The optimizations collectively reduced execution time without changing article counts, edge counts, or frontier sizes.

### Limitations of the Existing Benchmark Suite

Further optimization efforts will increasingly target workloads at depths five and beyond. At depths three and four, marginal performance improvements are becoming increasingly difficult to distinguish from run-to-run variability.

The existing instrumentation also introduces overhead that becomes increasingly consequential as the crawler becomes more efficient. Neither this overhead nor normal runtime variability has been independently quantified.

These limitations motivate archiving the existing benchmark suite and establishing a new suite with larger workloads and lower-overhead instrumentation.