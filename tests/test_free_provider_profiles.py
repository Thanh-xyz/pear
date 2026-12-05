"""Pinned provider routes, conservative reservations and zero-price enforcement."""
import json
from copy import copy
import pytest
import requests
import src.llm_client as clients
from src.run_limits import RunLimits
from scripts.run_models import generation_fingerprint


def budget(**kw):
    return RunLimits(**(dict(max_requests=2, max_seconds=30, max_output_tokens=100,
                            max_cost_usd=1) | kw))


def response(data, status=200):
    r = requests.Response(); r.status_code = status
    r.url = 'https://provider.example/v1'
    r._content = json.dumps(data).encode()
    return r


@pytest.fixture
def configured(monkeypatch):
    cfg = dict(model='openai/gpt-oss-20b', price_in=.17, price_out=.36,
               max_output_tokens=100, rpm=None, supports_temperature=False,
               api_key_env='GROQ_API_KEY')
    monkeypatch.setattr(clients, 'tier_cfg', lambda _: cfg)
    monkeypatch.setattr(clients, 'models_cfg', lambda: {'generation': {'max_retries': 0}})
    monkeypatch.setenv('GROQ_API_KEY', 'fake-groq-test-only')
    monkeypatch.setenv('OPENROUTER_API_KEY', 'fake-router-test-only')
    monkeypatch.setenv('OPENAI_COMPATIBLE_MODEL', 'unrelated-reference-model')
    monkeypatch.setenv('OPENAI_COMPATIBLE_BASE_URL', 'https://unrelated.example/v1')
    return cfg


def mock_transport(monkeypatch, model, *, metadata=None, get_status=200, served=None):
    calls = []
    def get(url, **kw):
        calls.append(('GET', url, kw))
        return response(metadata if metadata is not None else {'data': [
            dict(id=model, active=True, context_window=131072)]}, get_status)
    def post(url, **kw):
        calls.append(('POST', url, kw))
        return response(dict(model=served or model, status='completed', output_text='2',
                             usage=dict(input_tokens=10, output_tokens=20,
                                        output_tokens_details={'reasoning_tokens': 15})))
    monkeypatch.setattr(clients.requests, 'get', get)
    monkeypatch.setattr(clients.requests, 'post', post)
    return calls


def test_groq_uses_own_key_fixed_endpoint_actual_usage_and_conservative_bound(configured, monkeypatch):
    calls = mock_transport(monkeypatch, configured['model'])
    b = budget(); r = clients.GroqClient('flash').generate('probe', limits=b)
    assert not r.error and r.model == configured['model']
    assert (r.input_tokens, r.output_tokens, r.thinking_tokens) == (10, 5, 15)
    assert r.cost_usd == pytest.approx((10*.17+20*.36)/1e6)
    assert r.extra['billed_cost_usd'] is None
    assert r.extra['input_reservation_tokens'] == 131072
    assert b.snapshot()['cost_reserved_usd'] == pytest.approx((131072*.17+100*.36)/1e6)
    assert [c[0] for c in calls] == ['GET', 'POST']
    for _, url, opts in calls:
        assert url.startswith('https://api.groq.com/openai/v1/')
        assert opts['headers']['Authorization'] == 'Bearer fake-groq-test-only'
        assert opts['allow_redirects'] is False
    assert b.snapshot()['requests'] == 2


def test_groq_does_not_add_generation_rate_wait_for_metadata(configured, monkeypatch):
    calls = mock_transport(monkeypatch, configured['model']); c = clients.GroqClient('flash')
    waits = []
    c.limiter.wait = lambda **kw: waits.append(kw)
    assert not c.generate('probe', limits=budget()).error
    assert len(waits) == 1 and len(calls) == 2


@pytest.mark.parametrize('change', [dict(max_requests=1), dict(max_cost_usd=.001)])
def test_groq_bound_blocks_generation_if_request_or_usd_cap_insufficient(configured, monkeypatch, change):
    calls = mock_transport(monkeypatch, configured['model'])
    r = clients.GroqClient('flash').generate('probe', limits=budget(**change))
    assert r.error and r.extra['attempts'] == 0
    assert [c[0] for c in calls] == ['GET']


@pytest.mark.parametrize('meta,status', [({'data': []},200),
    ({'data':[{'id':'wrong','active':True,'context_window':131072}]},200),
    ({'data':[{'id':'openai/gpt-oss-20b','active':False,'context_window':131072}]},200),
    ({'data':[{'id':'openai/gpt-oss-20b','active':True,'context_window':True}]},200),
    ({},302), ({},401), ({},429)])
def test_groq_bad_metadata_never_reaches_generation(configured, monkeypatch, meta, status):
    calls = mock_transport(monkeypatch, configured['model'], metadata=meta, get_status=status)
    assert clients.GroqClient('flash').generate('probe', limits=budget()).error
    assert len(calls) == 1


def test_groq_model_substitution_rejected(configured, monkeypatch):
    mock_transport(monkeypatch, configured['model'], served='different-model')
    assert 'different model' in clients.GroqClient('flash').generate('x', limits=budget()).error


def test_groq_unknown_price_and_missing_key_do_not_reach_network(configured, monkeypatch):
    calls = mock_transport(monkeypatch, configured['model'])
    configured['price_in'] = None
    assert 'Unknown price' in clients.GroqClient('flash').generate('x', limits=budget()).error
    configured['price_in'] = .17; monkeypatch.delenv('GROQ_API_KEY')
    assert 'GROQ_API_KEY' in clients.GroqClient('flash').generate('x', limits=budget()).error
    assert not calls


def free_config(cfg):
    cfg.update(model='nvidia/nemotron-3-ultra-550b-a55b:free',price_in=0.,price_out=0.,
               api_key_env='OPENROUTER_API_KEY')
    return {'data':[dict(id=cfg['model'],context_length=1000000,
                         pricing=dict(prompt='0',completion='0'))]}


def test_free_route_rechecks_zero_price_and_sends_price_ceiling(configured, monkeypatch):
    meta = free_config(configured)
    calls = mock_transport(monkeypatch, configured['model'], metadata=meta)
    b = budget(max_cost_usd=0)
    r = clients.OpenRouterFreeClient('pro').generate('x', limits=b)
    assert not r.error and r.cost_usd == 0 and b.snapshot()['requests'] == 2
    assert calls[-1][1] == 'https://openrouter.ai/api/v1/responses'
    assert calls[-1][2]['json']['provider']['max_price'] == dict(prompt=0, completion=0, request=0)


@pytest.mark.parametrize('price', ['0.000001',None,'nan','-1'])
def test_free_price_drift_fails_closed(configured, monkeypatch, price):
    meta=free_config(configured); meta['data'][0]['pricing']['completion']=price
    calls=mock_transport(monkeypatch, configured['model'], metadata=meta)
    assert clients.OpenRouterFreeClient('pro').generate('x', limits=budget(max_cost_usd=0)).error
    assert len(calls)==1


def test_paid_slug_not_accepted_by_free_provider(configured, monkeypatch):
    calls=mock_transport(monkeypatch, configured['model'])
    configured.update(price_in=0.,price_out=0.)
    assert clients.OpenRouterFreeClient('pro').generate('x', limits=budget(max_cost_usd=0)).error
    assert not calls


def test_active_profile_and_opt_in_fallback_do_not_share_identity(monkeypatch):
    monkeypatch.delenv('NLP_MODELS_CONFIG',raising=False)
    a=clients.get_client('pro')
    assert a.provider=='groq' and a.model=='openai/gpt-oss-120b'
    monkeypatch.setenv('NLP_MODELS_CONFIG','configs/models.openrouter-free.yaml')
    b=clients.get_client('pro')
    assert b.provider=='openrouter_free' and b.model.endswith(':free')
    assert a is not b and generation_fingerprint(a,{})!=generation_fingerprint(b,{})



def test_reference_uses_explicit_provider_key_never_runtime_openai_key(monkeypatch):
    monkeypatch.delenv('NLP_MODELS_CONFIG',raising=False)
    monkeypatch.setenv('OPENAI_COMPATIBLE_API_KEY','fake-user-supplied-reference')
    monkeypatch.setenv('OPENAI_COMPATIBLE_BASE_URL','https://provider.example/v1')
    monkeypatch.setenv('OPENAI_API_KEY','fake-runtime-unrelated')
    monkeypatch.delenv('OPENAI_COMPATIBLE_HEADERS_JSON',raising=False)
    seen={}
    def post(url,**kw):
        seen.update(kw)
        return response(dict(model='gpt-6.1-sol',status='completed',output_text='2',
                             usage=dict(input_tokens=5,output_tokens=1)))
    monkeypatch.setattr(clients.requests,'post',post)
    r=clients.get_client('reference').generate('synthetic',max_retries=0)
    assert not r.error and r.cost_usd is None
    assert seen['headers']['Authorization']=='Bearer fake-user-supplied-reference'
