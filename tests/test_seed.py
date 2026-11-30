"""Generated demo passwords must satisfy the Cognito policy; no AWS calls."""
import importlib.util
import string
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
spec = importlib.util.spec_from_file_location('seed_script', SCRIPTS / 'seed.py')
seed = importlib.util.module_from_spec(spec)
spec.loader.exec_module(seed)


def test_generated_password_meets_policy_and_is_random():
    passwords = {seed.generate_password() for _ in range(50)}
    assert len(passwords) == 50
    for p in passwords:
        assert len(p) >= 12
        assert any(c in string.ascii_uppercase for c in p)
        assert any(c in string.ascii_lowercase for c in p)
        assert any(c in string.digits for c in p)
        assert any(c in seed.SYMBOLS for c in p)


def test_generated_accounts_file_is_git_ignored():
    assert seed.ACCOUNTS_FILE.parent.name == '.local'
    gitignore = (SCRIPTS.parent / '.gitignore').read_text(encoding='utf-8').splitlines()
    assert '.local/' in gitignore
