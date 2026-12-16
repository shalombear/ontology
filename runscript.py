import sys
import re
import json
from pathlib import Path
from urllib.parse import unquote
from itertools import islice
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from threading import Lock, local

from lxml import etree, html as lhtml
import sqlalchemy as sa
from libzim.reader import Archive
from sqlalchemy.dialects.sqlite import insert

from database import engine, articles, edges, seeds, seed_nodes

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


class ZimReader:
    def __init__(self, archive_path, app_plugs):
        self.zim = Archive(archive_path)
        self.path_cache = {}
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

        try:
            entry = self.zim.get_entry_by_path(path)
        except KeyError:
            self.path_cache[path] = None
            raise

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
            target_entry = entry.get_redirect_entry()
            resolved_path = self._resolve_entry(target_entry, seen=seen)
            self.path_cache[original_path] = resolved_path
            return resolved_path

        item = entry.get_item()
        if item.size > 2048:
            self.path_cache[original_path] = original_path
            return original_path
        content = item.content
        has_mrm = re.search(rb'http-equiv\s*=', content[:512], re.IGNORECASE) is not None
        if has_mrm:
            document = lhtml.document_fromstring(bytes(content), parser=self.get_parser())
            refresh = self.get_meta_refresh_xpath()(document)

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

        html = bytes(entry.get_item().content)
        document = lhtml.document_fromstring(html, parser=self.get_parser())
        matches = self.get_article_container_xpath()(document)
        article = matches[0] if matches else None

        if article is None:

            if any(link.get('href', '').endswith('download_error_placeholder.css') for link in document.iter('link')):
                with self.error_lock:
                    self.errors.append({
                        'source_path': path,
                        'target_path': path,
                        'href': None,
                        'error_type': 'unavailable_article'
                    })
                return set()

            print(f'\nExtraction Failed: {path}')
            print(f'MIME type: {entry.get_item().mimetype}')
            print(f'HTML length: {len(html)}')
            print('Page title:', document.findtext('head/title'))
            print('Head:', *(lhtml.tostring(node, encoding='unicode') for node in document.findall('head')))
            print('Body:', *(lhtml.tostring(node, encoding='unicode') for node in document.findall('body')))
            raise RuntimeError(f'Article container missing: {path}')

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
                    if normalized_path is not None and not normalized_path.startswith(('_assets_', 'Portal:')):
                        paths.setdefault(normalized_path, href)

            stack.extend(element.iterchildren())

        resolved_paths = set()

        for child_path in paths:
            try:
                resolved_path = self.resolve_path(child_path)
                if not resolved_path.startswith(('_assets_', 'Portal:')):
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

        return resolved_paths


class GraphStore:
    def __init__(self, db_engine):
        self.engine = db_engine

    def initialize_seed(self, seed_entry, max_depth):
        with self.engine.begin() as conn:
            conn.execute(
                insert(articles).values(
                    path=seed_entry, scanned=False
                ).on_conflict_do_nothing(index_elements=['path'])
            )

        with self.engine.begin() as conn:
            article_id = conn.execute(
                articles.select().with_only_columns(articles.c.id).where(articles.c.path == seed_entry)
            ).scalar_one()

            conn.execute(
                insert(seeds).values(article_id=article_id, max_depth=max_depth).on_conflict_do_update(
                    index_elements=['article_id'],
                    set_={'max_depth': max_depth},
                    where=seeds.c.max_depth < max_depth
                )
            )

            seed_id = conn.execute(
                sa.select(seeds.c.id).where(seeds.c.article_id == article_id)
            ).scalar_one()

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
            for parent_id, child_path in conn.execute(query):
                children = stored_children[parent_id]
                if child_path is not None and not child_path.startswith(('_assets_', 'Portal:')):
                    children.add(child_path)

        return dict(stored_children)

    def store_children(self, parent_batch, seed_id, depth,
                       article_ids, batch_new_children, errors):
        child_paths = {path for _, children, _ in parent_batch for path in children}
        missing_paths = child_paths - article_ids.keys()
        with self.engine.begin() as conn:
            for batch in batches(sorted(missing_paths), 15000):
                conn.exec_driver_sql(
                    'INSERT INTO articles (path, scanned) VALUES (?, ?) '
                    'ON CONFLICT (path) DO NOTHING',
                    [(path, False) for path in batch]
                )

            batch_child_ids = {path: article_ids[path] for path in child_paths - missing_paths}
            for batch in batches(missing_paths, 30000):
                rows = conn.execute(
                    sa.select(articles.c.path, articles.c.id)
                    .where(articles.c.path.in_(batch))
                )
                batch_child_ids.update(rows.all())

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
                conn.exec_driver_sql(
                    'INSERT INTO edges (parent_id, child_id) VALUES (?, ?) '
                    'ON CONFLICT (parent_id, child_id) DO NOTHING',
                    batch
                )

            seed_node_rows = (
            (seed_id, batch_child_ids[path], depth, False)
                for path in batch_new_children
            )
            for batch in batches(seed_node_rows, 7500):
                conn.exec_driver_sql(
                    'INSERT INTO seed_nodes (seed_id, article_id, depth, expanded) '
                    'VALUES (?, ?, ?, ?) '
                    'ON CONFLICT (seed_id, article_id) DO NOTHING',
                    batch
                )

            parent_ids = [parent_id for parent_id, _, _ in parent_batch]
            unscanned_parent_ids = [
                parent_id for parent_id, _, cache_hit in parent_batch
                if not cache_hit
            ]

            if unscanned_parent_ids:
                conn.execute(
                    sa.update(articles)
                    .where(articles.c.id.in_(unscanned_parent_ids))
                    .values(scanned=True)
                )

            conn.execute(
                sa.update(seed_nodes)
                .where(
                    seed_nodes.c.seed_id == seed_id,
                    seed_nodes.c.article_id.in_(parent_ids)
                )
                .values(expanded=True)
            )

            self.store_errors(conn, errors)

        article_ids.update((path, batch_child_ids[path]) for path in missing_paths)

    def get_article_ids(self, paths):
        article_ids = {}

        with self.engine.connect() as conn:
            for batch in batches(paths, 30000):
                rows = conn.execute(
                    sa.select(articles.c.path, articles.c.id)
                    .where(articles.c.path.in_(batch))
                )
                article_ids.update(rows.all())

        return article_ids

    def store_errors(self, conn, errors):
        if errors:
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


class Crawler:
    def __init__(self, reader, store):
        self.reader = reader
        self.store = store
        self.max_workers = 8

    def crawl(self, seed_entry, seed_id, max_depth):
        depth = 1
        frontier = [seed_entry]
        visited = {seed_entry}
        article_ids = {}
        frontier_sizes = {1: 1}
        articles_extracted = 0

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            submit_extraction = lambda paths: {
                path: executor.submit(self.reader.get_children, path)
                for path in paths
            }

            def prepare_batch(path_batch):
                parent_ids  = [article_ids[path] for path in path_batch]
                stored_children = self.store.get_stored_children(parent_ids)

                unscanned_paths = [
                    path for path in path_batch
                    if article_ids[path] not in stored_children
                ]

                return (
                    stored_children,
                    submit_extraction(unscanned_paths),
                    len(unscanned_paths)
                )

            while frontier and depth < max_depth:
                frontier_sizes[depth + 1] = 0
                frontier.sort()
                next_frontier = []
                parent_batch = []
                batch_new_children = set()
                batch_edge_count = 0
                uncached = {path for path in frontier if path not in article_ids}

                if uncached:
                    article_ids.update(self.store.get_article_ids(uncached))

                path_batches = iter(batches(frontier, 256))
                path_batch = next(path_batches, None)
                stored_children, extracted_children, count = prepare_batch(path_batch)

                while path_batch is not None:
                    articles_extracted += count

                next_batch = next(path_batches, None)
                if next_batch is not None:
                    next_prepared = prepare_batch(next_batch)

                    for path in path_batch:
                        parent_id = article_ids[path]
                        children = stored_children.get(parent_id)
                        cache_hit = children is not None

                        if children is None:
                            children = extracted_children.pop(path).result()

                        if parent_batch and (len(parent_batch) >= 1024 or batch_edge_count + len(children) > 120000):
                            self.store.store_children(parent_batch, seed_id, depth + 1,
                                                      article_ids, batch_new_children, self.reader.drain_errors())
                            parent_batch.clear()
                            batch_new_children.clear()
                            batch_edge_count = 0

                        parent_batch.append((parent_id, children, cache_hit))
                        batch_edge_count += len(children)
                        new_children = children - visited
                        frontier_sizes[depth + 1] += len(new_children)
                        batch_new_children.update(new_children)

                        if depth + 1 < max_depth:
                            next_frontier.extend(new_children)

                        visited.update(new_children)
                    path_batch = next_batch
                    if path_batch is not None:
                        stored_children, extracted_children, count = next_prepared

                if parent_batch:
                    self.store.store_children(parent_batch, seed_id, depth + 1,
                                              article_ids, batch_new_children, self.reader.drain_errors())
                frontier = next_frontier
                depth += 1

        return {
            'frontier_sizes': frontier_sizes,
            'article_extraction_attempts': articles_extracted
        }


def main():
    app_plugs = projects / 'ontology' / 'app_plugs'
    reader = ZimReader(zim_path, app_plugs)
    store = GraphStore(engine)

    seed = sys.argv[1] if len(sys.argv) > 1 else input('Seed article: ').strip()
    max_depth = int(sys.argv[2] if len(sys.argv) > 2 else input('Maximum depth: ').strip())

    try:
        seed_entry = reader.resolve_path(seed)
    except KeyError:
        seed = input('That was not a valid seed. Try something useful (e.g. Mathematics): ').strip()
        seed_entry = reader.resolve_path(seed)

    seed_id = store.initialize_seed(seed_entry, max_depth)
    crawler = Crawler(reader, store)
    metrics = crawler.crawl(seed_entry, seed_id, max_depth)
    print('Metrics:', json.dumps(metrics))



if __name__ == '__main__':
    main()
