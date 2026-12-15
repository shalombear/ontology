from benchmarks.runner import run_workload
from benchmarks.workloads import SEEDS, DEPTHS

def setup_cache():
    return {
        (seed, depth): run_workload(seed, depth)
        for seed in SEEDS
        for depth in DEPTHS
    }

setup_cache.timeout = 28800

def track_elapsed_seconds(cache, seed, depth):
    return cache[(seed, depth)]['elapsed_seconds']

track_elapsed_seconds.params = [SEEDS, DEPTHS]
track_elapsed_seconds.param_names = ('seed', 'depth')
track_elapsed_seconds.unit = 'seconds'

def track_user_cpu_seconds(cache, seed, depth):
    return cache[(seed, depth)]['user_cpu_seconds']

track_user_cpu_seconds.params = [SEEDS, DEPTHS]
track_user_cpu_seconds.param_names = ('seed', 'depth')
track_user_cpu_seconds.unit = 'seconds'

def track_system_cpu_seconds(cache, seed, depth):
    return cache[(seed, depth)]['system_cpu_seconds']

track_system_cpu_seconds.params = [SEEDS, DEPTHS]
track_system_cpu_seconds.param_names = ('seed', 'depth')
track_system_cpu_seconds.unit = 'seconds'

def track_peak_memory_mib(cache, seed, depth):
    return cache[(seed, depth)]['peak_memory_mib']

track_peak_memory_mib.params = [SEEDS, DEPTHS]
track_peak_memory_mib.param_names = ('seed', 'depth')
track_peak_memory_mib.unit = 'MiB'

def track_database_bytes(cache, seed, depth):
    return cache[(seed, depth)]['database_bytes']

track_database_bytes.params = [SEEDS, DEPTHS]
track_database_bytes.param_names = ('seed', 'depth')
track_database_bytes.unit = 'bytes'

def track_articles_added(cache, seed, depth):
    return cache[(seed, depth)]['articles_added']

track_articles_added.params = [SEEDS, DEPTHS]
track_articles_added.param_names = ('seed', 'depth')
track_articles_added.unit = 'articles'

def track_edges_added(cache, seed, depth):
    return cache[(seed, depth)]['edges_added']

track_edges_added.params = [SEEDS, DEPTHS]
track_edges_added.param_names = ('seed', 'depth')
track_edges_added.unit = 'edges'

def track_article_extraction_attempts(cache, seed, depth):
    return cache[(seed, depth)]['article_extraction_attempts']

track_article_extraction_attempts.params = [SEEDS, DEPTHS]
track_article_extraction_attempts.param_names = ('seed', 'depth')
track_article_extraction_attempts.unit = 'articles'

def track_frontier_size(cache, seed, depth, level):
    return cache[(seed, depth)]['frontier_sizes'].get(str(level), 0)

track_frontier_size.params = [SEEDS, DEPTHS, tuple(range(1, max(DEPTHS) + 1))]
track_frontier_size.param_names = ('seed', 'depth', 'level')
track_frontier_size.unit = 'articles'

