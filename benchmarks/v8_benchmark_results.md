# Benchmark Results (v8)

This report covers tests S1 through S4 for size-based filtering of ZIM entries during meta-refresh detection, compared with v7. Version v8 also introduces a class-based organization of the crawler implementation. Raw measurements are recorded in [results.csv](results.csv).

## Results

### Total Execution Time

| Test | v7 elapsed (s) | v8 elapsed (s) | Time savings |
|---|---:|---:|---:|
| S1 | 57.72 | 15.18 | 73.71% |
| S2 | 1,333.07 | 595.36 | 55.34% |
| S3 | 90.54 | 32.05 | 64.60% |
| S4 | 2,295.42 | 1,186.43 | 48.31% |
| **Total** | **3,776.76** | **1,829.02** | **51.57%** |

### ZIM Operations

| Test | v7 operations | v8 operations | v7 ZIM time (s) | v8 ZIM time (s) | Time savings |
|---|---:|---:|---:|---:|---:|
| S1 | 41,693 | 41,609 | 48.50 | 5.66 | 88.34% |
| S2 | 1,353,309 | 1,353,078 | 1,019.56 | 210.54 | 79.35% |
| S3 | 97,044 | 97,099 | 72.08 | 12.75 | 82.32% |
| S4 | 2,261,520 | 2,261,198 | 1,619.31 | 390.06 | 75.91% |

### SQL Transaction Time

| Test | v7 transaction time (s) | v8 transaction time (s) | Change |
|---|---:|---:|---:|
| S1 | 3.18 | 3.66 | +14.92% |
| S2 | 130.28 | 159.08 | +22.10% |
| S3 | 8.42 | 8.32 | -1.19% |
| S4 | 242.40 | 273.69 | +12.90% |

## Analysis

### Meta-Refresh Detection Optimization

Previously, the crawler retrieved the content of every non-native-redirect ZIM entry to check for an HTML meta-refresh directive. This required retrieving and potentially decompressing article content even when only the article path was needed.

Version v8 checks the uncompressed item size before retrieving its content. Entries larger than 2,048 bytes are treated as non-redirect entries, avoiding unnecessary content retrieval.

Measured ZIM execution time fell by 75.91% to 88.34% across the four tests, while recorded operation counts remained virtually unchanged.

### Effect of the Size Threshold

Preliminary measurements across multiple seeds identified meta-refresh documents ranging in size from 164 to 1,184 bytes, with mean document sizes consistently below 300 bytes. Based on these observations, we selected a threshold of 2,048 bytes.

The threshold allows the crawler to avoid retrieving the content of most ordinary article entries during path resolution. Smaller entries remain subject to meta-refresh detection regardless of whether they contain redirect directives.

The threshold is empirical rather than a guaranteed upper bound on meta-refresh document size.

### Changes in Execution Costs

ZIM operations accounted for 70.55% to 84.02% of elapsed time in v7, compared with 32.88% to 39.76% in v8.

SQL transaction time increased in three of the four tests and now accounts for 23.07% to 26.72% of elapsed time. Although the cause of the increase remains undetermined, database operations warrant renewed investigation given their increased share of execution time.

HTML parsing time increased slightly in absolute terms, while peak Python memory remained largely unchanged.

## Conclusion

Version v8 reduced total benchmark suite runtime by 51.57% relative to v7, primarily by avoiding unnecessary ZIM content retrieval.

Further optimization should investigate the remaining costs of ZIM operations and database transactions through more granular performance measurements.