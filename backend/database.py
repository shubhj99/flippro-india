from pathlib import Path
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATABASE = f'sqlite:///{(ROOT / "flippro.sqlite3").as_posix()}'


def setup_database(database_url):
    url = make_url(database_url)
    options = {}
    if url.get_backend_name() == 'sqlite':
        options['connect_args'] = {'check_same_thread': False, 'timeout': 15}
        if url.database in (None, '', ':memory:'):
            options['poolclass'] = StaticPool
    engine = create_engine(url, hide_parameters=True, **options)
    if url.get_backend_name() == 'sqlite':
        @event.listens_for(engine, 'connect')
        def enable_foreign_keys(connection, _):
            connection.execute('PRAGMA foreign_keys = ON')

    return engine, sessionmaker(engine, expire_on_commit=False)


def get_session(request: Request):
    with request.app.state.session_factory() as session:
        yield session


DB = Annotated[Session, Depends(get_session)]
