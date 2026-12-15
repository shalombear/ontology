import sys
import json
from runscript import ZimReader, zim_path, projects

reader = ZimReader(zim_path, projects / 'ontology' / 'app_plugs')
db_plugs = projects / 'ontology' / 'db_plugs'

def validate_path(path):
    try:
        resolved = reader.resolve_path(path)
    except KeyError:
        print(f'UNRESOLVED: {path}')
        return None

    if resolved != path:
        print(f'REDIRECT: {path} -> {resolved}')

    return resolved

write = '--write' in sys.argv

for plug_path in sorted(db_plugs.glob('*_plug.json')):
    print(f'\n{plug_path.name}')

    plug = json.loads(plug_path.read_text(encoding='utf-8'))

    parent = validate_path(plug['parent_path'])
    if parent is None:
        print('SKIPPING: unresolved_parent')
        continue

    links = set()

    for path in plug['links']:
        resolved = validate_path(path)
        if resolved is not None and resolved != parent:
            links.add(resolved)

    plug['parent_path'] = parent
    plug['links'] = sorted(links)

    if write:
        plug_path.write_text(
            json.dumps(plug, ensure_ascii=False, indent=2) + '\n',
            encoding='utf-8'
        )