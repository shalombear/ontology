import re
import json
from time import perf_counter
from pathlib import Path
from urllib.parse import unquote
from itertools import islice
from concurrent.futures import ThreadPoolExecutor
from threading import Lock, local

from lxml import etree, html as lhtml
import sqlalchemy as sa
from libzim.reader import Archive

from database import engine, articles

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
    def __init__(self, archive_path, app_plugs, db_plugs):
        self.zim = Archive(archive_path)
        self.path_cache = {}
        self.errors = []
        self.error_lock = Lock()
        self.thread_local = local()
        self.plugged_paths = set()

        for plug_path in app_plugs.glob('*_plug.json'):
            plug = json.loads(plug_path.read_text(encoding='utf-8'))
            for alias in plug['aliases']:
                self.path_cache[alias] = plug['destination_path']

        for plug_path in db_plugs.glob('*_plug.json'):
            plug = json.loads(plug_path.read_text(encoding='utf-8'))
            self.plugged_paths.add(plug['parent_path'])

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

    def get_children(self, entry):
        path = entry.path

        try:
            if self._resolve_entry(entry) != path:
                return None
        except KeyError:
            with self.error_lock:
                self.errors.append({
                    'source_path': path,
                    'target_path': path,
                    'href': None,
                    'error_type': 'unresolved_entry'
                })
            return None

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

    def store_children(self, parent_batch, article_ids, errors):
        child_paths = {path for _, _, children, in parent_batch for path in children}
        parent_paths = {path for path, _, _ in parent_batch}
        parent_zim_ids = {path: zim_id for path, zim_id, _ in parent_batch}
        missing_paths = (parent_paths | child_paths) - article_ids.keys()
        with self.engine.begin() as conn:
            for batch in batches(sorted(parent_zim_ids.items()), 15000):
                conn.exec_driver_sql(
                    'INSERT INTO articles (path, zim_entry_id) VALUES (?, ?) '
                    'ON CONFLICT (path) DO UPDATE '
                    'SET zim_entry_id = excluded.zim_entry_id ',
                    batch
                )

            for batch in batches(sorted(missing_paths - parent_paths), 15000):
                conn.exec_driver_sql(
                    'INSERT INTO articles (path) VALUES (?) '
                    'ON CONFLICT (path) DO NOTHING',
                    [(path,) for path in batch]
                )

            batch_article_ids = {
                path: article_ids[path]
                for path in (parent_paths | child_paths) - missing_paths
            }
            for batch in batches(missing_paths, 30000):
                rows = conn.execute(
                    sa.select(articles.c.path, articles.c.id)
                    .where(articles.c.path.in_(batch))
                )
                batch_article_ids.update(rows.all())

            edge_rows = (
                (batch_article_ids[parent_path], child_id)
                for parent_path, _, children in sorted(
                parent_batch, key=lambda row: batch_article_ids[row[0]]
            )
                for child_id in sorted(batch_article_ids[path] for path in children)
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

            self.store_errors(conn, errors)

        article_ids.update((path, batch_article_ids[path]) for path in missing_paths)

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


class ArchiveScanner:
    def __init__(self, reader, store):
        self.reader = reader
        self.store = store
        self.max_workers = 8

    def scan(self):
        article_ids = {}
        articles_extracted = 0
        edges_extracted = 0
        scan_start = perf_counter()
        parent_batch = []
        batch_edge_count = 0
        db_write_time = 0.0
        extraction_wait_time = 0.0

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            entries = self.reader.zim.iter_efficient()
            entries = (
                entry for entry in entries
                if not entry.is_redirect
                and not entry.path.startswith(('_assets_', 'Portal:'))
            and entry.path not in self.reader.plugged_paths
                and entry.get_item().mimetype == 'text/html'
            )
            entry_batches = iter(batches(entries, 256))
            submit_extraction = lambda entries: {
                entry.path: executor.submit(self.reader.get_children, entry)
                for entry in entries
            }
            entry_batch = next(entry_batches, None)
            if entry_batch is not None:
                extracted_children = submit_extraction(entry_batch)

            while entry_batch is not None:
                next_batch = next(entry_batches, None)
                if next_batch is not None:
                    next_extracted = submit_extraction(next_batch)

                for entry in entry_batch:
                    path = entry.path
                    wait_start = perf_counter()
                    children = extracted_children.pop(path).result()
                    extraction_wait_time += perf_counter() - wait_start

                    if children is None:
                        continue

                    if parent_batch and (
                        len(parent_batch) >=4096
                        or batch_edge_count + len(children) > 480000
                    ):
                        write_start = perf_counter()
                        self.store.store_children(
                            parent_batch, article_ids, self.reader.drain_errors()
                        )
                        db_write_time += perf_counter() - write_start
                        parent_batch.clear()
                        batch_edge_count = 0

                    parent_batch.append((path, entry._index, children))
                    batch_edge_count += len(children)
                    articles_extracted += 1
                    edges_extracted += len(children)

                entry_batch = next_batch
                if entry_batch is not None:
                    extracted_children = next_extracted

        errors = self.reader.drain_errors()
        if parent_batch or errors:
            write_start = perf_counter()
            self.store.store_children(
                parent_batch, article_ids, errors
            )
            db_write_time += perf_counter() - write_start

        return {
            'articles_extracted': articles_extracted,
            'edges_extracted': edges_extracted,
            'elapsed_seconds': perf_counter() - scan_start,
            'db_write_time': db_write_time,
            'extraction_wait_time': extraction_wait_time,
        }

def main():
    app_plugs = projects / 'ontology' / 'app_plugs'
    db_plugs = projects / 'ontology' / 'db_plugs'
    reader = ZimReader(zim_path, app_plugs, db_plugs)
    store = GraphStore(engine)

    scanner = ArchiveScanner(reader, store)
    metrics = scanner.scan()
    print('Metrics:', json.dumps(metrics))


if __name__ == '__main__':
    main()
