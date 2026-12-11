from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import threading,time
import requests
from .domain import ValidationError

_cache={};_lock=threading.Lock()


def exchange_rate(currency='USD'):
    if currency not in ('USD','EUR','JPY','SGD'):raise ValidationError('Choose USD, EUR, JPY or SGD.')
    with _lock:
        if currency in _cache and time.monotonic()-_cache[currency][0]<3600:return dict(_cache[currency][1])
        try:
            response=requests.get(f'https://api.frankfurter.dev/v2/rate/PHP/{currency}',timeout=6);response.raise_for_status();payload=response.json()
            rate=Decimal(str(payload['rate']))
            if not rate.is_finite() or rate<=0 or payload.get('base','PHP')!='PHP' or payload.get('quote',currency)!=currency:raise ValueError('Invalid rate')
            result={'currency':currency,'rate':str(rate),'date':payload['date'],'source':'Frankfurter reference rates','note':'Indicative conversion only. Encoded prices and configured ceilings stay in PHP.'}
        except (requests.RequestException,ValueError,KeyError,TypeError,InvalidOperation) as error:raise ValidationError('Reference rates are unavailable. PHP prices remain available and unchanged.') from error
        _cache[currency]=(time.monotonic(),result);return dict(result)
