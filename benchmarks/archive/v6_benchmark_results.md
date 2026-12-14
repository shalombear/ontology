# Benchmark Results (v6)

This report covers tests S1 through S4 for batching database reads and eliminating redundant database writes for previously scanned articles, compared with v5. Raw measurements are recorded in [results.csv](results.csv).
## Results

### Total Execution Time

| Test | Seed | Depth | v5 elapsed (s) | v6 elapsed (s) | Saved vs. v5 (s) | Reduction from v5 |
|---|---|---:|---:|---:|---:|---:|
| S1 | Alphabet | 3 | 111.58 | 106.48 | 5.10 | 4.57% |
| S2 | Alphabet | 4 | 3,745.54 | 3,548.19 | 197.35 | 5.27% |
| S3 | Mathematics | 3 | 258.58 | 238.38 | 20.20 | 7.81% |
| S4 | Mathematics | 4 | 6,387.26 | 5,829.21 | 558.06 | 8.74% |

### SQL Reads

| Test | v5 read calls | v6 read calls | Call reduction | v5 read time (s) | v6 read time (s) | Time reduction |
|---|---:|---:|---:|---:|---:|---:|
| S1 | 224 | 11 | 95.09% | 0.300 | 0.147 | 50.97% |
| S2 | 15,959 | 368 | 97.69% | 15.903 | 5.324 | 66.52% |
| S3 | 513 | 19 | 96.30% | 0.629 | 0.301 | 52.10% |
| S4 | 38,926 | 834 | 97.86% | 33.945 | 8.579 | 74.73% |

### SQL Writes

| Test | v5 write calls | v6 write calls | Change in calls | v5 write time (s) | v6 write time (s) | Time reduction |
|---|---:|---:|---:|---:|---:|---:|
| S1 | 33 | 33 | 0.00% | 3.258 | 3.208 | 1.52% |
| S2 | 1,428 | 1,513 | +5.95% | 157.401 | 151.996 | 3.43% |
| S3 | 68 | 68 | 0.00% | 7.598 | 7.483 | 1.51% |
| S4 | 3,153 | 3,403 | +7.93% | 311.541 | 283.482 | 9.01% |

### SQL Transaction Time

| Test | v5 transaction time (s) | v6 transaction time (s) | Saved vs. v5 (s) | Reduction from v5 |
|---|---:|---:|---:|---:|
| S1 | 3.51 | 3.60 | -0.09 | -2.55% |
| S2 | 180.71 | 177.44 | 3.27 | 1.81% |
| S3 | 8.33 | 8.30 | 0.03 | 0.34% |
| S4 | 367.39 | 341.83 | 25.56 | 6.96% |

### Peak Python Memory

| Test | v5 peak (MiB) | v6 peak (MiB) | Reduction (MiB) | Reduction from v5 |
|---|---:|---:|---:|---:|
| S1 | 25.62 | 25.44 | 0.18 | 0.71% |
| S2 | 142.66 | 129.19 | 13.46 | 9.44% |
| S3 | 27.05 | 27.01 | 0.04 | 0.15% |
| S4 | 254.17 | 221.16 | 33.01 | 12.99% |

### Share of Elapsed Time (v6)

| Test | ZIM | HTML parsing | Link processing | SQL transactions |
|---|---:|---:|---:|---:|
| S1 | 91.71% | 1.62% | 94.05% | 3.38% |
| S2 | 89.51% | 2.22% | 89.88% | 5.00% |
| S3 | 92.44% | 1.41% | 94.05% | 3.48% |
| S4 | 86.93% | 2.89% | 87.05% | 5.86% |

### Elapsed Time per Edge

| Test | v0 elapsed per edge (ms) | v5 elapsed per edge (ms) | v6 elapsed per edge (ms) | Reduction from v0 |
|---|---:|---:|---:|---:|
| S1 | 13.9441 | 3.0409 | 2.9018 | 79.19% |
| S2 | 13.5941 | 1.8175 | 1.7186 | 87.36% |
| S3 | 12.4338 | 3.0024 | 2.7679 | 77.74% |
| S4 | 15.8310 | 1.5036 | 1.3710 | 91.34% |
Article counts and frontier sizes remained identical between v5 and v6. Changes introduced by the ZIM plugs increased the number of processed edges by 0.18% in S2 and 0.09% in S4.
## Analysis

### Effect of Batched SQL Reads

Version v6 retrieves stored article relationships in batches, reducing SQL read calls by 95.09% to 97.86% across the four tests. Measured SQL read time fell by 50.97% to 74.73%.

In S2 and S4, SQL read time fell by 10.58 and 25.37 seconds, respectively. These savings account for only a small portion of the observed reductions in total elapsed time.
### Reuse of Cached Article Relationships

Version v6 reuses article identifiers retrieved with cached relationships and avoids reinserting existing edges or updating the scanning status of previously scanned articles. Seed-specific discovery depth and expansion status are still recorded.

S1 and S3 had no cache hits, while S2 and S4 had one each. These tests therefore provide little indication at this depth of the performance gains achievable when crawling overlapping seed graphs.
In S2 and S4, SQL read time fell by 10.58 and 25.37 seconds, respectively. These savings account for only a small portion of the observed reductions in total elapsed time.

### Peak Python Memory

Peak Python memory fell across all four tests, with negligible changes in the depth-3 tests and more substantial reductions at depth 4. S2 and S4 saw reductions of 13.46 MiB and 33.01 MiB, respectively.

Retrieving stored relationships in batches introduces additional temporary allocations. The memory implications of this approach on workloads with substantial cache reuse remain to be evaluated.

### Remaining ZIM Costs

ZIM operations accounted for 86.93% to 92.44% of elapsed time in v6. Although ZIM time fell across all four tests, operation counts changed by less than 0.13%. The available measurements do not establish the cause of this reduction.

Successive optimizations have substantially reduced HTML parsing, link extraction, and database overhead. Link-processing time now predominantly reflects ZIM path resolution and has consequently lost much of its value as an independent performance metric.

Further substantial reductions in elapsed time will require reducing the cost or frequency of ZIM operations.