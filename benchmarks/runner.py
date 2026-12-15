import sys
import shutil
import subprocess
import json
from pathlib import Path
from time import perf_counter
from contextlib import closing

import sqlite3

from benchmarks.process_metrics import open_process, close_process, get_process_metrics

ROOT = Path(__file__).resolve().parent.parent
DB_DIR = ROOT.parent / 'data' / 'db'


def reset_database():
    for path in DB_DIR.iterdir():
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        else:
            path.unlink()

    subprocess.run(
        [sys.executable, str(ROOT / 'database.py')],
        cwd=ROOT,
        check=True
    )

def run_crawl(seed, depth):
    start = perf_counter()

    process = subprocess.Popen(
        [sys.executable, str(ROOT / 'runscript.py'), seed, str(depth)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        text=True
    )

    handle = open_process(process.pid)

    try:
        stdout, _ = process.communicate()
        returncode = process.returncode
        elapsed = perf_counter() - start

        if returncode != 0:
            raise subprocess.CalledProcessError(returncode, process.args, output=stdout)

        for line in stdout.splitlines():
            if line.startswith('Metrics:'):
                internal_metrics = json.loads(line.split(':', 1)[1])
                break
        else:
            raise RuntimeError('Metrics missing from crawler output')

        return {
            'elapsed_seconds': elapsed,
            **get_process_metrics(handle),
            **internal_metrics
        }
    finally:
        close_process(handle)

def get_database_size():
    return (DB_DIR / 'wikipull.db').stat().st_size

def get_graph_metrics():
    db_path = DB_DIR / 'wikipull.db'

    with closing(sqlite3.connect(db_path.as_uri() + '?mode=ro', uri=True)) as conn:
        return {
            'articles': conn.execute(
                'SELECT COUNT(*) FROM articles'
            ).fetchone()[0],
            'edges': conn.execute(
                'SELECT COUNT(*) FROM edges'
            ).fetchone()[0],
        }

def run_workload(seed, depth):
    reset_database()

    baseline = get_graph_metrics()
    metrics = run_crawl(seed, depth)
    metrics['database_bytes'] = get_database_size()

    final = get_graph_metrics()

    metrics.update({
        'articles_added': final['articles'] - baseline['articles'],
        'edges_added': final['edges'] - baseline['edges'],
    })
    print('Metrics:', json.dumps(metrics))

    return metrics