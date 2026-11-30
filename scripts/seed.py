"""Create demo identities. Passwords never go through argv or stdout.

Default: type each password privately (getpass).
--generate: for terminals that cannot read hidden input (e.g. embedded IDE terminals),
generate strong random passwords and store them only in .local/demo-accounts.json
(git-ignored), which smoke.mjs also reads. Open that file yourself to log in during the demo.
"""
import argparse
import json
import secrets
import string
from getpass import getpass
from pathlib import Path

import boto3

from aws_common import load_deployment

ROOT = Path(__file__).resolve().parents[1]
ACCOUNTS_FILE = ROOT / '.local' / 'demo-accounts.json'
ACCOUNTS = [('customer-a', 'CUSTOMER', 'lotus', 'Lotus Studio', 'Minh Anh'),
            ('customer-b', 'CUSTOMER', 'river', 'River Logistics', 'Hoang Nam'),
            ('support-agent', 'STAFF', 'provider', 'ServiceDesk', 'Linh Nguyen')]
SYMBOLS = '!@#%^*-_=+'


def generate_password(length=20):
    """Random password that always satisfies the pool policy (upper, lower, digit, symbol)."""
    pools = [string.ascii_uppercase, string.ascii_lowercase, string.digits, SYMBOLS]
    chars = [secrets.choice(p) for p in pools]
    chars += [secrets.choice(''.join(pools)) for _ in range(length - len(chars))]
    secrets.SystemRandom().shuffle(chars)
    return ''.join(chars)


def ask_password():
    password = getpass('Set a unique demo password (12+ chars, upper/lower/number/symbol): ')
    if len(password) < 12:
        raise ValueError('Password too short')
    return password


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--profile')
    parser.add_argument('--generate', action='store_true',
                        help='Generate random passwords into .local/demo-accounts.json instead of prompting.')
    args = parser.parse_args()
    config = load_deployment(ROOT)
    session = boto3.Session(profile_name=args.profile or config.get('profile'), region_name=config['region'])
    outputs = config['outputs']
    pool_id = outputs['UserPoolId']
    cognito, table = session.client('cognito-idp'), session.resource('dynamodb').Table(outputs['TableName'])
    generated = {}
    for username, role, company_id, company_name, name in ACCOUNTS:
        print('Provisioning', username, '(' + role + ')')
        password = generate_password() if args.generate else ask_password()
        try:
            cognito.admin_create_user(UserPoolId=pool_id, Username=username, MessageAction='SUPPRESS')
        except cognito.exceptions.UsernameExistsException:
            pass
        cognito.admin_set_user_password(UserPoolId=pool_id, Username=username, Password=password, Permanent=True)
        user = cognito.admin_get_user(UserPoolId=pool_id, Username=username)
        sub = next(a['Value'] for a in user['UserAttributes'] if a['Name'] == 'sub')
        table.put_item(Item={'pk': 'USER#' + sub, 'sk': 'PROFILE', 'sub': sub, 'role': role,
                             'companyId': company_id, 'companyName': company_name, 'name': name})
        if args.generate:
            generated[username] = password
            # Written after every account so a partial run still records what was set.
            ACCOUNTS_FILE.write_text(json.dumps(generated, indent=2), encoding='utf-8')
    if args.generate:
        print('Accounts provisioned. Passwords are only in', ACCOUNTS_FILE, '(git-ignored; do not share or commit).')
    else:
        print('Accounts provisioned. Passwords were not saved. Create sample tickets through the website.')


if __name__ == '__main__':
    main()
