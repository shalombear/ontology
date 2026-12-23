# Benchmark Results (v13)

## Implementation Changes

Version v13 replaces lxml with Lexbor, through Selectolax, for HTML parsing, article container identification, hyperlink extraction, and meta-refresh processing.

The database schema has been extended to associate articles with their ZIM entry IDs. The number of extraction workers has been reduced from eight to four, and the granular performance instrumentation introduced during the v12 development cycle has been removed.

The benchmarking methodology remains unchanged from v12, except that ten benchmark metrics are now collected. The benchmark was executed using ASV against Git revision `20c14c6c`, tagged `v13`

## Results

| Metric | v12 | v13 | Change |
|---|---:|---:|---:|
| Articles extracted | 7,196,783 | 7,196,783 | 0 |
| Articles added | 7,195,458 | 7,195,458 | 0 |
| Edges extracted | 225,543,322 | 225,543,358 | +36 |
| Edges added | 225,543,322 | 225,543,358 | +36 |
| Elapsed time (s) | 8,779.05 | 8,769.65 | −0.11% |
| Wall time (s) | 8,961.98 | 8,920.71 | −0.46% |
| User CPU time (s) | 12,194.86 | 7,787.73 | −36.14% |
| System CPU time (s) | 1,942.05 | 2,040.13 | +5.05% |
| Peak memory (MiB) | 6,305.75 | 5,818.58 | −7.73% |
| Database size (bytes) | 3,485,319,168 | 3,660,480,512 | +5.03% |

## Analysis

### Extraction Consistency

The number of articles extracted and added remains unchanged from v12. The migration to Lexbor resulted in a net increase of 36 edges, a difference reproduced across multiple full-archive scans.

The discrepancy is attributable to changes in HTML processing, although the specific differing relationships have not been identified.

The number of edges added continues to match the number extracted, indicating no net discrepancy between extraction and persistence.

### Execution Time

Elapsed scan time decreased by 0.11%, while total crawler wall time decreased by 0.46%. Overall execution time therefore remained essentially unchanged despite reducing the number of extraction workers from eight to four.

Given the observed runtime variability during development, the measured reductions do not establish a significant improvement in execution time.

### CPU Utilization

Combined user and system CPU time decreased by 30.48%, from 14,136.91 to 9,827.86 seconds. Average CPU utilization declined from 1.58 to 1.10 logical processors.

The reduction in computational expenditure without a corresponding increase in execution time represents an improvement in resource efficiency.

However, effective CPU utilization remains limited. Further investigation is required to determine whether greater overlap between extraction and database persistence can improve throughput.

### Memory Consumption

Peak process working-set memory decreased by 7.73%, from 6,305.75 MiB to 5,818.58 MiB.

The reduction cannot be attributed independently to parser replacement, the reduced worker count, or the removal of granular instrumentation.

Memory consumption remains well within the available system capacity and does not represent an immediate constraint on further optimization.

### Database Persistence

The resulting database increased in size by 5.03%, from approximately 3.49 GB to 3.66 GB.

This increase is consistent with the addition of the ZIM entry ID column and its unique index, although their individual storage costs have not been measured.

## Optimization Opportunities

Further optimization should focus on improving pipeline utilization by separating database persistence from extraction coordination through a dedicated writer queue.