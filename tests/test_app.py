import pytest
pytest.importorskip('flask')
pytest.importorskip('flask_sqlalchemy')
pytest.importorskip('flask_wtf')
pytest.importorskip('flask_login')
from backend.app import create_app

@pytest.fixture
def client():
    app=create_app({'TESTING':True,'SECRET_KEY':'test-key-only-'*4,'SQLALCHEMY_DATABASE_URI':'sqlite:///:memory:'})
    return app.test_client()

def test_owner_and_finance(client):
    assert client.get('/api/dashboard').status_code==401
    token=client.get('/api/session').json['csrf']; headers={'X-CSRFToken':token}
    assert client.post('/api/setup',json={'nome':'Teste','email':'teste@example.invalid','senha':'senha-de-teste-123'},headers=headers).status_code==200
    assert client.post('/api/finance',json={'tipo':'receita','status':'realizado','valor':'20.50','data':'2026-11-29','descricao':'teste'},headers=headers).status_code==200
    assert client.get('/api/dashboard?mes=2026-11').json['receitas']==2050
    assert client.get('/api/chart/finance?mes=2026-11').mimetype=='image/png'
    assert client.post('/api/finance',json={},headers={}).status_code==400
    assert client.post('/api/logout',json={},headers=headers).status_code==200
    assert client.get('/api/dashboard').status_code==401
