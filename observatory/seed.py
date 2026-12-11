from datetime import date,timedelta
from pathlib import Path
import csv
import uuid
from werkzeug.security import generate_password_hash
from .repository import now
from .domain import local_today

PASSWORD='StudyOnly!2026'
CATALOG=[('Rice, regular milled','kg','Grains',6500),('Rice, well milled','kg','Grains',7500),('Rice, premium','kg','Grains',9000),('White sugar','kg','Pantry',11000),('Brown sugar','kg','Pantry',10000),('Eggs, medium','piece','Protein',1200),('Eggs, large','piece','Protein',1500),('Chicken, whole','kg','Protein',28000),('Pork, shoulder','kg','Protein',45000),('Milkfish','kg','Protein',28000),('Tilapia','kg','Protein',22000),('Tomato','kg','Produce',18000),('Red onion','kg','Produce',25000),('Garlic','kg','Produce',22000),('Potato','kg','Produce',18000),('Eggplant','kg','Produce',14000),('Cabbage','kg','Produce',14000),('Cooking oil','liter','Pantry',20000),('Salt','kg','Pantry',5000),('Coffee, ground','250g','Pantry',25000)]


def stable(label):return str(uuid.uuid5(uuid.NAMESPACE_URL,'presyowatch/'+label))


def populate(repository,per_role=20,market_count=20,commodity_count=20):
    with repository.connect() as db:
        for i in range(market_count):db.execute('insert or ignore into markets values(?,?,?)',(f'market-{i+1:02d}',f'Sample Market {i+1:02d}',f'Study District {i%5+1}'))
        for i,(name,unit,category,ceiling) in enumerate(CATALOG[:commodity_count]):db.execute('insert or ignore into commodities values(?,?,?,?,?,?)',(f'item-{i+1:02d}',name,unit,category,ceiling,10))
        for role in ['monitor','market_admin','consumer']:
            for i in range(per_role):
                email=f'{role}{i+1:02d}@example.test'
                if not db.execute('select 1 from users where email=?',(email,)).fetchone():db.execute('insert into users values(?,?,?,?,?,?)',(stable(email),f'Sample {role.replace("_"," ")} {i+1}',email,generate_password_hash(PASSWORD),role,f'market-{i%market_count+1:02d}' if role=='market_admin' else None))
        monday=local_today()-timedelta(days=local_today().weekday())
        for market in range(market_count):
            for item,(_,unit,category,ceiling) in enumerate(CATALOG[:commodity_count]):
                for offset in range(4):
                    week=(monday-timedelta(weeks=3-offset)).isoformat()
                    price=round(ceiling*(.48+market*.003+offset*.015+(0.11 if offset==3 and market%3==0 else 0)))
                    identity=stable(f'price/{market}/{item}/{week}')
                    result=db.execute("insert or ignore into prices values(?,?,?,?,?,?,?,?,?)",(identity,f'market-{market+1:02d}',f'item-{item+1:02d}',week,price,ceiling,stable('monitor01@example.test'),'published',now()))
                    if result.rowcount:repository.audit(db,{'id':stable('monitor01@example.test')},'fictional_sample_published',identity)
        repository.rebuild_alerts(db)
    # Record genuine stage runs for each market, using a separate older draft week.
    from pipeline.run import run_pipeline
    user=repository.user(stable('monitor01@example.test'))
    old_week=(monday-timedelta(weeks=4)).isoformat()
    for market in range(market_count):
        market_id=f'market-{market+1:02d}'
        if not repository.one('select id from prices where market_id=? and commodity_id=? and week=?',(market_id,'item-01',old_week)):
            run_pipeline([{'market_id':market_id,'commodity_id':'item-01','week':old_week,'price':'30.00','unit':'kg'}],repository,user)
    return {table:repository.one('select count(*) n from '+table)['n'] for table in ['users','markets','commodities','prices','alerts','audit_logs','pipeline_runs']}


def write_csv(path='data/raw/prices.csv'):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    monday=local_today()-timedelta(days=local_today().weekday())
    with path.open('w',newline='',encoding='utf-8') as stream:
        writer=csv.writer(stream);writer.writerow(['market_id','commodity_id','week','price','unit'])
        for i in range(20):writer.writerow([f'market-{i+1:02d}','item-01',(monday-timedelta(weeks=5)).isoformat(),'29.50','kg'])
