import sys
import re
import tracemalloc
import csv
import json
from pathlib import Path
from time import perf_counter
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
article_container_xpath = etree.XPath(
    'id("mw-content-text")/descendant::*[contains(concat(" ", normalize-space(@class), " "), " mw-parser-output ")][1]'
)
meta_refresh_xpath = etree.XPath(
    '//meta[translate(@http-equiv, "ABCDEFGHIJKLMNOPQRSTUVWXYZ", '
    '"abcdefghijklmnopqrstuvwxyz") = "refresh"]'
)
edge_insert = insert(edges).on_conflict_do_nothing(index_elements=['parent_id', 'child_id'])
article_insert = insert(articles).on_conflict_do_nothing(index_elements=['path'])
seed_node_insert = insert(seed_nodes).on_conflict_do_update(
    index_elements=['seed_id', 'article_id'],
    set_={'depth': sa.literal_column('excluded.depth')},
    where=seed_nodes.c.depth == sa.literal_column('excluded.depth')
)
error_insert = insert(crawl_errors).on_conflict_do_update(
    index_elements=['source_path', 'target_path', 'error_type'],
    set_={'occurrences': crawl_errors.c.occurrences + 1},
)

drops = '.hatnote, .sidebar, .navbox, .mw-references-wrap, .mw-cite-backlink, .mw-editsection, .navbox-styles'
drops += ', .reference, .cite-bracket, .Z3988, .refbegin, .toclimit-3, style, .mw-empty-elt, .reflist'
drops += ', .references, .mw-references, .external-links, .authority-control, .sistersitebox, .metadata'
drops += ', .ambox, .ombox, .vertical-navbox, .infobox'
excluded_classes = {selector.strip()[1:] for selector in drops.split(',') if selector.strip().startswith('.')}
excluded_tags = {'style'}




def batches(items, size=1000):
    iterator = iter(items)
    while batch := list(islice(iterator, size)):
        yield batch


def normalize_link(href, source_path):
    path = href.split('#', 1)[0]
    if not path or path.lower().startswith(('http:', 'https:', 'geo:', '//')):
        return None
    segments = [] if path.startswith('/') else source_path.split('/')[:-1]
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

    def stop_timer(self, metric):
        with self.lock:
            self.active_timers[metric] -= 1
            if self.active_timers[metric] == 0:
                self.metrics[metric] += perf_counter() - self.timer_starts.pop(metric)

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
        self.cache_lock = Lock()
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

    def resolve_path(self, path, *, source_path=None, seen=None):
        if source_path is not None:
            path = normalize_link(path, source_path)
        if path is None:
            return None
        with self.cache_lock:
            if path in self.path_cache:
                return self.path_cache[path]

        self.benchmark.start_timer('zim_time')
        try:
            entry = self.zim.get_entry_by_path(path)
        finally:
            self.benchmark.stop_timer('zim_time')
            self.benchmark.increment('zim_operations')

        return self._resolve_entry(entry, seen=seen)

    def _resolve_entry(self, entry, *, seen=None):
        if seen is None:
            seen = set()

        original_path = entry.path

        with self.cache_lock:
            if original_path in self.path_cache:
                return self.path_cache[original_path]
        if original_path in seen:
            raise KeyError(f'Redirect cycle at {original_path!r}')
        seen.add(original_path)

        if entry.is_redirect:
            self.benchmark.start_timer('zim_time')
            try:
                target_entry = entry.get_redirect_entry()
            finally:
                self.benchmark.stop_timer('zim_time')
                self.benchmark.increment('zim_operations')

            resolved_path = self._resolve_entry(target_entry, seen=seen)
            with self.cache_lock:
                self.path_cache[original_path] = resolved_path
            return resolved_path

        self.benchmark.start_timer('zim_time')
        try:
            item = entry.get_item()
            if item.size > 2048:
                with self.cache_lock:
                    self.path_cache[original_path] = original_path
                return original_path
            content = item.content
        finally:
            self.benchmark.stop_timer('zim_time')
            self.benchmark.increment('zim_operations')
        has_mrm = re.search(rb'http-equiv\s*=', content[:512], re.IGNORECASE) is not None
        if has_mrm:
            self.benchmark.start_timer('parse_time')
            try:
                document = lhtml.document_fromstring(bytes(content), parser=self.get_parser())
                refresh = meta_refresh_xpath(document)
            finally:
                self.benchmark.stop_timer('parse_time')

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
                with self.cache_lock:
                    self.path_cache[original_path] = resolved_path

                return resolved_path
        with self.cache_lock:
            self.path_cache[original_path] = original_path
        return original_path

    def get_children(self, path):
        try:
            path = self.resolve_path(path)
        except KeyError:
            with self.error_lock:
                self.errors.append({
                    'source_path': path,
                    'target_path': path,
                    'href': None,
                    'error_type': 'missing_article'
                })
            return set()

        self.benchmark.start_timer('zim_time')
        try:
            entry = self.zim.get_entry_by_path(path)
        finally:
            self.benchmark.stop_timer('zim_time')
            self.benchmark.increment('zim_operations')

        self.benchmark.start_timer('zim_time')
        try:
            html = bytes(entry.get_item().content)
        finally:
            self.benchmark.stop_timer('zim_time')
            self.benchmark.increment('zim_operations')

        self.benchmark.start_timer('parse_time')
        try:
            document = lhtml.document_fromstring(html, parser=self.get_parser())
            matches = article_container_xpath(document)
            article = matches[0] if matches else None
        finally:
            self.benchmark.stop_timer('parse_time')

        if article is None:
            self.benchmark.start_timer('parse_time')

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
                self.benchmark.stop_timer('parse_time')

            print(f'\nExtraction Failed: {path}')
            print(f'MIME type: {entry.get_item().mimetype}')
            print(f'HTML length: {len(html)}')
            print('Page title:', document.findtext('head/title'))
            print('Head:', *(lhtml.tostring(node, encoding='unicode') for node in document.findall('head')))
            print('Body:', *(lhtml.tostring(node, encoding='unicode') for node in document.findall('body')))
            raise RuntimeError(f'Article container missing: {path}')

        self.benchmark.start_timer('link_processing_time')
        try:
            paths = {}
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
                        normalized_path = normalize_link(href, path)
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
            self.benchmark.stop_timer('link_processing_time')

        return resolved_paths


class GraphStore:
    def __init__(self, db_engine, benchmark):
        self.engine = db_engine
        self.benchmark = benchmark

    def initialize_seed(self, seed_entry, max_depth):
        start_sql = perf_counter()
        with self.engine.begin() as conn:
            start_write = perf_counter()
            conn.execute(
                insert(articles).values(
                    path=seed_entry, scanned=False
                ).on_conflict_do_nothing(index_elements=['path'])
            )
            self.benchmark.increment('sql_writes')
            self.benchmark.increment('sql_write_time', perf_counter() - start_write)
        self.benchmark.increment('sql_transaction_time', perf_counter() - start_sql)

        start_sql = perf_counter()
        with self.engine.begin() as conn:
            start_read = perf_counter()
            article_id = conn.execute(
                articles.select().with_only_columns(articles.c.id).where(articles.c.path == seed_entry)
            ).scalar_one()
            self.benchmark.increment('sql_reads')
            self.benchmark.increment('sql_read_time', perf_counter() - start_read)

            start_write = perf_counter()
            conn.execute(
                insert(seeds).values(article_id=article_id, max_depth=max_depth).on_conflict_do_update(
                    index_elements=['article_id'],
                    set_={'max_depth': max_depth},
                    where=seeds.c.max_depth < max_depth
                )
            )
            self.benchmark.increment('sql_writes')
            self.benchmark.increment('sql_write_time', perf_counter() - start_write)

            start_read = perf_counter()
            seed_id = conn.execute(
                sa.select(seeds.c.id).where(seeds.c.article_id == article_id)
            ).scalar_one()
            self.benchmark.increment('sql_reads')
            self.benchmark.increment('sql_read_time', perf_counter() - start_read)

            start_write = perf_counter()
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
            self.benchmark.increment('sql_writes')
            self.benchmark.increment('sql_write_time', perf_counter() - start_write)
        self.benchmark.increment('sql_transaction_time', perf_counter() - start_sql)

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
            start = perf_counter()
            for parent_id, child_path in conn.execute(query):
                children = stored_children[parent_id]
                if child_path is not None and not child_path.startswith('_assets_'):
                    children.add(child_path)

            self.benchmark.increment('sql_reads')
            self.benchmark.increment('sql_read_time', perf_counter() - start)

        return dict(stored_children)

    def store_children(self, parent_batch, seed_id, depth,
                       article_ids, batch_new_children, errors):
        start = perf_counter()
        child_paths = {path for _, children, _ in parent_batch for path in children}
        missing_paths = child_paths - article_ids.keys()
        with self.engine.begin() as conn:
            for batch in batches(sorted(missing_paths), 15000):
                start_write = perf_counter()
                conn.execute(
                    article_insert,
                    [
                        {'path': path, 'scanned': False}
                        for path in batch
                    ],
                )
                self.benchmark.increment('sql_writes')
                self.benchmark.increment('sql_write_time', perf_counter() - start_write)

            batch_child_ids = {path: article_ids[path] for path in child_paths - missing_paths}
            for batch in batches(missing_paths, 30000):
                start_read = perf_counter()
                rows = conn.execute(
                    sa.select(articles.c.path, articles.c.id)
                    .where(articles.c.path.in_(batch))
                )
                self.benchmark.increment('sql_reads')

                batch_child_ids.update(rows.all())
                self.benchmark.increment('sql_read_time', perf_counter() - start_read)

            edge_rows = (
                {'parent_id': parent_id, 'child_id': child_id}
                for parent_id, children, cache_hit in sorted(parent_batch, key=lambda row: row[0])
                if not cache_hit
                for child_id in sorted(batch_child_ids[path] for path in children)
            )
            while True:
                start_write = perf_counter()
                batch = list(islice(edge_rows, 15000))
                if not batch:
                    break
                conn.execute(edge_insert, batch)
                self.benchmark.increment('sql_writes')
                self.benchmark.increment('sql_write_time', perf_counter() - start_write)

            new_child_ids = (batch_child_ids[path] for path in batch_new_children)
            for batch in batches(new_child_ids, 7500):
                start_write = perf_counter()
                conn.execute(
                    seed_node_insert,
                    [
                        {
                            'seed_id': seed_id,
                            'article_id': child_id,
                            'depth': depth,
                            'expanded': False
                        }
                        for child_id in batch
                    ]
                )
                self.benchmark.increment('sql_writes')
                self.benchmark.increment('sql_write_time', perf_counter() - start_write)

            parent_ids = [parent_id for parent_id, _, _ in parent_batch]
            unscanned_parent_ids = [
                parent_id for parent_id, _, cache_hit in parent_batch
                if not cache_hit
            ]

            if unscanned_parent_ids:
                start_write = perf_counter()
                conn.execute(
                    sa.update(articles)
                    .where(articles.c.id.in_(unscanned_parent_ids))
                    .values(scanned=True)
                )
                self.benchmark.increment('sql_writes')
                self.benchmark.increment('sql_write_time', perf_counter() - start_write)

            start_write = perf_counter()
            conn.execute(
                sa.update(seed_nodes)
                .where(
                    seed_nodes.c.seed_id == seed_id,
                    seed_nodes.c.article_id.in_(parent_ids)
                )
                .values(expanded=True)
            )
            self.benchmark.increment('sql_writes')
            self.benchmark.increment('sql_write_time', perf_counter() - start_write)

            self.store_errors(conn, errors)

        article_ids.update((path, batch_child_ids[path]) for path in missing_paths)
        self.benchmark.increment('sql_transaction_time', perf_counter() - start)

    def get_article_ids(self, paths):
        article_ids = {}

        with self.engine.connect() as conn:
            for batch in batches(paths, 30000):
                start = perf_counter()
                rows = conn.execute(
                    sa.select(articles.c.path, articles.c.id)
                    .where(articles.c.path.in_(batch))
                )
                article_ids.update(rows.all())
                self.benchmark.increment('sql_reads')
                self.benchmark.increment('sql_read_time', perf_counter() - start)

        return article_ids

    def store_errors(self, conn, errors):
        if errors:
            start = perf_counter()
            conn.execute(error_insert, errors)
            self.benchmark.increment('sql_writes')
            self.benchmark.increment('sql_write_time', perf_counter() - start)


class Crawler:
    def __init__(self, reader, store, benchmark):
        self.reader = reader
        self.store = store
        self.benchmark = benchmark

    def crawl(self, seed_entry, seed_id, max_depth):
        depth = 1
        frontier = [seed_entry]
        visited = {seed_entry}
        article_ids = {}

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

                for path in path_batch:
                    self.benchmark.increment('articles_visited')
                    parent_id = article_ids[path]
                    children = stored_children.get(parent_id)
                    cache_hit = children is not None

                    if children is None:
                        self.benchmark.increment('cache_misses')
                        children = self.reader.get_children(path)
                    else:
                        self.benchmark.increment('cache_hits')

                    if parent_batch and (len(parent_batch) >= 1024 or batch_edge_count + len(children) > 120000):
                        self.store.store_children(parent_batch, seed_id, depth + 1,
                                                  article_ids, batch_new_children, self.reader.errors)
                        self.reader.errors.clear()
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
                                          article_ids, batch_new_children, self.reader.errors)
                self.reader.errors.clear()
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
    print(row)

    # with results_path.open('r', newline='', encoding='utf-8') as file:
    #     columns = next(csv.reader(file))
    #
    # with results_path.open('a', newline='', encoding='utf-8') as file:
    #     writer = csv.DictWriter(file, fieldnames=columns)
    #     writer.writerow(row)

if __name__ == '__main__':
    main()
