import unittest
import tempfile
import shutil
import io
import csv
from pathlib import Path
from datetime import date,timedelta
from unittest.mock import patch,Mock
import requests
from observatory.app import create_app
from observatory.repository import Repository,ConflictError
from observatory.seed import populate,stable
from observatory.domain import money_cents,week_start,local_today,PriceObservation,CeilingExceeded,ValidationError,summarize,trend,hierarchy_count,average_php,text
from observatory import exchange
from pipeline.run import run_pipeline
from pipeline.stages import Acquire,Validate,Clean,Process,Store,Serve


class DomainTests(unittest.TestCase):
    def test_money_positive_negative_and_precision_boundaries(self):
        self.assertEqual(money_cents('0.01'),1);self.assertEqual(money_cents('100000'),10000000)
        for value in ('0','-1','NaN','Infinity','1.001',True,None,'100000.01'):
            with self.subTest(value=value),self.assertRaises(ValidationError):money_cents(value)
        self.assertEqual(average_php([100,101]),1.01)

    def test_week_and_text_boundaries(self):
        monday=week_start();self.assertEqual(week_start(monday),monday)
        for value in ('not-a-date',(date.fromisoformat(monday)+timedelta(days=1)).isoformat(),(date.fromisoformat(monday)+timedelta(weeks=2)).isoformat()):
            with self.subTest(value=value),self.assertRaises(ValidationError):week_start(value)
        self.assertEqual(text(' a ','Name',1),'a')
        with self.assertRaises(ValidationError):text('aa','Name',1)
        with self.assertRaises(ValidationError):text(None,'Name')

    def test_summary_uses_published_prices_and_only_matched_markets_for_change(self):
        current=week_start();previous=(date.fromisoformat(current)-timedelta(days=7)).isoformat()
        def row(m,w,p,status='published'):return {'market_id':m,'commodity_id':'rice','week':w,'price_cents':p,'status':status,'commodity_name':'Rice','unit':'kg'}
        records=[row('A',previous,1000),row('A',current,1100),row('B',current,5000),row('C',current,1,'draft')]
        result=summarize(records,current)[0]
        self.assertEqual(result['average'],30.5);self.assertEqual(result['minimum'],11);self.assertEqual(result['maximum'],50)
        self.assertEqual(result['change_pct'],10);self.assertEqual(result['matched_markets'],1)
        self.assertEqual(summarize([],current),[]);self.assertEqual(trend(records,'rice')[-1]['average'],30.5)

    def test_recursion_base_case_nested_case_and_error(self):
        self.assertEqual(hierarchy_count({}),0);self.assertEqual(hierarchy_count({'a':{'rice':[1,2]},'b':{'eggs':[3]}}),3)
        with self.assertRaises(ValidationError):hierarchy_count(1)


class AppTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture=tempfile.TemporaryDirectory();cls.base=Path(cls.fixture.name)/'base.sqlite';repo=Repository(cls.base,seed=False);populate(repo,per_role=2,market_count=2,commodity_count=3)
    @classmethod
    def tearDownClass(cls):cls.fixture.cleanup()
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);file=Path(self.temp.name)/'prices.sqlite';shutil.copyfile(self.base,file)
        self.app=create_app({'TESTING':True,'SECRET_KEY':'test-only','DATABASE_FILE':str(file),'SEED':False});self.repo=self.app.extensions['repository'];self.client=self.app.test_client();self.user=self.repo.user(stable('monitor01@example.test'));self.login('monitor')
    def token(self):return self.client.get('/api/session').json['csrf']
    def test_live_versions_follow_permissions_and_publication(self):
        public=self.app.test_client()
        def version(client,query=''):
            response=client.get('/api/live-version'+query)
            self.assertEqual(response.status_code,200)
            self.assertEqual(set(response.json),{'version','user_id'})
            return response.json['version']
        initial_public=version(public)
        initial_monitor=version(self.client)
        row=self.send('POST','/api/prices',self.observation()).json
        self.assertNotEqual(initial_monitor,version(self.client))
        self.assertEqual(initial_public,version(public))
        self.assertEqual(initial_public,version(self.client,'?scope=public'))
        self.login('market_admin','02')
        other_market=version(self.client)
        self.login('monitor')
        self.assertEqual(self.send('PUT','/api/prices/'+row['id'],self.observation(price='36.00')).status_code,200)
        self.login('market_admin','02')
        self.assertEqual(other_market,version(self.client))
        self.login('monitor')
        self.assertEqual(self.send('POST','/api/prices/'+row['id']+'/publish',{}).status_code,200)
        published=version(public)
        self.assertNotEqual(initial_public,published)
        self.send('POST','/api/prices/'+row['id']+'/retract',{})
        self.assertNotEqual(published,version(public))
    def login(self,role,number='01'):
        response=self.client.post('/login',data={'csrf':self.token(),'email':role+number+'@example.test','password':'StudyOnly!2026','action':'login'});self.assertEqual(response.status_code,302)
    def send(self,method,path,data=None):return self.client.open(path,method=method,json=data,headers={'X-CSRF-Token':self.token()})
    def observation(self,**changes):
        return {'market_id':'market-01','commodity_id':'item-01','week':(date.fromisoformat(week_start())-timedelta(weeks=6)).isoformat(),'price':'35.50','unit':'kg',**changes}
    def test_pages_and_public_stats_work(self):
        for url in ('/','/workspace','/pipeline','/api/catalog','/api/summary','/api/trends/item-01','/api/alerts'):
            with self.subTest(url=url):self.assertEqual(self.client.get(url).status_code,200)
        rows=self.app.test_client().get('/api/prices').json['items'];self.assertTrue(all(r['status']=='published' for r in rows))
    def test_registration_does_not_grant_staff_and_password_is_hashed(self):
        response=self.client.post('/login',data={'csrf':self.token(),'action':'register','email':'new@example.test','password':'StudyOnly!2026','name':'New Consumer','role':'monitor'})
        self.assertEqual(response.status_code,302);user=self.client.get('/api/session').json['user'];self.assertEqual(user['role'],'consumer');self.assertNotIn('password_hash',user)
        stored=self.repo.one('select password_hash from users where id=?',(user['id'],))['password_hash'];self.assertNotIn('StudyOnly!2026',stored)
        self.assertEqual(self.client.get('/workspace').status_code,403);self.assertEqual(self.send('POST','/api/prices',self.observation()).status_code,403)
    def test_search_and_saved_week_choices_respect_market_permissions(self):
        one=self.send('POST','/api/prices',self.observation()).json
        other=self.send('POST','/api/prices',self.observation(market_id='market-02')).json
        found=self.client.get('/api/prices',query_string={'q':'RICE','commodity_id':'item-01','week':one['week'],'status':'draft','limit':250}).json
        self.assertEqual({row['id'] for row in found['items']},{one['id'],other['id']})
        self.assertIn(one['week'],found['weeks'])
        self.login('market_admin')
        scoped=self.client.get('/api/prices',query_string={'q':'rice','week':one['week']}).json
        self.assertEqual([row['id'] for row in scoped['items']],[one['id']])
        self.assertEqual(set(scoped['weeks']),{row['week'] for row in self.repo.prices(self.client.get('/api/session').json['user'])})
        self.assertEqual(self.client.get('/api/prices?q='+'x'*101).status_code,400)
    def test_import_shortcut_selects_exact_batch_and_hides_other_owners_runs(self):
        report=run_pipeline([self.observation(),self.observation(market_id='market-02')],self.repo,self.user)
        unrelated=self.send('POST','/api/prices',self.observation(commodity_id='item-02')).json
        found=self.client.get('/api/prices',query_string={'run':report['id'],'status':'draft'}).json
        self.assertEqual({row['id'] for row in found['items']},set(report['summary']['imported_ids']))
        self.assertNotIn(unrelated['id'],[row['id'] for row in found['items']])
        self.login('market_admin','02')
        self.assertEqual(self.client.get('/api/prices?run='+report['id']).status_code,404)
    def test_csrf_and_unauthenticated_writes_fail(self):
        self.assertEqual(self.client.post('/api/prices',json=self.observation()).status_code,400)
        stranger=self.app.test_client();token=stranger.get('/api/session').json['csrf'];self.assertEqual(stranger.post('/api/prices',json=self.observation(),headers={'X-CSRF-Token':token}).status_code,401)
    def test_validation_checks_ceiling_units_market_and_owner(self):
        for change in ({'price':'1000'},{'price':'0'},{'unit':'liter'},{'market_id':'missing'},{'commodity_id':'missing'}):
            with self.subTest(change=change):self.assertEqual(self.send('POST','/api/prices',self.observation(**change)).status_code,400)
        with self.assertRaises(CeilingExceeded):PriceObservation.validate(self.observation(price='1000'),self.repo,self.user)
        self.assertEqual(PriceObservation.validate(self.observation(price='65'),self.repo,self.user).price_cents,6500)
    def test_draft_crud_and_atomic_unique_key(self):
        result=self.send('POST','/api/prices',self.observation());self.assertEqual(result.status_code,201);identity=result.json['id']
        self.assertEqual(self.send('POST','/api/prices',self.observation()).status_code,409)
        self.assertEqual(self.send('PUT','/api/prices/'+identity,self.observation(price='36')).status_code,200)
        self.assertEqual(self.send('DELETE','/api/prices/'+identity).status_code,204);self.assertEqual(self.client.get('/api/prices/'+identity).status_code,404)
    def test_market_admin_scope_and_monitor_only_publication(self):
        self.login('market_admin')
        self.assertEqual(self.send('POST','/api/prices',self.observation(market_id='market-02')).status_code,403)
        identity=self.send('POST','/api/prices',self.observation()).json['id']
        self.assertEqual(self.send('POST','/api/prices/'+identity+'/publish',{}).status_code,403)
        self.login('market_admin','02');self.assertEqual(self.client.get('/api/prices/'+identity).status_code,404);self.assertEqual(self.send('PUT','/api/prices/'+identity,self.observation(market_id='market-02')).status_code,403)
        self.login('monitor');self.assertEqual(self.send('POST','/api/prices/'+identity+'/publish',{}).status_code,200)
    def test_published_records_require_retraction_before_edit_or_delete(self):
        identity=self.send('POST','/api/prices',self.observation()).json['id'];self.send('POST','/api/prices/'+identity+'/publish',{})
        self.assertEqual(self.send('PUT','/api/prices/'+identity,self.observation()).status_code,409)
        self.assertEqual(self.send('DELETE','/api/prices/'+identity).status_code,409)
        self.assertEqual(self.send('POST','/api/prices/'+identity+'/retract',{}).status_code,200)
        self.assertEqual(self.send('PUT','/api/prices/'+identity,self.observation(price='34')).status_code,200)
    def test_alerts_recompute_when_publications_are_added_or_retracted(self):
        old=self.observation();new={**old,'week':(date.fromisoformat(old['week'])+timedelta(weeks=1)).isoformat(),'price':'42.60'}
        ids=[self.send('POST','/api/prices',data).json['id'] for data in (old,new)]
        for identity in ids:self.send('POST','/api/prices/'+identity+'/publish',{})
        alert=next(a for a in self.repo.alerts() if a['price_id']==ids[1]);self.assertEqual(alert['change_pct'],20)
        self.send('POST','/api/prices/'+ids[0]+'/retract',{});self.assertFalse(any(a['price_id']==ids[1] for a in self.repo.alerts()))
    def test_ceiling_edit_changes_future_validation_not_historical_snapshot(self):
        row=self.send('POST','/api/prices',self.observation()).json
        self.assertEqual(self.send('PUT','/api/commodities/item-01',{'ceiling':'30','alert_pct':15}).status_code,200)
        self.assertEqual(self.repo.one('select ceiling_cents from prices where id=?',(row['id'],))['ceiling_cents'],6500)
        self.assertEqual(self.send('POST','/api/prices',self.observation(week=(date.fromisoformat(week_start())-timedelta(weeks=7)).isoformat())).status_code,400)
    def test_pipeline_logs_six_stages_removes_duplicates_and_stores_drafts(self):
        report=run_pipeline([self.observation(),self.observation()],self.repo,self.user);self.assertEqual(report['status'],'done');self.assertEqual(len(report['stages']),6);self.assertEqual(report['summary']['imported'],1);self.assertEqual(report['summary']['hierarchy_total'],1);self.assertEqual(len(report['rejected']),1)
        self.assertTrue(all(s['milliseconds']>=0 and s['executions']==1 for s in report['stages']))
        self.assertEqual(self.client.get('/api/pipeline/runs').json[0]['status'],'done')
    def test_pipeline_rejects_bad_rows_without_partial_writes(self):
        before=self.repo.one('select count(*) n from prices')['n'];report=run_pipeline([self.observation(),self.observation(price='9999')],self.repo,self.user)
        self.assertEqual(report['status'],'failed');self.assertEqual(self.repo.one('select count(*) n from prices')['n'],before);self.assertTrue(report['rejected'])
    def test_pipeline_store_rolls_back_when_a_late_row_conflicts(self):
        before=self.repo.one('select count(*) n from prices')['n'];existing=self.observation(week=week_start());report=run_pipeline([self.observation(),existing],self.repo,self.user)
        self.assertEqual(report['status'],'failed');self.assertEqual(self.repo.one('select count(*) n from prices')['n'],before)
    def test_each_pipeline_stage_handles_normal_invalid_and_empty_cases(self):
        context={'repository':self.repo,'user':self.user,'rejected':[]}
        self.assertEqual(len(Acquire().execute([self.observation()],context)),1)
        for bad in ([],None,[{}]*501,'bad,headers\n1,2'):
            with self.assertRaises(ValidationError):Acquire().execute(bad,context)
        observation=Validate().execute([self.observation()],context)[0]
        with self.assertRaises(ValidationError):Validate().execute([{}],{**context,'rejected':[]})
        self.assertEqual(Validate().execute([],context),[]);self.assertEqual(Clean().execute([],context),[])
        self.assertEqual(len(Clean().execute([observation,observation],context)),1)
        with self.assertRaises(AttributeError):Clean().execute([None],context)
        self.assertEqual(Process().execute([],context),[]);self.assertEqual(len(Process().execute([observation],context)),1)
        with self.assertRaises(AttributeError):Process().execute([None],context)
        self.assertEqual(Store().execute([],context),[])
        with self.assertRaises(AttributeError):Store().execute([None],context)
        stored=Store().execute([observation],context);self.assertEqual(len(stored),1)
        self.assertEqual(len(Serve().execute(stored,context)),1);self.assertEqual(Serve().execute([],context),[])
        with self.assertRaises(TypeError):Serve().execute(None,context)
    def test_csv_import_parses_and_saves_real_rows(self):
        row=self.observation();stream=io.StringIO();writer=csv.DictWriter(stream,fieldnames=list(row));writer.writeheader();writer.writerow(row)
        result=self.send('POST','/api/pipeline/import',{'rows':stream.getvalue()});self.assertEqual(result.status_code,201)
        self.assertEqual(result.json['summary']['status'],'draft')
    def test_pagination_and_csv_scope(self):
        result=self.client.get('/api/prices?limit=2').json;self.assertEqual(len(result['items']),2);self.assertGreater(result['total'],2)
        self.assertEqual(self.client.get('/api/prices?limit=0').status_code,400)
        self.login('consumer');self.assertNotIn(',draft',self.client.get('/export.csv').get_data(as_text=True))
    def test_exchange_success_cache_and_failure_are_mocked(self):
        exchange._cache.clear();response=Mock();response.json.return_value={'date':'2026-12-04','rate':0.017,'base':'PHP','quote':'USD'}
        with patch('observatory.exchange.requests.get',return_value=response) as mocked:
            self.assertEqual(self.client.get('/api/exchange?currency=USD').status_code,200);self.client.get('/api/exchange?currency=USD');mocked.assert_called_once()
        exchange._cache.clear()
        with patch('observatory.exchange.requests.get',side_effect=requests.Timeout()):self.assertEqual(self.client.get('/api/exchange').status_code,400)
        self.assertEqual(self.client.get('/api/exchange?currency=BAD').status_code,400)
    def test_seed_is_repeatable_and_accounts_are_authenticatable(self):
        before=self.repo.one('select count(*) n from prices')['n'];counts=populate(self.repo,per_role=2,market_count=2,commodity_count=3)
        self.assertEqual(counts['prices'],before);self.assertEqual(counts['users'],6)
        self.assertIsNotNone(self.repo.login('monitor01@example.test','StudyOnly!2026'));self.assertIsNone(self.repo.login('monitor01@example.test','wrong'))


if __name__=='__main__':unittest.main()
