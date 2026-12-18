from benchmarks.runner import run_workload

def setup_cache():
    return run_workload()

setup_cache.timeout = 28800

def track_elapsed_seconds(cache):
    return cache['elapsed_seconds']

track_elapsed_seconds.unit = 'seconds'

def track_wall_seconds(cache):
    return cache['wall_seconds']

track_wall_seconds.unit = 'seconds'

def track_user_cpu_seconds(cache):
    return cache['user_cpu_seconds']

track_user_cpu_seconds.unit = 'seconds'

def track_system_cpu_seconds(cache):
    return cache['system_cpu_seconds']

track_system_cpu_seconds.unit = 'seconds'

def track_peak_memory_mib(cache):
    return cache['peak_memory_mib']

track_peak_memory_mib.unit = 'MiB'

def track_database_bytes(cache):
    return cache['database_bytes']

track_database_bytes.unit = 'bytes'

def track_articles_added(cache):
    return cache['articles_added']

track_articles_added.unit = 'articles'

def track_edges_added(cache):
    return cache['edges_added']

track_edges_added.unit = 'edges'

def track_articles_extracted(cache):
    return cache['articles_extracted']

track_articles_extracted.unit = 'articles'

def track_edges_extracted(cache):
    return cache['edges_extracted']

track_edges_extracted.unit = 'edges'

def track_db_write_time(cache):
    return cache['db_write_time']

track_db_write_time.unit = 'seconds'

def track_extraction_wait_time(cache):
    return cache['extraction_wait_time']

track_extraction_wait_time.unit = 'seconds'