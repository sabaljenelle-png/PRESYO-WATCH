import os
from dotenv import load_dotenv
from observatory.repository import Repository
from observatory.seed import populate,write_csv,PASSWORD
load_dotenv()
if __name__=='__main__':
    if os.getenv('DATABASE_URL'):raise SystemExit('Cloud seeding is disabled. Use the explicit migration/import commands; do not overwrite hosted data.')
    repository=Repository(os.getenv('DATABASE_FILE','data/prices.sqlite'));print(populate(repository));write_csv();print('20 users per role: monitor01@example.test / market_admin01@example.test / consumer01@example.test. Password: '+PASSWORD)
