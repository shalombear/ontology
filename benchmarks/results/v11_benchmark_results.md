
# Benchmark Results (v11)

This report covers the transition from the internal benchmarking instrumentation used through v10 to an ASV-based benchmarking framework in v11. The revised benchmark suite consists of cold crawls to depth 5 using `Alphabet`, `Mathematics`, `Philosophy`, and `Economics` as seed articles. The results establish a baseline for subsequent performance comparisons.

## Benchmarking Methodology

Each workload begins with a newly initialized database to ensure a cold crawl. ASV manages benchmark execution and result collection, while a dedicated runner measures elapsed time, user and system CPU time, and peak process memory consumption externally.

Graph construction metrics are collected from the resulting database and crawler output. The legacy internal timing and memory instrumentation has been removed.

Each workload is executed once using the existing Python environment on ROG.

## Benchmark Results

### v11 Results

| Seed | Depth | Elapsed (s) | User CPU (s) | System CPU (s) | Peak Memory (MiB) |
|---|---:|---:|---:|---:|---:|
| Alphabet | 5 | 2786.73 | 2234.42 | 954.36 | 2135.73 |
| Mathematics | 5 | 3953.33 | 3202.83 | 1302.53 | 2549.20 |
| Philosophy | 5 | 3919.16 | 3180.02 | 1288.84 | 2579.38 |
| Economics | 5 | 3922.80 | 3172.70 | 1262.78 | 2577.16 |

### Graph Construction Metrics

| Seed | Extraction Attempts | Articles Added | Edges Added | Database (bytes) |
|---|---:|---:|---:|---:|
| Alphabet | 507310 | 3689234 | 36846183 | 759840768 |
| Mathematics | 808360 | 4176529 | 51795663 | 988250112 |
| Philosophy | 803449 | 4239456 | 52514562 | 1014661120 |
| Economics | 766519 | 4202119 | 52387673 | 1000030208 |

### Elapsed Time Comparison

| Seed | Depth | v10 (s) | v11 (s) | Reduction (s) | Reduction (%) |
|---|---:|---:|---:|---:|---:|
| Alphabet | 5 | 5152.17 | 2786.73 | 2365.44 | 45.91% |
| Mathematics | 5 | 7283.22 | 3953.33 | 3329.89 | 45.72% |
| **Total** | | **12435.39** | **6740.06** | **5695.33** | **45.80%** |

## Analysis

### Execution Time

Version v11 reduced elapsed time by 45.91% for Alphabet and 45.72% for Mathematics relative to v10. Combined execution time fell from approximately 3.45 hours to 1.87 hours, a reduction of 45.80%.

These reductions coincide with the removal of internal benchmarking instrumentation. 

Philosophy and Economics have no corresponding v10 measurements and establish new performance baselines in v11.

### Resource Utilization

Peak process memory consumption ranged from 2135.73 MiB to 2579.38 MiB across the four workloads.

Direct memory comparisons with v10 are not relevant because the previous instrumentation measured peak Python allocations rather than peak process working set. The v11 measurements establish a baseline for subsequent comparisons.

### Measurement Limitations

Each workload was executed once, so run-to-run variability has not been established. Differences in implementation and measurement methodology between v10 and v11 prevent precise attribution of the observed performance gains to individual changes.

## Conclusions

Version v11 reduced combined elapsed time for the Alphabet and Mathematics depth-5 workloads by 45.80% relative to v10.

The transition to ASV establishes a standardized benchmarking framework and a new baseline for subsequent performance comparisons across all four workloads.
