from benchmarks.runner import run_workload

def setup_cache():
    return run_workload()

setup_cache.timeout = 28800

def track_wall_seconds(cache):
    return cache['wall_seconds']

track_wall_seconds.unit = 'seconds'
