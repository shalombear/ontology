import json
from pathlib import Path

import sqlalchemy as sa
from sqlalchemy import event
from sqlalchemy.dialects.sqlite import insert

projects = Path(__file__).resolve().parent.parent
db_path = projects / 'data' / 'db' / 'wikipull.db'
db_path.parent.mkdir(parents=True, exist_ok=True)

engine = sa.create_engine(f"sqlite:///{db_path.as_posix()}")


@event.listens_for(engine, "connect")
def configure_connection(dbapi_connection, _connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA page_size=16384")
    cursor.execute("PRAGMA cache_size=-4194304")
    cursor.close()


metadata = sa.MetaData()

articles = sa.Table(
    'articles', metadata,
    sa.Column('id', sa.Integer, primary_key=True),
    sa.Column('path', sa.String, unique=True, nullable=False),
    sa.Column('scanned', sa.Boolean, nullable=False, server_default='0')
)

edges = sa.Table(
    'edges', metadata,
    sa.Column('parent_id', sa.Integer, sa.ForeignKey('articles.id'), nullable=False),
    sa.Column('child_id', sa.Integer, sa.ForeignKey('articles.id'), nullable=False),
    sa.PrimaryKeyConstraint('parent_id', 'child_id'),
    sqlite_with_rowid = False
)

seeds = sa.Table(
    'seeds', metadata,
    sa.Column('id', sa.Integer, primary_key=True),
    sa.Column('article_id', sa.Integer, sa.ForeignKey('articles.id'), nullable=False, unique=True),
    sa.Column('max_depth', sa.Integer, nullable=False)
)

seed_nodes = sa.Table(
    'seed_nodes', metadata,
    sa.Column('seed_id', sa.Integer, sa.ForeignKey('seeds.id'), nullable=False),
    sa.Column('article_id', sa.Integer, sa.ForeignKey('articles.id'), nullable=False),
    sa.Column('depth', sa.Integer, nullable=False),
    sa.Column('expanded', sa.Boolean, nullable=False, server_default='0'),
    sa.PrimaryKeyConstraint('seed_id', 'article_id'),
    sqlite_with_rowid = False
)

crawl_errors = sa.Table(
    'crawl_errors', metadata,
    sa.Column('id', sa.Integer, primary_key=True),
    sa.Column('source_path', sa.Text, nullable=False),
    sa.Column('target_path', sa.Text, nullable=False),
    sa.Column('href', sa.Text),
    sa.Column('error_type', sa.Text, nullable=False),
    sa.Column('occurrences', sa.Integer, nullable=False, server_default='1'),
    sa.UniqueConstraint('source_path', 'target_path', 'error_type')
)


def load_plug(plug_path):
    plug = json.loads(plug_path.read_text(encoding='utf-8'))
    parent_path = plug['parent_path']
    child_paths = plug['links']

    with engine.begin() as conn:
        conn.execute(
            insert(articles).on_conflict_do_nothing(index_elements=['path']),
            [{'path': path} for path in [parent_path, *child_paths]]
        )
        article_ids = dict(conn.execute(
            sa.select(articles.c.path, articles.c.id)
            .where(articles.c.path.in_([parent_path, *child_paths]))
        ).all())

        parent_id = article_ids[parent_path]
        edge_rows = [
            {'parent_id': parent_id, 'child_id': article_ids[path]}
            for path in child_paths
            if path != parent_path
        ]

        if edge_rows:
            conn.execute(
                insert(edges).on_conflict_do_nothing(index_elements=['parent_id', 'child_id']),
                edge_rows,
            )
            conn.execute(sa.update(articles).where(articles.c.id == parent_id).values(scanned=True))


def load_plugs():
    db_plugs = projects / 'ontology' / 'db_plugs'
    for plug_path in sorted(db_plugs.glob('*_plug.json')):
        load_plug(plug_path)

if __name__ == '__main__':
    metadata.create_all(engine)
    load_plugs()
