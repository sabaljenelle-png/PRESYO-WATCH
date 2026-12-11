"""Transfer a coherent local snapshot into an empty dedicated project."""
import os
import sqlite3
from pathlib import Path
from datetime import datetime,timezone
from dotenv import load_dotenv
import psycopg
from psycopg import sql
from observatory.postgres import connection_options

TABLES=['markets','commodities','users','prices','alerts','audit_logs','pipeline_runs']

def import_local():
    load_dotenv()
    if os.getenv('IMPORT_CONFIRM')!='EMPTY_PRESYOWATCH_DATABASE':raise ValueError('Set IMPORT_CONFIRM=EMPTY_PRESYOWATCH_DATABASE for this one-time transfer.')
    file=Path(os.getenv('DATABASE_FILE','data/prices.sqlite')).resolve()
    if not file.is_file():raise ValueError('Local price database was not found.')
    source=sqlite3.connect(file.as_uri()+'?mode=ro',uri=True)
    source.row_factory=sqlite3.Row
    backup_dir=Path('data/backups');backup_dir.mkdir(parents=True,exist_ok=True)
    backup=backup_dir/('before-supabase-'+datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')+'.sqlite')
    try:
        with sqlite3.connect(backup) as target:source.backup(target)
    finally:source.close()
    snapshot=sqlite3.connect(backup);snapshot.row_factory=sqlite3.Row
    try:rows={table:[dict(row) for row in snapshot.execute('select * from '+table)] for table in TABLES}
    finally:snapshot.close()
    with psycopg.connect(**connection_options()) as connection:
        connection.execute('set local search_path=presyowatch')
        connection.execute('select pg_advisory_xact_lock(73180101)')
        for table in TABLES:
            if connection.execute(sql.SQL('select 1 from {} limit 1').format(sql.Identifier(table))).fetchone():raise ValueError('Destination is not empty; import stopped without changes.')
        for table in TABLES:
            if not rows[table]:continue
            columns=list(rows[table][0])
            statement=sql.SQL('insert into {} ({}) values ({})').format(sql.Identifier(table),sql.SQL(',').join(map(sql.Identifier,columns)),sql.SQL(',').join(sql.Placeholder() for _ in columns))
            with connection.cursor() as cursor:cursor.executemany(statement,[tuple(row[col] for col in columns) for row in rows[table]])
        for table in TABLES:
            actual=connection.execute(sql.SQL('select * from {} order by id').format(sql.Identifier(table))).fetchall()
            if actual!=sorted(rows[table],key=lambda row:row['id']):raise ValueError('Data verification failed for '+table+'; transfer rolled back.')
    print('Imported and verified all records, including original password hashes and history:')
    print({table:len(items) for table,items in rows.items()})
    print('Local database unchanged; backup saved under data/backups/.')

if __name__=='__main__':import_local()
