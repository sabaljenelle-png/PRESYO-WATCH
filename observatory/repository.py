import sqlite3
import json
import uuid
from pathlib import Path
from contextlib import contextmanager
from datetime import datetime, timezone, date, timedelta
from werkzeug.security import generate_password_hash, check_password_hash
from .domain import ValidationError, PriceObservation


class ConflictError(ValidationError):
    pass


def now():return datetime.now(timezone.utc).isoformat()


class Repository:
    def __init__(self,file='data/prices.sqlite',seed=True):
        self.file=str(file)
        Path(file).parent.mkdir(parents=True,exist_ok=True)
        with self.connect() as db:
            db.executescript('''
            PRAGMA journal_mode=WAL;
            create table if not exists markets(id text primary key,name text not null unique,area text not null);
            create table if not exists commodities(id text primary key,name text not null unique,unit text not null,category text not null,ceiling_cents integer not null check(ceiling_cents>0),alert_pct real not null check(alert_pct between 1 and 100));
            create table if not exists users(id text primary key,name text not null,email text not null unique,password_hash text not null,role text not null check(role in ('monitor','market_admin','consumer')),market_id text references markets(id));
            create table if not exists prices(id text primary key,market_id text not null references markets(id),commodity_id text not null references commodities(id),week text not null,price_cents integer not null check(price_cents>0),ceiling_cents integer not null check(ceiling_cents>0),owner_id text not null references users(id),status text not null check(status in ('draft','published')),created_at text not null,unique(market_id,commodity_id,week));
            create table if not exists alerts(id text primary key,price_id text not null unique references prices(id) on delete cascade,market_id text not null references markets(id),commodity_id text not null references commodities(id),week text not null,change_pct real not null,threshold real not null);
            create table if not exists audit_logs(id text primary key,actor_id text not null references users(id),action text not null,resource_id text,at text not null);
            create table if not exists pipeline_runs(id text primary key,owner_id text not null references users(id),started_at text not null,status text not null,payload text not null);
            create index if not exists price_week on prices(week,status);
            create index if not exists price_owner on prices(owner_id);
            ''')
        if seed and not self.one('select id from users limit 1'):
            from .seed import populate
            populate(self)

    @contextmanager
    def connect(self):
        db=sqlite3.connect(self.file,timeout=15)
        db.row_factory=sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        try:
            with db:yield db
        finally:db.close()

    def one(self,sql,parameters=()):
        with self.connect() as db:
            row=db.execute(sql,parameters).fetchone()
            return dict(row) if row else None

    def all(self,sql,parameters=()):
        with self.connect() as db:return [dict(row) for row in db.execute(sql,parameters)]

    def user(self,identity):
        row=self.one('select id,name,email,role,market_id from users where id=?',(identity,))
        return row

    def login(self,email,password):
        row=self.one('select * from users where email=?',(email.casefold(),))
        return self.user(row['id']) if row and check_password_hash(row['password_hash'],password) else None

    def register(self,name,email,password):
        identity=str(uuid.uuid4())
        try:
            with self.connect() as db:db.execute('insert into users values(?,?,?,?,?,?)',(identity,name,email.casefold(),generate_password_hash(password),'consumer',None))
        except sqlite3.IntegrityError as error:raise ConflictError('This email is already registered.') from error
        return self.user(identity)

    def prices(self,user=None):
        sql='select p.*,m.name market_name,c.name commodity_name,c.unit,c.category,c.alert_pct from prices p join markets m on m.id=p.market_id join commodities c on c.id=p.commodity_id'
        if not user or user['role']=='consumer':return self.all(sql+" where p.status='published' order by p.week desc,m.name,c.name")
        if user['role']=='market_admin':return self.all(sql+' where p.market_id=? order by p.week desc,c.name',(user['market_id'],))
        return self.all(sql+' order by p.week desc,m.name,c.name')

    @staticmethod
    def audit(db,user,action,identity):db.execute('insert into audit_logs values(?,?,?,?,?)',(str(uuid.uuid4()),user['id'],action,identity,now()))

    @staticmethod
    def rebuild_alerts(db):
        db.execute('delete from alerts')
        rows=[dict(row) for row in db.execute("select p.*,c.alert_pct from prices p join commodities c on c.id=p.commodity_id where p.status='published'")]
        lookup={(r['market_id'],r['commodity_id'],r['week']):r for r in rows}
        for row in rows:
            previous=(date.fromisoformat(row['week'])-timedelta(days=7)).isoformat()
            old=lookup.get((row['market_id'],row['commodity_id'],previous))
            if old:
                change=round((row['price_cents']-old['price_cents'])/old['price_cents']*100,2)
                if change>=row['alert_pct']:
                    db.execute('insert into alerts values(?,?,?,?,?,?,?)',(str(uuid.uuid4()),row['id'],row['market_id'],row['commodity_id'],row['week'],change,row['alert_pct']))

    def insert_prices(self,observations,user):
        if user['role'] not in ('monitor','market_admin'):raise PermissionError('Encoding access required.')
        result=[]
        try:
            with self.connect() as db:
                db.execute('BEGIN IMMEDIATE')
                for observation in observations:
                    if observation.owner_id!=user['id'] or (user['role']=='market_admin' and observation.market_id!=user['market_id']):raise PermissionError('Observation ownership mismatch.')
                    commodity=db.execute('select ceiling_cents from commodities where id=?',(observation.commodity_id,)).fetchone()
                    if not commodity or observation.price_cents>commodity['ceiling_cents']:raise ConflictError('The configured ceiling changed. Validate the import again.')
                    identity=str(uuid.uuid4())
                    db.execute('insert into prices values(?,?,?,?,?,?,?,?,?)',(identity,observation.market_id,observation.commodity_id,observation.week,observation.price_cents,commodity['ceiling_cents'],user['id'],'draft',now()))
                    self.audit(db,user,'price_draft_created',identity);result.append({'id':identity,**observation.__dict__,'status':'draft'})
        except sqlite3.IntegrityError as error:raise ConflictError('A market/commodity/week observation already exists. No rows were imported.') from error
        return result

    def editable(self,identity,user):
        row=self.one('select * from prices where id=?',(identity,))
        if not row:raise LookupError('Observation not found.')
        if user['role']=='consumer' or (user['role']=='market_admin' and user['market_id']!=row['market_id']):raise PermissionError('This record belongs to another market.')
        return row

    def edit(self,identity,data,user):
        observation=PriceObservation.validate(data,self,user)
        try:
            with self.connect() as db:
                db.execute('BEGIN IMMEDIATE')
                row=db.execute('select * from prices where id=?',(identity,)).fetchone()
                if not row:raise LookupError('Observation not found.')
                if user['role']=='market_admin' and row['market_id']!=user['market_id']:raise PermissionError('This record belongs to another market.')
                if row['status']!='draft':raise ConflictError('Retract a published record before editing it.')
                ceiling=db.execute('select ceiling_cents from commodities where id=?',(observation.commodity_id,)).fetchone()['ceiling_cents']
                if observation.price_cents>ceiling:raise ConflictError('The ceiling changed. Validate this observation again.')
                db.execute('update prices set market_id=?,commodity_id=?,week=?,price_cents=?,ceiling_cents=? where id=?',(observation.market_id,observation.commodity_id,observation.week,observation.price_cents,ceiling,identity))
                self.audit(db,user,'price_draft_edited',identity)
        except sqlite3.IntegrityError as error:raise ConflictError('This market/commodity/week combination already exists.') from error
        return self.one('select * from prices where id=?',(identity,))

    def publish(self,identity,user,retract=False):
        if user['role']!='monitor':raise PermissionError('Only LGU monitors may publish or retract observations.')
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('select * from prices where id=?',(identity,)).fetchone()
            if not row:raise LookupError('Observation not found.')
            status='draft' if retract else 'published'
            if row['status']==status:raise ConflictError('This observation is already '+status+'.')
            db.execute('update prices set status=? where id=?',(status,identity))
            self.rebuild_alerts(db);self.audit(db,user,'price_'+status,identity)
        return self.one('select * from prices where id=?',(identity,))

    def remove(self,identity,user):
        self.editable(identity,user)
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('select * from prices where id=?',(identity,)).fetchone()
            if not row:raise LookupError('Observation not found.')
            if user['role']=='market_admin' and row['market_id']!=user['market_id']:raise PermissionError('This record belongs to another market.')
            if row['status']!='draft':raise ConflictError('Published records must be retracted before deletion.')
            db.execute('delete from prices where id=?',(identity,));self.audit(db,user,'price_draft_deleted',identity)

    def alerts(self):return self.all('select a.*,m.name market_name,c.name commodity_name from alerts a join markets m on m.id=a.market_id join commodities c on c.id=a.commodity_id order by a.week desc,a.change_pct desc')

    def save_run(self,report):
        report['id']=str(uuid.uuid4())
        with self.connect() as db:db.execute('insert into pipeline_runs values(?,?,?,?,?)',(report['id'],report['owner_id'],report['started_at'],report['status'],json.dumps(report)))

    def run(self,identity,user):
        row=self.one('select payload from pipeline_runs where id=? and (?=1 or owner_id=?)',(identity,int(user['role']=='monitor'),user['id']))
        if not row:raise LookupError('Import run not found.')
        return json.loads(row['payload'])

    def runs(self,user):
        rows=self.all('select payload from pipeline_runs where (?=1 or owner_id=?) order by started_at desc limit 20',(int(user['role']=='monitor'),user['id']))
        return [json.loads(row['payload']) for row in rows]
