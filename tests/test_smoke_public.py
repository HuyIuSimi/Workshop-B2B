"""Unit tests for the CI smoke test helpers (HTTP is stubbed; nothing leaves the machine)."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest
import requests

spec = importlib.util.spec_from_file_location('smoke_public', Path(__file__).resolve().parents[1] / 'scripts' / 'smoke_public.py')
smoke = importlib.util.module_from_spec(spec)
spec.loader.exec_module(smoke)


def reply(status, content_type='text/html'):
    return lambda url, timeout: SimpleNamespace(status_code=status, headers={'content-type': content_type})


def test_website_must_be_html_200():
    assert smoke.check_website('https://x', get=reply(200))
    with pytest.raises(AssertionError):
        smoke.check_website('https://x', get=reply(404))
    with pytest.raises(AssertionError):
        smoke.check_website('https://x', get=reply(200, 'application/json'))


def test_api_must_reject_anonymous_calls():
    seen = []

    def get(url, timeout):
        seen.append(url)
        return SimpleNamespace(status_code=401, headers={})

    assert smoke.check_api_requires_auth('https://api.example/', get=get)
    assert seen == ['https://api.example/me']
    with pytest.raises(AssertionError, match='expected 401'):
        smoke.check_api_requires_auth('https://api.example', get=reply(200))


def test_retries_then_succeeds_and_then_gives_up():
    calls = {'n': 0}

    def flaky():
        calls['n'] += 1
        if calls['n'] < 3:
            raise requests.ConnectionError('not yet')
        return 'ok'

    assert smoke.with_retries(flaky, attempts=5, delay=0, sleep=lambda _: None) == 'ok'
    with pytest.raises(AssertionError):
        smoke.with_retries(lambda: (_ for _ in ()).throw(AssertionError('bad')), attempts=2, delay=0, sleep=lambda _: None)
