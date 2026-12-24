import sys
import shutil
import subprocess
from pathlib import Path
from time import perf_counter

ROOT = Path(__file__).resolve().parent.parent
DB_DIR = ROOT.parent / 'data' / 'db'


def reset_database():
    DB_DIR.mkdir(parents=True, exist_ok=True)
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

def run_crawl():
    start = perf_counter()

    subprocess.run(
        [sys.executable, str(ROOT / 'runscript.py')],
        cwd=ROOT,
        check=True
    )

    return {'wall_seconds': perf_counter() - start}

def run_workload():
    reset_database()

    return run_crawl()