"""Opt-in PostgreSQL integration test in a temporary schema, never app records."""
import os
import uuid
import unittest
from pathlib import Path
from datetime import date,timedelta
from dotenv import load_dotenv
import psycopg
from psycopg import sql
from observatory.postgres import connection_options
from observatory.app import create_app
from observatory.seed import populate
from observatory.domain import week_start

@unittest.skipUnless(os.getenv('TEST_POSTGRES')=='1','Set TEST_POSTGRES=1 to test a temporary schema on the configured PostgreSQL project.')
class PostgreSQLTests(unittest.TestCase):
    def test_cloud_workflow_and_permissions(self):
        load_dotenv()
        schema='presyowatch_test_'+uuid.uuid4().hex
        app=None
        try:
            with psycopg.connect(**connection_options()) as connection:
                connection.execute(Path('supabase/schema.sql').read_text(encoding='utf-8').replace('presyowatch',schema),prepare=False)
            app=create_app({'TESTING':True,'SECRET_KEY':'integration-only','DATABASE_URL':os.environ['DATABASE_URL'],'PGSSLROOTCERT':os.environ['PGSSLROOTCERT'],'DATABASE_SCHEMA':schema})
            repo=app.extensions['repository'];populate(repo,per_role=2,market_count=2,commodity_count=3)
            client=app.test_client()
            def token():return client.get('/api/session').json['csrf']
            def login(role,number='01'):
                self.assertEqual(client.post('/login',data={'csrf':token(),'email':role+number+'@example.test','password':'StudyOnly!2026','action':'login'}).status_code,302)
            def send(path,data):return client.post(path,json=data,headers={'X-CSRF-Token':token()})
            week=(date.fromisoformat(week_start())-timedelta(weeks=6)).isoformat()
            row={'market_id':'market-01','commodity_id':'item-01','week':week,'price':'35.50','unit':'kg'}
            login('market_admin')
            self.assertEqual(send('/api/prices',{**row,'market_id':'market-02'}).status_code,403)
            self.assertEqual(send('/api/prices',{**row,'price':'9999'}).status_code,400)
            created=send('/api/prices',row);self.assertEqual(created.status_code,201);identity=created.json['id']
            self.assertEqual(send('/api/prices',row).status_code,409)
            self.assertEqual(send('/api/prices/'+identity+'/publish',{}).status_code,403)
            login('market_admin','02');self.assertEqual(client.get('/api/prices/'+identity).status_code,404)
            login('monitor')
            self.assertEqual(send('/api/prices/'+identity+'/publish',{}).status_code,200)
            public=app.test_client();self.assertTrue(any(r['id']==identity for r in public.get('/api/prices?week='+week).json['items']))
            self.assertEqual(client.delete('/api/prices/'+identity,headers={'X-CSRF-Token':token()}).status_code,409)
            import_week=(date.fromisoformat(week)-timedelta(weeks=1)).isoformat()
            report=send('/api/pipeline/import',{'rows':[{**row,'week':import_week},{**row,'week':import_week,'market_id':'market-02'}]})
            self.assertEqual(report.status_code,201);self.assertEqual(report.json['summary']['imported'],2)
            scoped=client.get('/api/prices?run='+report.json['id']+'&status=draft&q=rice').json
            self.assertEqual(scoped['total'],2);self.assertIn(import_week,scoped['weeks'])
            failed=send('/api/pipeline/import',{'rows':[{**row,'week':import_week,'commodity_id':'item-02'},{**row,'week':import_week}]})
            self.assertEqual(failed.status_code,400)
            self.assertEqual(repo.one('select count(*) n from prices where week=? and commodity_id=?',(import_week,'item-02'))['n'],0)
            for path in ['/','/workspace','/pipeline','/api/summary?week='+week,'/api/alerts','/export.csv','/api/health']:
                self.assertEqual(client.get(path).status_code,200,path)
            self.assertTrue(all(r['status']=='published' for r in public.get('/api/prices?limit=250').json['items']))
        finally:
            if app:app.extensions['repository'].close()
            # Only the fresh UUID schema created above is ever dropped.
            with psycopg.connect(**connection_options()) as connection:
                connection.execute(sql.SQL('drop schema if exists {} cascade').format(sql.Identifier(schema)))
