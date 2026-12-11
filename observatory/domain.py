from dataclasses import dataclass
from datetime import date, timedelta, datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import statistics


class ValidationError(ValueError):
    pass


class CeilingExceeded(ValidationError):
    pass


def local_today():return datetime.now(timezone(timedelta(hours=8))).date()


def average_php(prices):return float((Decimal(sum(prices))/len(prices)/100).quantize(Decimal('.01'),rounding=ROUND_HALF_UP))


def text(value, label, maximum=100):
    if not isinstance(value,str) or not value.strip() or len(value.strip())>maximum:
        raise ValidationError(f'{label} is required (maximum {maximum} characters).')
    return value.strip()


def money_cents(value):
    if isinstance(value,bool) or not isinstance(value,(str,int,float,Decimal)):
        raise ValidationError('Price must be a number.')
    try:
        price=Decimal(str(value))
    except InvalidOperation as error:
        raise ValidationError('Use a valid price.') from error
    if not price.is_finite() or price<=0 or price>100000 or price!=price.quantize(Decimal('.01')):
        raise ValidationError('Price must be positive, at most ₱100,000 and have no more than two decimal places.')
    return int(price*100)


def week_start(value=None):
    try:
        parsed=date.fromisoformat(value) if value else local_today()
    except (TypeError,ValueError) as error:
        raise ValidationError('Use a valid week-start date.') from error
    monday=parsed-timedelta(days=parsed.weekday())
    if value and parsed!=monday:
        raise ValidationError('Choose the Monday at the start of the observation week.')
    if monday>local_today():
        raise ValidationError('Future price observations are not allowed.')
    return monday.isoformat()


@dataclass
class PriceObservation:
    market_id: str
    commodity_id: str
    week: str
    price_cents: int
    owner_id: str
    ceiling_cents: int

    @classmethod
    def validate(cls, data, repository, user):
        if not isinstance(data,dict):
            raise ValidationError('Each observation must be an object.')
        if user['role'] not in ('monitor','market_admin'):
            raise PermissionError('Only monitors and assigned market administrators may encode prices.')
        market_id=text(data.get('market_id'),'Market',50)
        commodity_id=text(data.get('commodity_id'),'Commodity',50)
        market=repository.one('select * from markets where id=?',(market_id,))
        commodity=repository.one('select * from commodities where id=?',(commodity_id,))
        if not market or not commodity:
            raise ValidationError('Choose an existing market and commodity.')
        if user['role']=='market_admin' and user['market_id']!=market_id:
            raise PermissionError('You may encode only your assigned market.')
        price=money_cents(data.get('price'))
        if data.get('unit',commodity['unit'])!=commodity['unit']:
            raise ValidationError('The unit must match the commodity catalog.')
        if price>commodity['ceiling_cents']:
            raise CeilingExceeded(f"Price exceeds the configured study ceiling of ₱{commodity['ceiling_cents']/100:,.2f}/{commodity['unit']}. No record was saved.")
        return cls(market_id,commodity_id,week_start(data.get('week')),price,user['id'],commodity['ceiling_cents'])


def summarize(records, selected_week):
    """Compare week changes only for markets observed in BOTH adjacent weeks."""
    week_start(selected_week)
    previous=(date.fromisoformat(selected_week)-timedelta(days=7)).isoformat()
    output=[]
    for commodity_id in sorted({r['commodity_id'] for r in records}):
        current={r['market_id']:r for r in records if r['commodity_id']==commodity_id and r['week']==selected_week and r['status']=='published'}
        older={r['market_id']:r for r in records if r['commodity_id']==commodity_id and r['week']==previous and r['status']=='published'}
        if not current:continue
        sample=list(current.values());prices=[r['price_cents'] for r in sample]
        common=current.keys()&older.keys()
        old=statistics.mean(older[m]['price_cents'] for m in common) if common else None
        new=statistics.mean(current[m]['price_cents'] for m in common) if common else None
        change=round((new-old)/old*100,2) if old else None
        output.append({'commodity_id':commodity_id,'name':sample[0]['commodity_name'],'unit':sample[0]['unit'],'average':average_php(prices),'minimum':min(prices)/100,'maximum':max(prices)/100,'markets':len(sample),'change_pct':change,'matched_markets':len(common)})
    return output


def trend(records,commodity_id):
    groups={}
    for row in records:
        if row['commodity_id']==commodity_id and row['status']=='published':
            groups.setdefault(row['week'],[]).append(row['price_cents'])
    return [{'week':week,'average':average_php(prices),'count':len(prices)} for week,prices in sorted(groups.items())]


def hierarchy_count(tree):
    """Recursive total for market → commodity → imported observations in pipeline reports."""
    if isinstance(tree,dict):return sum(hierarchy_count(value) for value in tree.values())
    if isinstance(tree,list):return len(tree)
    raise ValidationError('Hierarchy leaves must be lists of observations.')
