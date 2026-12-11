from datetime import datetime,timezone
from time import perf_counter
import argparse
import json
import os
from pathlib import Path
from .stages import Acquire,Validate,Clean,Process,Store,Serve


def run_pipeline(rows,repository,user):
    context={'repository':repository,'user':user,'rejected':[]}
    report={'owner_id':user['id'],'started_at':datetime.now(timezone.utc).isoformat(),'status':'done','stages':[],'rejected':context['rejected']}
    for stage in [Acquire(),Validate(),Clean(),Process(),Store(),Serve()]:
        started=perf_counter();entry={'name':stage.name,'status':'done','records_in':len(rows) if isinstance(rows,list) else 0,'records_out':0}
        try:rows=stage.execute(rows,context)
        except Exception as error:entry.update(status='failed',error=str(error));report['status']='failed'
        else:entry['records_out']=len(rows)
        finally:entry.update(milliseconds=round((perf_counter()-started)*1000,3),executions=stage.executions);report['stages'].append(entry)
        if report['status']=='failed':break
    report['summary']=context.get('summary',{})
    repository.save_run(report)
    return report


if __name__=='__main__':
    from dotenv import load_dotenv
    from observatory.repository import Repository
    load_dotenv();parser=argparse.ArgumentParser(description='Import price CSV into reviewed drafts.');parser.add_argument('csv',nargs='?',default='data/raw/prices.csv');arguments=parser.parse_args()
    if os.getenv('DATABASE_URL'):
        from observatory.postgres import PostgresRepository
        repository=PostgresRepository()
    else:repository=Repository(os.getenv('DATABASE_FILE','data/prices.sqlite'))
    user=repository.one("select id,name,email,role,market_id from users where role='monitor' order by email limit 1")
    result=run_pipeline(Path(arguments.csv).read_text(encoding='utf-8-sig'),repository,user);print(json.dumps(result,indent=2));raise SystemExit(0 if result['status']=='done' else 1)
