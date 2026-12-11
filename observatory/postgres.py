"""Backend-only PostgreSQL adapter; shares the SQLite repository's domain rules."""
import atexit
import os
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path
import psycopg
from psycopg.rows import dict_row
from psycopg import sql
from psycopg_pool import ConnectionPool
from .repository import Repository


def connection_options(url=None,certificate=None):
    url=url or os.getenv('DATABASE_URL')
    certificate=certificate or os.getenv('PGSSLROOTCERT')
    if not url:raise ValueError('DATABASE_URL is required.')
    if not certificate or not Path(certificate).is_file():raise ValueError('PGSSLROOTCERT must point to the database CA certificate.')
    return {'conninfo':url,'sslmode':'verify-full','sslrootcert':str(Path(certificate).resolve()),'connect_timeout':12,'prepare_threshold':None,'row_factory':dict_row}


def postgres_sql(sql):
    ignore=bool(re.match(r'^\s*insert or ignore\b',sql,re.I))
    sql=re.sub(r'insert or ignore\b','insert',sql,flags=re.I).replace('?','%s')
    return sql+' on conflict do nothing' if ignore else sql


class Connection:
    def __init__(self,connection):self.connection=connection
    def execute(self,sql,parameters=()):
        if sql.strip().upper()=='BEGIN IMMEDIATE':
            # connect() already owns the transaction and domain lock.
            return self.connection.cursor()
        try:return self.connection.execute(postgres_sql(sql),parameters)
        except psycopg.IntegrityError as error:raise sqlite3.IntegrityError('Database constraint violation.') from error


class PostgresRepository(Repository):
    def __init__(self,url=None,certificate=None,schema='presyowatch'):
        if not re.fullmatch(r'presyowatch(?:_test_[a-f0-9]+)?',schema):raise ValueError('Invalid database schema.')
        self.schema=schema
        options=connection_options(url,certificate)
        conninfo=options.pop('conninfo')
        self.pool=ConnectionPool(conninfo,kwargs=options,min_size=0,max_size=6,timeout=15,open=True)
        atexit.register(self.close)
        # Explicit migration/transfer commands create tables; startup never seeds.
        self.one('select id from users limit 1')

    @contextmanager
    def connect(self):
        with self.pool.connection() as connection:
            with connection.transaction():
                connection.execute(sql.SQL('set local search_path={}').format(sql.Identifier(self.schema)))
                connection.execute('select pg_advisory_xact_lock(73180101)')
                yield Connection(connection)

    def close(self):self.pool.close()
