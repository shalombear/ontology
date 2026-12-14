import sys
import re
import tracemalloc
import csv
import json
from pathlib import Path
from time import perf_counter, thread_time
from urllib.parse import unquote
from itertools import islice
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from threading import Lock, local

from lxml import etree, html as lhtml
import sqlalchemy as sa
from libzim.reader import Archive
from sqlalchemy.dialects.sqlite import insert

from database import engine, articles, edges, seeds, seed_nodes, db_path, crawl_errors

projects = Path(__file__).resolve().parent.parent
zim_path = projects / 'data' / 'wiki' / 'wikipedia_en_all_nopic_2026-06.zim'

drops = '.hatnote, .sidebar, .navbox, .mw-references-wrap, .mw-cite-backlink, .mw-editsection, .navbox-styles'
drops += ', .reference, .cite-bracket, .Z3988, .refbegin, .toclimit-3, style, .mw-empty-elt, .reflist'
drops += ', .references, .mw-references, .external-links, .authority-control, .sistersitebox, .metadata'
drops += ', .ambox, .ombox, .vertical-navbox, .infobox'
excluded_classes = {selector.strip()[1:] for selector in drops.split(',') if selector.strip().startswith('.')}
excluded_tags = {'style'}
CACHE_MISS = object()

def batches(items, size=1000):
    iterator = iter(items)
    while batch := list(islice(iterator, size)):
        yield batch


def normalize_link(href, source_path, source_segments=None):
    path = href.split('#', 1)[0]
    if not path or path.lower().startswith(('http:', 'https:', 'geo:', '//')):
        return None
    if '/' not in path and '/' not in source_path and path not in ('.', '..'):
        return unquote(path) or None

    if path.startswith('/'):
        segments = []
    elif source_segments is not None:
        segments = source_segments.copy()
    else:
        segments = source_path.split('/')[:-1]
    path = path.removeprefix('/')

    for segment in path.split('/'):
        if segment == '.':
            continue
        elif segment == '..':
            if segments:
                segments.pop()
            continue
        segments.append(segment)

    return unquote('/'.join(segments)) or None


class Benchmark:
    def __init__(self):
        self.metrics = {
            'zim_operations': 0,
            'cache_hits': 0,
            'cache_misses': 0,
            'articles_visited': 0,
            'edges_processed': 0,
            'sql_reads': 0,
            'sql_writes': 0,
            'zim_time': 0.0,
            'parse_time': 0.0,
            'sql_read_time': 0.0,
            'sql_write_time': 0.0,
            'sql_transaction_time': 0.0,
            'link_processing_time': 0.0,
            'frontier_sizes': {}
        }
        tracemalloc.start()
        self.start = perf_counter()
        self.lock = Lock()
        self.active_timers = defaultdict(int)
        self.timer_starts = {}

    def increment(self, metric, amount=1):
        with self.lock:
            self.metrics[metric] += amount

    def start_timer(self, metric):
        with self.lock:
            if self.active_timers[metric] == 0:
                self.timer_starts[metric] = perf_counter()
            self.active_timers[metric] += 1

    def stop_timer(self, metric, counter=None):
        with self.lock:
            self.active_timers[metric] -= 1
            if self.active_timers[metric] == 0:
                self.metrics[metric] += perf_counter() - self.timer_starts.pop(metric)
            if counter is not None:
                self.metrics[counter] += 1

    def finalize(self, database_path):
        _, peak = tracemalloc.get_traced_memory()
        self.metrics['peak_python_mib'] = peak / 1024 ** 2
        self.metrics['elapsed_seconds'] = perf_counter() - self.start
        self.metrics['database_bytes'] = database_path.stat().st_size
        tracemalloc.stop()


class ZimReader:
    def __init__(self, archive_path, benchmark, app_plugs):
        self.zim = Archive(archive_path)
        self.path_cache = {}
        self.benchmark = benchmark
        self.errors = []
        self.error_lock = Lock()
        self.thread_local = local()

        for plug_path in app_plugs.glob('*_plug.json'):
            plug = json.loads(plug_path.read_text(encoding='utf-8'))
            for alias in plug['aliases']:
                self.path_cache[alias] = plug['destination_path']

    def get_parser(self):
        if not hasattr(self.thread_local, 'parser'):
            self.thread_local.parser = lhtml.HTMLParser(
                encoding='UTF-8',
                remove_comments=True
            )
        return self.thread_local.parser

    def get_article_container_xpath(self):
        if not hasattr(self.thread_local, 'article_container_xpath'):
            self.thread_local.article_container_xpath = etree.XPath(
                'id("mw-content-text")/descendant::*[contains(concat(" ", normalize-space(@class), " "), " mw-parser-output ")][1]'
            )
        return self.thread_local.article_container_xpath

    def get_meta_refresh_xpath(self):
        if not hasattr(self.thread_local, 'meta_refresh_xpath'):
            self.thread_local.meta_refresh_xpath = etree.XPath(
                '//meta[translate(@http-equiv, "ABCDEFGHIJKLMNOPQRSTUVWXYZ", '
                '"abcdefghijklmnopqrstuvwxyz") = "refresh"]'
            )
        return self.thread_local.meta_refresh_xpath

    def drain_errors(self):
        with self.error_lock:
            errors = self.errors
            self.errors = []
        return errors

    def resolve_path(self, path, *, source_path=None, seen=None):
        if source_path is not None:
            path = normalize_link(path, source_path)
        if path is None:
            return None

        resolved_path = self.path_cache.get(path, CACHE_MISS)
        if resolved_path is not CACHE_MISS:
            if resolved_path is None:
                raise KeyError(path)
            return resolved_path

        self.benchmark.start_timer('zim_time')
        try:
            entry = self.zim.get_entry_by_path(path)
        except KeyError:
            self.path_cache[path] = None
            raise
        finally:
            self.benchmark.stop_timer('zim_time', 'zim_operations')

        return self._resolve_entry(entry, seen=seen)

    def _resolve_entry(self, entry, *, seen=None):
        if seen is None:
            seen = set()

        original_path = entry.path

        resolved_path = self.path_cache.get(original_path, CACHE_MISS)
        if resolved_path is not CACHE_MISS:
            if resolved_path is None:
                raise KeyError(original_path)
            return resolved_path

        if original_path in seen:
            raise KeyError(f'Redirect cycle at {original_path!r}')
        seen.add(original_path)

        if entry.is_redirect:
            self.benchmark.start_timer('zim_time')
            try:
                target_entry = entry.get_redirect_entry()
            finally:
                self.benchmark.stop_timer('zim_time', 'zim_operations')

            resolved_path = self._resolve_entry(target_entry, seen=seen)
            self.path_cache[original_path] = resolved_path
            return resolved_path

        self.benchmark.start_timer('zim_time')
        try:
            item = entry.get_item()
            if item.size > 2048:
                self.path_cache[original_path] = original_path
                return original_path
            content = item.content
        finally:
            self.benchmark.stop_timer('zim_time', 'zim_operations')
        has_mrm = re.search(rb'http-equiv\s*=', content[:512], re.IGNORECASE) is not None
        if has_mrm:
            start_parse = thread_time()
            try:
                document = lhtml.document_fromstring(bytes(content), parser=self.get_parser())
                refresh = self.get_meta_refresh_xpath()(document)
            finally:
                self.benchmark.increment('parse_time', thread_time() - start_parse)

            if refresh:
                refresh_content = refresh[0].get('content', '')
                match = re.fullmatch(r"""[^;]*;\s*url\s*=\s*(?:(['"])(.*?)\1|(.*?))\s*""", refresh_content,
                                     re.IGNORECASE)
                if match is None:
                    raise KeyError(f'Could not extract meta-refresh URL from {original_path!r}')
                raw_target = match[2] if match[1] else match[3]
                if match[1] is None and raw_target.startswith("'"):
                    raw_refresh = re.search(
                        rb"""<meta\s+http-equiv="refresh"\s+content="[^"]*?;\s*url\s*=\s*'(.*?)'"\s*/?>""",
                        bytes(content),
                        re.IGNORECASE
                    )
                    if raw_refresh:
                        raw_target = raw_refresh[1].decode('utf-8')
                if match[1] is None and raw_target.startswith(("'./", '"./')) and '#' in raw_target:
                    raw_target = raw_target[1:]
                target = normalize_link(raw_target, original_path)
                if target is None:
                    print(f'Excluded meta refresh from {original_path!r}: {raw_target!r}', flush=True)
                    raise KeyError(raw_target)

                try:
                    resolved_path = self.resolve_path(target, seen=seen)
                except KeyError:
                    print(
                        f'Unresolved meta refresh from {original_path!r}: '
                        f'raw URL {raw_target!r}, normalized target {target!r}',
                        flush=True
                    )
                    raise
                self.path_cache[original_path] = resolved_path

                return resolved_path
        self.path_cache[original_path] = original_path
        return original_path

    def get_children(self, path):
        self.benchmark.start_timer('zim_time')
        try:
            entry = self.zim.get_entry_by_path(path)
        except KeyError:
            with self.error_lock:
                self.errors.append({
                    'source_path': path,
                    'target_path': path,
                    'href': None,
                    'error_type': 'missing_article'
                })
            return set()
        finally:
            self.benchmark.stop_timer('zim_time', 'zim_operations')

        self.benchmark.start_timer('zim_time')
        try:
            html = bytes(entry.get_item().content)
        finally:
            self.benchmark.stop_timer('zim_time', 'zim_operations')

        start_parse = thread_time()

        try:
            document = lhtml.document_fromstring(html, parser=self.get_parser())
            matches = self.get_article_container_xpath()(document)
            article = matches[0] if matches else None
        finally:
            self.benchmark.increment('parse_time', thread_time() - start_parse)

        if article is None:
            start_parse = thread_time()

            try:
                if any(link.get('href', '').endswith('download_error_placeholder.css') for link in document.iter('link')):
                    with self.error_lock:
                        self.errors.append({
                            'source_path': path,
                            'target_path': path,
                            'href': None,
                            'error_type': 'unavailable_article'
                        })
                    return set()
            finally:
                self.benchmark.increment('parse_time', thread_time() - start_parse)

            print(f'\nExtraction Failed: {path}')
            print(f'MIME type: {entry.get_item().mimetype}')
            print(f'HTML length: {len(html)}')
            print('Page title:', document.findtext('head/title'))
            print('Head:', *(lhtml.tostring(node, encoding='unicode') for node in document.findall('head')))
            print('Body:', *(lhtml.tostring(node, encoding='unicode') for node in document.findall('body')))
            raise RuntimeError(f'Article container missing: {path}')

        start_link = thread_time()
        try:
            paths = {}
            source_segments = path.split('/')[:-1]
            stack = list(article.iterchildren())

            while stack:
                element = stack.pop()
                if not isinstance(element.tag, str):
                    continue

                classes = element.get('class', '').split()
                if element.tag in excluded_tags or not excluded_classes.isdisjoint(classes):
                    continue

                if element.tag == 'a' and 'href' in element.attrib:
                    href = element.attrib['href']

                    if 'external' not in classes:
                        normalized_path = normalize_link(href, path, source_segments)
                        if normalized_path is not None and not normalized_path.startswith('_assets_'):
                            paths.setdefault(normalized_path, href)

                stack.extend(element.iterchildren())

            resolved_paths = set()

            for child_path in paths:
                try:
                    resolved_path = self.resolve_path(child_path)
                    if not resolved_path.startswith('_assets_'):
                        resolved_paths.add(resolved_path)
                except KeyError:
                    with self.error_lock:
                        self.errors.append({
                            'source_path': path,
                            'target_path': child_path,
                            'href': paths[child_path],
                            'error_type': 'missing_path'
                        })
                    continue

            resolved_paths.discard(path)
        finally:
            self.benchmark.increment('link_processing_time', thread_time() - start_link)

        return resolved_paths


class GraphStore:
    def __init__(self, db_engine, benchmark):
        self.engine = db_engine
        self.benchmark = benchmark

    def initialize_seed(self, seed_entry, max_depth):
        self.benchmark.start_timer('sql_transaction_time')
        with self.engine.begin() as conn:
            self.benchmark.start_timer('sql_write_time')
            conn.execute(
                insert(articles).values(
                    path=seed_entry, scanned=False
                ).on_conflict_do_nothing(index_elements=['path'])
            )
            self.benchmark.stop_timer('sql_write_time', 'sql_writes')
        self.benchmark.stop_timer('sql_transaction_time')

        self.benchmark.start_timer('sql_transaction_time')
        with self.engine.begin() as conn:
            self.benchmark.start_timer('sql_read_time')
            article_id = conn.execute(
                articles.select().with_only_columns(articles.c.id).where(articles.c.path == seed_entry)
            ).scalar_one()
            self.benchmark.stop_timer('sql_read_time', 'sql_reads')

            self.benchmark.start_timer('sql_write_time')
            conn.execute(
                insert(seeds).values(article_id=article_id, max_depth=max_depth).on_conflict_do_update(
                    index_elements=['article_id'],
                    set_={'max_depth': max_depth},
                    where=seeds.c.max_depth < max_depth
                )
            )
            self.benchmark.stop_timer('sql_write_time', 'sql_writes')

            self.benchmark.start_timer('sql_read_time')
            seed_id = conn.execute(
                sa.select(seeds.c.id).where(seeds.c.article_id == article_id)
            ).scalar_one()
            self.benchmark.stop_timer('sql_read_time', 'sql_reads')

            self.benchmark.start_timer('sql_write_time')
            conn.execute(
                insert(seed_nodes).values(
                    seed_id=seed_id,
                    article_id=article_id,
                    depth=1,
                    expanded=False
                ).on_conflict_do_nothing(
                    index_elements=['seed_id', 'article_id']
                )
            )
            self.benchmark.stop_timer('sql_write_time', 'sql_writes')
        self.benchmark.stop_timer('sql_transaction_time')

        return seed_id

    def get_stored_children(self, parent_ids):
        child_articles = articles.alias('child_articles')
        query = (
            sa.select(articles.c.id, child_articles.c.path)
            .select_from(
                articles
                .outerjoin(edges, edges.c.parent_id == articles.c.id)
                .outerjoin(child_articles, child_articles.c.id == edges.c.child_id)
            )
            .where(articles.c.id.in_(parent_ids), articles.c.scanned.is_(True))
        )
        stored_children = defaultdict(set)

        with self.engine.connect() as conn:
            self.benchmark.start_timer('sql_read_time')
            for parent_id, child_path in conn.execute(query):
                children = stored_children[parent_id]
                if child_path is not None and not child_path.startswith('_assets_'):
                    children.add(child_path)
            self.benchmark.stop_timer('sql_read_time', 'sql_reads')

        return dict(stored_children)

    def store_children(self, parent_batch, seed_id, depth,
                       article_ids, batch_new_children, errors):
        self.benchmark.start_timer('sql_transaction_time')
        child_paths = {path for _, children, _ in parent_batch for path in children}
        missing_paths = child_paths - article_ids.keys()
        with self.engine.begin() as conn:
            for batch in batches(sorted(missing_paths), 15000):
                self.benchmark.start_timer('sql_write_time')
                conn.exec_driver_sql(
                    'INSERT INTO articles (path, scanned) VALUES (?, ?) '
                    'ON CONFLICT (path) DO NOTHING',
                    [(path, False) for path in batch]
                )
                self.benchmark.stop_timer('sql_write_time', 'sql_writes')

            batch_child_ids = {path: article_ids[path] for path in child_paths - missing_paths}
            for batch in batches(missing_paths, 30000):
                self.benchmark.start_timer('sql_read_time')
                rows = conn.execute(
                    sa.select(articles.c.path, articles.c.id)
                    .where(articles.c.path.in_(batch))
                )
                batch_child_ids.update(rows.all())
                self.benchmark.stop_timer('sql_read_time', 'sql_reads')

            edge_rows = (
                (parent_id, child_id)
                for parent_id, children, cache_hit in sorted(parent_batch, key=lambda row: row[0])
                if not cache_hit
                for child_id in sorted(batch_child_ids[path] for path in children)
            )
            while True:
                batch = list(islice(edge_rows, 15000))
                if not batch:
                    break
                self.benchmark.start_timer('sql_write_time')
                conn.exec_driver_sql(
                    'INSERT INTO edges (parent_id, child_id) VALUES (?, ?) '
                    'ON CONFLICT (parent_id, child_id) DO NOTHING',
                    batch
                )
                self.benchmark.stop_timer('sql_write_time', 'sql_writes')

            seed_node_rows = (
            (seed_id, batch_child_ids[path], depth, False)
                for path in batch_new_children
            )
            for batch in batches(seed_node_rows, 7500):
                self.benchmark.start_timer('sql_write_time')
                conn.exec_driver_sql(
                    'INSERT INTO seed_nodes (seed_id, article_id, depth, expanded) '
                    'VALUES (?, ?, ?, ?) '
                    'ON CONFLICT (seed_id, article_id) DO NOTHING',
                    batch
                )
                self.benchmark.stop_timer('sql_write_time', 'sql_writes')

            parent_ids = [parent_id for parent_id, _, _ in parent_batch]
            unscanned_parent_ids = [
                parent_id for parent_id, _, cache_hit in parent_batch
                if not cache_hit
            ]

            if unscanned_parent_ids:
                self.benchmark.start_timer('sql_write_time')
                conn.execute(
                    sa.update(articles)
                    .where(articles.c.id.in_(unscanned_parent_ids))
                    .values(scanned=True)
                )
                self.benchmark.stop_timer('sql_write_time', 'sql_writes')

            self.benchmark.start_timer('sql_write_time')
            conn.execute(
                sa.update(seed_nodes)
                .where(
                    seed_nodes.c.seed_id == seed_id,
                    seed_nodes.c.article_id.in_(parent_ids)
                )
                .values(expanded=True)
            )
            self.benchmark.stop_timer('sql_write_time', 'sql_writes')

            self.store_errors(conn, errors)

        article_ids.update((path, batch_child_ids[path]) for path in missing_paths)
        self.benchmark.stop_timer('sql_transaction_time')

    def get_article_ids(self, paths):
        article_ids = {}

        with self.engine.connect() as conn:
            for batch in batches(paths, 30000):
                self.benchmark.start_timer('sql_read_time')
                rows = conn.execute(
                    sa.select(articles.c.path, articles.c.id)
                    .where(articles.c.path.in_(batch))
                )
                article_ids.update(rows.all())
                self.benchmark.stop_timer('sql_read_time', 'sql_reads')

        return article_ids

    def store_errors(self, conn, errors):
        if errors:
            self.benchmark.start_timer('sql_write_time')
            conn.exec_driver_sql(
                'INSERT INTO crawl_errors (source_path, target_path, href, error_type) '
                'VALUES (?, ?, ?, ?) '
                'ON CONFLICT (source_path, target_path, error_type) DO UPDATE '
                'SET occurrences = crawl_errors.occurrences + 1 ',
                [
                    (error['source_path'], error['target_path'],
                     error['href'], error['error_type'])
                    for error in errors
                ]
            )
            self.benchmark.stop_timer('sql_write_time', 'sql_writes')


class Crawler:
    def __init__(self, reader, store, benchmark):
        self.reader = reader
        self.store = store
        self.benchmark = benchmark
        self.max_workers = 8

    def crawl(self, seed_entry, seed_id, max_depth):
        depth = 1
        frontier = [seed_entry]
        visited = {seed_entry}
        article_ids = {}

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            while frontier and depth < max_depth:
                frontier.sort()
                self.benchmark.metrics['frontier_sizes'][depth] = len(frontier)
                next_frontier = []
                parent_batch = []
                batch_new_children = set()
                batch_edge_count = 0
                uncached = {path for path in frontier if path not in article_ids}

                if uncached:
                    article_ids.update(self.store.get_article_ids(uncached))

                for path_batch in batches(frontier, 256):
                    parent_ids = [article_ids[path] for path in path_batch]
                    stored_children = self.store.get_stored_children(parent_ids)

                    unscanned_paths = [
                        path for path in path_batch
                        if article_ids[path] not in stored_children
                    ]

                    extracted_children = {
                        path: executor.submit(self.reader.get_children, path)
                        for path in unscanned_paths
                    }

                    for path in path_batch:
                        self.benchmark.increment('articles_visited')
                        parent_id = article_ids[path]
                        children = stored_children.get(parent_id)
                        cache_hit = children is not None

                        if children is None:
                            self.benchmark.increment('cache_misses')
                            children = extracted_children.pop(path).result()
                        else:
                            self.benchmark.increment('cache_hits')

                        if parent_batch and (len(parent_batch) >= 1024 or batch_edge_count + len(children) > 120000):
                            self.store.store_children(parent_batch, seed_id, depth + 1,
                                                      article_ids, batch_new_children, self.reader.drain_errors())
                            parent_batch.clear()
                            batch_new_children.clear()
                            batch_edge_count = 0

                        parent_batch.append((parent_id, children, cache_hit))
                        batch_edge_count += len(children)
                        self.benchmark.increment('edges_processed', len(children))
                        new_children = children - visited
                        batch_new_children.update(new_children)

                        if depth + 1 < max_depth:
                            next_frontier.extend(new_children)

                        visited.update(new_children)

                if parent_batch:
                    self.store.store_children(parent_batch, seed_id, depth + 1,
                                              article_ids, batch_new_children, self.reader.drain_errors())
                frontier = next_frontier
                depth += 1


def main():
    benchmark = Benchmark()
    app_plugs = projects / 'ontology' / 'app_plugs'
    reader = ZimReader(zim_path, benchmark, app_plugs)
    store = GraphStore(engine, benchmark)

    seed = sys.argv[1] if len(sys.argv) > 1 else input('Seed article: ').strip()
    max_depth = int(sys.argv[2] if len(sys.argv) > 2 else input('Maximum depth: ').strip())

    try:
        seed_entry = reader.resolve_path(seed)
    except KeyError:
        seed = input('That was not a valid seed. Try something useful (e.g. Mathematics): ').strip()
        seed_entry = reader.resolve_path(seed)

    seed_id = store.initialize_seed(seed_entry, max_depth)
    crawler = Crawler(reader, store, benchmark)
    crawler.crawl(seed_entry, seed_id, max_depth)

    benchmark.finalize(db_path)
    results_path = Path(__file__).resolve().parent / 'benchmarks' / 'results.csv'
    row = {
        'version': sys.argv[3] if len(sys.argv) > 3 else '',
        'test_id': sys.argv[4] if len(sys.argv) > 4 else '',
        'seed': seed,
        'depth': max_depth,
        **benchmark.metrics
    }
    row['frontier_sizes'] = json.dumps(row['frontier_sizes'])

    with results_path.open('r', newline='', encoding='utf-8') as file:
        columns = next(csv.reader(file))

    with results_path.open('a', newline='', encoding='utf-8') as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writerow(row)

if __name__ == '__main__':
    main()
