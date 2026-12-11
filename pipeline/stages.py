from abc import ABC, abstractmethod
from dataclasses import asdict
import csv
import io
from observatory.domain import PriceObservation, ValidationError, hierarchy_count


class Stage(ABC):
    def __init__(self,name):self._name=name;self.__runs=0
    @property
    def name(self):return self._name
    @property
    def executions(self):return self.__runs
    def execute(self,rows,context):self.__runs+=1;return self.run(rows,context)
    @abstractmethod
    def run(self,rows,context):raise NotImplementedError


class Acquire(Stage):
    def __init__(self):super().__init__('Acquire')
    def run(self,rows,context):
        if isinstance(rows,str):
            reader=csv.DictReader(io.StringIO(rows))
            if not reader.fieldnames or not {'market_id','commodity_id','week','price'}.issubset(reader.fieldnames):raise ValidationError('CSV must include market_id, commodity_id, week and price.')
            rows=list(reader)
        if not isinstance(rows,list) or not 1<=len(rows)<=500:raise ValidationError('Import 1–500 observations at a time.')
        return rows


class Validate(Stage):
    def __init__(self):super().__init__('Validate')
    def run(self,rows,context):
        output=[]
        for line,row in enumerate(rows,2):
            try:output.append(PriceObservation.validate(row,context['repository'],context['user']))
            except (ValidationError,PermissionError) as error:context['rejected'].append({'row':line,'reason':str(error)})
        if context['rejected']:raise ValidationError('Validation failed. No observations were imported.')
        return output


class Clean(Stage):
    def __init__(self):super().__init__('Clean / deduplicate')
    def run(self,rows,context):
        seen=set();output=[]
        for row in rows:
            key=(row.market_id,row.commodity_id,row.week)
            if key in seen:context['rejected'].append({'row':list(key),'reason':'Duplicate row within this upload; removed.'});continue
            seen.add(key);output.append(row)
        return output


class Process(Stage):
    def __init__(self):super().__init__('Process / compare')
    def run(self,rows,context):
        from datetime import date,timedelta
        comparisons=[];hierarchy={}
        for row in rows:
            old=context['repository'].one("select price_cents from prices where market_id=? and commodity_id=? and week=? and status='published'",(row.market_id,row.commodity_id,(date.fromisoformat(row.week)-timedelta(days=7)).isoformat()))
            comparisons.append({'market_id':row.market_id,'commodity_id':row.commodity_id,'change_pct':round((row.price_cents-old['price_cents'])/old['price_cents']*100,2) if old else None})
            hierarchy.setdefault(row.market_id,{}).setdefault(row.commodity_id,[]).append(row.week)
        context['comparisons']=comparisons;context['hierarchy_total']=hierarchy_count(hierarchy)
        return rows


class Store(Stage):
    def __init__(self):super().__init__('Store drafts')
    def run(self,rows,context):return context['repository'].insert_prices(rows,context['user'])


class Serve(Stage):
    def __init__(self):super().__init__('Serve / visualize')
    def run(self,rows,context):
        context['summary']={'imported':len(rows),'imported_ids':[row['id'] for row in rows],'status':'draft','hierarchy_total':context.get('hierarchy_total',0),'comparisons':context.get('comparisons',[]),'note':'LGU monitor review is required before public publication.'}
        return rows
