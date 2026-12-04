from datetime import datetime, date, time, timedelta
from zoneinfo import ZoneInfo

EVENTOS = ['entrada', 'inicio_intervalo', 'fim_intervalo', 'saida']

def planned_minutes(day, config, holiday=False):
    if day.weekday() not in config['dias'] or holiday:
        return 0
    start = datetime.combine(day, time.fromisoformat(config['entrada']))
    end = datetime.combine(day, time.fromisoformat(config['saida']))
    if end <= start: end += timedelta(days=1)
    return int((end-start).total_seconds()//60)-config['intervalo']

def calculate(events, planned):
    if len(events)!=4:
        return {'status':'incompleto','trabalhado':None,'saldo':None,'he':None,'previsto':planned}
    try:
        t=[datetime.fromisoformat(x) for x in events]
        if any(x.tzinfo is None for x in t) or not all(a<b for a,b in zip(t,t[1:])) or (t[-1]-t[0]).total_seconds()>86400: raise ValueError()
        worked=int(((t[1]-t[0])+(t[3]-t[2])).total_seconds()//60)
        return {'status':'valido','trabalhado':worked,'saldo':worked-planned,'he':max(0,worked-planned),'previsto':planned}
    except (ValueError, TypeError):
        return {'status':'invalido','trabalhado':None,'saldo':None,'he':None,'previsto':planned}

def money_cents(value):
    from decimal import Decimal, InvalidOperation
    try:
        n=Decimal(str(value))
        if not n.is_finite() or n<=0 or n>Decimal('999999999.99') or n!=n.quantize(Decimal('.01')): raise ValueError()
        return int(n*100)
    except (InvalidOperation,ValueError): raise ValueError('Valor positivo com até duas casas decimais.')
