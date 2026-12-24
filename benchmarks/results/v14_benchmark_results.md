# Benchmark Results (v14)

This report evaluates the performance of the dedicated database writer introduced in v14 and compares full-archive crawling performance across versions v11 through v14.

## Implementation Changes

- Introduced a dedicated database writer thread to overlap article extraction with database persistence.
- Introduced a bounded queue for transferring batches to the writer.
- Increased extraction workers from four to eight.
- Doubled the parent and edge batch thresholds.
- Simplified the benchmarking subsystem to measure only total crawler wall time.

## Results

| Metric | v13 | v14 | Reduction |
|---|---:|---:|---:|
| Wall Time (s) | 8,920.71 | 8,316.75 | 6.77% |

## Analysis

### Execution Time

Version v14 reduced wall time by 6.77% relative to v13, saving approximately 10 minutes per full-archive crawl. This improvement coincides with the introduction of a dedicated database writer, increased extraction parallelism, and larger batch thresholds.

## Conclusions

Version v14 concludes the performance optimization phase of the SQLite-based crawler. Further development will focus on addressing recorded extraction errors through corrective plugs and transitioning graph storage to Neo4j.
