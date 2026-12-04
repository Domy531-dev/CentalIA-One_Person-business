from datetime import date
import pytest
from backend.services.jornada import planned_minutes, calculate, money_cents
C={'dias':[0,1,2,3,4],'entrada':'08:00','saida':'17:00','intervalo':60}

def test_planned():
    assert planned_minutes(date(2026,11,30),C)==480
    assert planned_minutes(date(2026,11,29),C)==0
    assert planned_minutes(date(2026,11,30),C,True)==0

def test_overnight():
    assert planned_minutes(date(2026,11,30),{**C,'entrada':'22:00','saida':'06:00'})==420
    events=['2026-11-30T22:00:00-03:00','2026-12-01T02:00:00-03:00','2026-12-01T03:00:00-03:00','2026-12-01T06:00:00-03:00']
    assert calculate(events,420)['saldo']==0

def test_overtime():
    events=['2026-11-30T08:00:00-03:00','2026-11-30T12:00:00-03:00','2026-11-30T13:00:00-03:00','2026-11-30T18:00:00-03:00']
    assert calculate(events,480)['he']==60
    assert calculate(events,600)['saldo']==-60
    assert calculate(events,600)['he']==0

def test_invalid():
    assert calculate([],480)['saldo'] is None
    assert calculate(['2026-11-30T08:00:00']*4,480)['status']=='invalido'

def test_money():
    assert money_cents('0.10')==10
    assert money_cents('10.99')==1099
    for invalid in ['NaN','-1','1.001','0']:
        with pytest.raises(ValueError): money_cents(invalid)
