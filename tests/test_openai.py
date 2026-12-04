import sys
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from backend.services.integracoes import generate, check_clock


def test_only_openai(monkeypatch):
    monkeypatch.setenv('OPENAI_API_KEY', 'test-key')
    monkeypatch.setenv('OPENAI_MODEL', 'test-model')
    client = Mock()
    client.responses.create.return_value = SimpleNamespace(output_text='Rascunho')
    factory = Mock(return_value=client)
    monkeypatch.setitem(sys.modules, 'openai', SimpleNamespace(OpenAI=factory))
    assert generate('vendas', 'Plano comercial') == 'Rascunho'
    factory.assert_called_once_with(api_key='test-key', timeout=30, max_retries=0)
    args = client.responses.create.call_args.kwargs
    assert args['model'] == 'test-model' and args['input'] == 'Plano comercial'
    assert args['store'] is False


def test_no_key(monkeypatch):
    monkeypatch.delenv('OPENAI_API_KEY', raising=False)
    with pytest.raises(ValueError, match='OPENAI_API_KEY'):
        generate('marketing', 'Plano')


def test_local_clock():
    result = check_clock('America/Maceio')
    assert result['servidor'].endswith('-03:00')
    assert result['fonte'] == 'Relógio local do servidor'
