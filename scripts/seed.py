"""Create demo identities using password entered privately, never argv or output."""
import argparse
from getpass import getpass
from pathlib import Path

import boto3

from aws_common import load_deployment

ROOT = Path(__file__).resolve().parents[1]
ACCOUNTS = [('customer-a', 'CUSTOMER', 'lotus', 'Lotus Studio', 'Minh Anh'),
            ('customer-b', 'CUSTOMER', 'river', 'River Logistics', 'Hoang Nam'),
            ('support-agent', 'STAFF', 'provider', 'ServiceDesk', 'Linh Nguyen')]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--profile')
    args = parser.parse_args()
    config = load_deployment(ROOT)
    session = boto3.Session(profile_name=args.profile or config.get('profile'), region_name=config['region'])
    outputs = config['outputs']
    pool_id = outputs['UserPoolId']
    cognito, table = session.client('cognito-idp'), session.resource('dynamodb').Table(outputs['TableName'])
    for username, role, company_id, company_name, name in ACCOUNTS:
        print('Provisioning', username, '(' + role + ')')
        password = getpass('Set a unique demo password (12+ chars, upper/lower/number/symbol): ')
        if len(password) < 12:
            raise ValueError('Password too short')
        try:
            cognito.admin_create_user(UserPoolId=pool_id, Username=username, MessageAction='SUPPRESS')
        except cognito.exceptions.UsernameExistsException:
            pass
        cognito.admin_set_user_password(UserPoolId=pool_id, Username=username, Password=password, Permanent=True)
        user = cognito.admin_get_user(UserPoolId=pool_id, Username=username)
        sub = next(a['Value'] for a in user['UserAttributes'] if a['Name'] == 'sub')
        table.put_item(Item={'pk': 'USER#' + sub, 'sk': 'PROFILE', 'sub': sub, 'role': role,
                             'companyId': company_id, 'companyName': company_name, 'name': name})
    print('Accounts provisioned. Passwords were not saved. Create sample tickets through the website.')


if __name__ == '__main__':
    main()
