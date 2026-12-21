from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from backend import create_app
from backend.utils import auth


@pytest.fixture
def app():
    return create_app()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def fake_supabase(monkeypatch):
    sb = MagicMock()
    monkeypatch.setattr(auth, 'get_supabase', lambda: sb)
    return sb


def _protected_rules(app):
    for rule in app.url_map.iter_rules():
        if rule.endpoint in auth.PUBLIC_ENDPOINTS or rule.endpoint == 'static':
            continue
        for method in sorted(rule.methods - {'HEAD', 'OPTIONS'}):
            yield rule.rule, method


def test_every_route_except_health_requires_a_token(app, client, fake_supabase):
    rules = list(_protected_rules(app))
    assert rules, 'expected some protected routes'
    for path, method in rules:
        res = client.open(path, method=method)
        assert res.status_code == 401, f'{method} {path} is reachable without a token'
    fake_supabase.auth.get_user.assert_not_called()


def test_health_is_public(client):
    res = client.get('/health')
    assert res.status_code == 200


def test_cors_preflight_is_not_blocked(client):
    res = client.open('/filings/start', method='OPTIONS', headers={
        'Origin': 'http://example.com',
        'Access-Control-Request-Method': 'POST',
        'Access-Control-Request-Headers': 'Authorization',
    })
    assert res.status_code == 200
    assert 'Access-Control-Allow-Origin' in res.headers


def test_invalid_token_is_rejected(client, fake_supabase):
    fake_supabase.auth.get_user.side_effect = Exception('bad jwt')
    res = client.post('/filings/stop', headers={'Authorization': 'Bearer nope'})
    assert res.status_code == 401
    assert res.get_json() == {'error': 'invalid token'}


def test_token_with_no_user_is_rejected(client, fake_supabase):
    fake_supabase.auth.get_user.return_value = SimpleNamespace(user=None)
    res = client.get('/controls/cluster-cap', headers={'Authorization': 'Bearer x'})
    assert res.status_code == 401


def test_valid_token_reaches_the_route(client, fake_supabase, monkeypatch):
    from backend import scraper_loop
    monkeypatch.setattr(scraper_loop, 'get_status', lambda: {'active': False})
    fake_supabase.auth.get_user.return_value = SimpleNamespace(user=SimpleNamespace(id='u1'))

    res = client.get('/filings/status', headers={'Authorization': 'Bearer good'})

    assert res.status_code == 200
    assert res.get_json() == {'active': False}
    fake_supabase.auth.get_user.assert_called_once_with('good')


INTERNAL_TOKEN = 'a' * 64


def test_internal_token_reaches_the_route(client, fake_supabase, monkeypatch):
    from backend import scraper_loop
    monkeypatch.setattr(scraper_loop, 'get_status', lambda: {'is_active': True})
    monkeypatch.setenv('INTERNAL_API_TOKEN', INTERNAL_TOKEN)

    res = client.get('/filings/status', headers={'Authorization': f'Bearer {INTERNAL_TOKEN}'})

    assert res.status_code == 200
    fake_supabase.auth.get_user.assert_not_called()


def test_wrong_internal_token_falls_through_to_supabase(client, fake_supabase, monkeypatch):
    monkeypatch.setenv('INTERNAL_API_TOKEN', INTERNAL_TOKEN)
    fake_supabase.auth.get_user.side_effect = Exception('bad jwt')

    res = client.get('/filings/status', headers={'Authorization': 'Bearer ' + 'b' * 64})

    assert res.status_code == 401


@pytest.mark.parametrize('configured', ['', 'short-token'])
def test_unset_or_short_internal_token_is_never_accepted(client, fake_supabase, monkeypatch, configured):
    monkeypatch.setenv('INTERNAL_API_TOKEN', configured)
    fake_supabase.auth.get_user.side_effect = Exception('bad jwt')

    res = client.get('/filings/status', headers={'Authorization': f'Bearer {configured}'})

    assert res.status_code == 401
