-- Backend-only PresyoWatch schema. Apply to its dedicated project.
create schema if not exists presyowatch;
set local search_path=presyowatch;

            
            create table if not exists markets(id text primary key,name text not null unique,area text not null);
            create table if not exists commodities(id text primary key,name text not null unique,unit text not null,category text not null,ceiling_cents integer not null check(ceiling_cents>0),alert_pct double precision not null check(alert_pct between 1 and 100));
            create table if not exists users(id text primary key,name text not null,email text not null unique,password_hash text not null,role text not null check(role in ('monitor','market_admin','consumer')),market_id text references markets(id));
            create table if not exists prices(id text primary key,market_id text not null references markets(id),commodity_id text not null references commodities(id),week text not null,price_cents integer not null check(price_cents>0),ceiling_cents integer not null check(ceiling_cents>0),owner_id text not null references users(id),status text not null check(status in ('draft','published')),created_at text not null,unique(market_id,commodity_id,week));
            create table if not exists alerts(id text primary key,price_id text not null unique references prices(id) on delete cascade,market_id text not null references markets(id),commodity_id text not null references commodities(id),week text not null,change_pct double precision not null,threshold double precision not null);
            create table if not exists audit_logs(id text primary key,actor_id text not null references users(id),action text not null,resource_id text,at text not null);
            create table if not exists pipeline_runs(id text primary key,owner_id text not null references users(id),started_at text not null,status text not null,payload text not null);
            create index if not exists price_week on prices(week,status);
            create index if not exists price_owner on prices(owner_id);
            
revoke all on schema presyowatch from public,anon,authenticated;
