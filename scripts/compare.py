"""Reproduce the baseline defect and final published-week contract."""
import importlib.util
import json
import sys
from datetime import datetime,timezone
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from observatory.domain import summarize
spec=importlib.util.spec_from_file_location('baseline',root/'ai-slop/summary.py')
baseline=importlib.util.module_from_spec(spec);spec.loader.exec_module(baseline)
rows=[dict(commodity_id='rice',commodity_name='Rice',unit='kg',market_id='a',week='2026-11-30',price_cents=4000,status='published'),dict(commodity_id='rice',commodity_name='Rice',unit='kg',market_id='b',week='2026-11-30',price_cents=6000,status='published'),dict(commodity_id='rice',commodity_name='Rice',unit='kg',market_id='c',week='2026-11-30',price_cents=9000,status='draft'),dict(commodity_id='rice',commodity_name='Rice',unit='kg',market_id='a',week='2026-11-23',price_cents=3000,status='published')]
expected=50.0
old=baseline.average(rows);new=summarize(rows,'2026-11-30')[0]['average']
assert old!=expected and new==expected
result={'created_at':datetime.now(timezone.utc).isoformat(),'disclosure':'Baseline created during implementation; not historical evidence.','contract':'Average only published observations in selected commodity/week.','baseline':{'expected':expected,'actual':old,'passed':old==expected},'engineered':{'expected':expected,'actual':new,'passed':new==expected}}
(root/'docs/evidence/comparison.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result,indent=2))
