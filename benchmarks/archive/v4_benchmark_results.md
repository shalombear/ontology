# Benchmark Results (v4)

This report covers tests S1 through S4 for direct lxml parsing, compared with v3. Raw measurements are recorded in [results.csv](results.csv).

## Results

### Total Execution Time

| Test | Seed | Depth | v3 elapsed (s) | v4 elapsed (s) | Saved vs. v3 (s) | Reduction from v3 |
|---|---|---:|---:|---:|---:|---:|
| S1 | Alphabet | 3 | 169.99 | 124.01 | 45.98 | 27.05% |
| S2 | Alphabet | 4 | 6,638.25 | 4,573.20 | 2,065.05 | 31.11% |
| S3 | Mathematics | 3 | 374.70 | 289.22 | 85.48 | 22.81% |
| S4 | Mathematics | 4 | 13,109.88 | 8,161.59 | 4,948.29 | 37.74% |

### HTML Parsing

| Test | v3 parsing (s) | v4 parsing (s) | Parsing time reduction |
|---|---:|---:|---:|
| S1 | 45.85 | 1.70 | 96.30% |
| S2 | 2,193.27 | 79.03 | 96.40% |
| S3 | 90.20 | 3.35 | 96.28% |
| S4 | 4,814.35 | 176.40 | 96.34% |

### Peak Python Memory

| Test | v3 peak (MiB) | v4 peak (MiB) | Reduction from v3 |
|---|---:|---:|---:|
| S1 | 41.91 | 6.81 | 83.75% |
| S2 | 138.18 | 109.91 | 20.45% |
| S3 | 31.16 | 11.10 | 64.38% |
| S4 | 228.78 | 201.39 | 11.97% |

### Share of Elapsed Time (v4)

| Test | ZIM | HTML parsing | Link processing | SQL transactions |
|---|---:|---:|---:|---:|
| S1 | 83.22% | 1.37% | 84.87% | 12.61% |
| S2 | 72.90% | 1.73% | 72.70% | 22.68% |
| S3 | 83.77% | 1.16% | 84.87% | 12.84% |
| S4 | 67.28% | 2.16% | 67.02% | 26.87% |

Link processing includes some ZIM operations. The timers overlap, so the percentages can sum to more than 100%.

### Elapsed Time per Edge

| Test | Edges processed | v4 elapsed (s) | Elapsed time per edge (ms) |
|---|---:|---:|---:|
| S1 | 36,693 | 124.01 | 3.380 |
| S2 | 2,060,873 | 4,573.20 | 2.219 |
| S3 | 86,122 | 289.22 | 3.358 |
| S4 | 4,247,882 | 8,161.59 | 1.921 |

### Subtimes per Edge (v4)

| Test | ZIM | HTML parsing | Link processing | SQL reads | SQL writes | SQL transactions |
|---|---:|---:|---:|---:|---:|---:|
| S1 | 2.8126 | 0.0463 | 2.8682 | 0.0151 | 0.3589 | 0.4263 |
| S2 | 1.6176 | 0.0383 | 1.6131 | 0.0186 | 0.4186 | 0.5032 |
| S3 | 2.8134 | 0.0389 | 2.8501 | 0.0145 | 0.3577 | 0.4313 |
| S4 | 1.2927 | 0.0415 | 1.2878 | 0.0211 | 0.4268 | 0.5163 |

Subtimes are in milliseconds per edge processed. The timers overlap.

## Analysis

### Effect of Direct lxml Parsing

Version v4 parses HTML directly with `lxml` and uses XPath to locate the article container. This removes the BeautifulSoup tree construction step used in previous versions.

The result was that measured runtime was lower across all four tests. HTML parsing time fell by more than 95% in every test, and total elapsed time fell by 22.81% to 37.74% relative to v3. Measured peak Python memory fell in all four tests as well.

### SQL as the Next Optimization

SQL transaction time per processed edge increased at depth 4 for both seeds. It rose from 0.4263 to 0.5032 ms for Alphabet and from 0.4313 to 0.5163 ms for Mathematics. Overall elapsed time per edge fell in both cases. SQL transactions therefore accounted for a larger share of elapsed time in the depth-4 tests, reaching 22.68% in S2 and 26.87% in S4.

The crawler groups writes within each expanded article and commits each article separately. S2 issued 78,289 SQL write calls for 15,671 expanded articles, and S4 issued 191,357 for 38,293. Both tests averaged about five write calls per article. Batching across articles would reduce the number of statement executions and commits while preserving the graph rows written.

ZIM access remains the largest measured cost. The rise in SQL transaction time per edge shows that the database work became more expensive per edge in the larger runs. The next benchmark will test whether batching lowers that cost and whether the savings carry through to total elapsed time.