"""Unauthenticated post-deploy smoke test used by CI (no passwords or tokens needed).

Checks the recorded deployment (.local/deployment.json, written by deploy.py):
  * the Amplify website answers HTTP 200 with HTML,
  * the Cognito-protected API refuses an anonymous call with HTTP 401.
The full authenticated test with company-B isolation is scripts/smoke.mjs (interactive passwords).
"""
import json
from pathlib import Path
import sys
import time

import requests

ROOT = Path(__file__).resolve().parents[1]


def check_website(url, get=requests.get):
    response = get(url, timeout=20)
    if response.status_code != 200 or 'html' not in response.headers.get('content-type', '').lower():
        raise AssertionError(f'website {url}: HTTP {response.status_code}, expected 200 HTML')
    return 'website returns 200 HTML'


def check_api_requires_auth(api_url, get=requests.get):
    response = get(api_url.rstrip('/') + '/me', timeout=20)
    if response.status_code != 401:
        raise AssertionError(f'API anonymous /me: HTTP {response.status_code}, expected 401')
    return 'API rejects anonymous request with 401'


def with_retries(check, attempts=6, delay=10, sleep=time.sleep):
    """Amplify/API Gateway can need a short moment after deploy; retry before failing."""
    for attempt in range(1, attempts + 1):
        try:
            return check()
        except (AssertionError, requests.RequestException) as exc:
            if attempt == attempts:
                raise
            print(f'attempt {attempt} failed ({exc}); retrying', flush=True)
            sleep(delay)


def main():
    config = json.loads((ROOT / '.local' / 'deployment.json').read_text(encoding='utf-8'))
    outputs = config['outputs']
    for check in (lambda: check_website(outputs['WebsiteUrl']), lambda: check_api_requires_auth(outputs['ApiUrl'])):
        print('PASS', with_retries(check), flush=True)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:  # noqa: BLE001 - report any failure with a non-zero exit code
        print('FAIL', exc, file=sys.stderr)
        sys.exit(1)
