"""Apply only the dedicated PresyoWatch schema; never seed on hosted startup."""
from pathlib import Path
from dotenv import load_dotenv
import psycopg
from observatory.postgres import connection_options

def migrate():
    load_dotenv()
    with psycopg.connect(**connection_options()) as connection:
        connection.execute(Path('supabase/schema.sql').read_text(encoding='utf-8'),prepare=False)
    print('PresyoWatch PostgreSQL schema is ready.')

if __name__=='__main__':migrate()
