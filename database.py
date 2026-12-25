from pathlib import Path

import sqlalchemy as sa
from sqlalchemy import event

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
    sa.Column('zim_entry_id', sa.Integer, unique=True, nullable=True)
)

edges = sa.Table(
    'edges', metadata,
    sa.Column('parent_id', sa.Integer, sa.ForeignKey('articles.id'), nullable=False),
    sa.Column('child_id', sa.Integer, sa.ForeignKey('articles.id'), nullable=False),
    sa.PrimaryKeyConstraint('parent_id', 'child_id'),
    sqlite_with_rowid = False
)

crawl_errors = sa.Table(
    'crawl_errors', metadata,
    sa.Column('id', sa.Integer, primary_key=True),
    sa.Column('source_path', sa.Text, nullable=False),
    sa.Column('target_path', sa.Text, nullable=False),
    sa.Column('href', sa.Text),
    sa.Column('error_type', sa.Text, nullable=False),
    sa.UniqueConstraint('source_path', 'target_path', 'error_type')
)

if __name__ == '__main__':
    metadata.create_all(engine)
