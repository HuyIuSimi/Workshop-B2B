"""Realtime push: authorizer, connection bookkeeping and stream fan-out (moto DynamoDB, no real AWS)."""
import base64
import importlib
import json
import logging
import sys
import time
from pathlib import Path

import boto3
import pytest
from boto3.dynamodb.types import TypeSerializer
from botocore.exceptions import ClientError
from moto import mock_aws

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

REGION = 'us-east-1'
POOL = 'us-east-1_TestPool'
CLIENT = 'test-client-id'
ISSUER = f'https://cognito-idp.{REGION}.amazonaws.com/{POOL}'
ARN = 'arn:aws:execute-api:us-east-1:123456789012:abc123/live/$connect'
TICKET = 'a' * 32
serializer = TypeSerializer()


def jwt(**claims):
    """Unsigned token-shaped string; signature checking is Cognito's job (stubbed)."""
    body = {'iss': ISSUER, 'client_id': CLIENT, 'token_use': 'access', 'exp': time.time() + 600, 'sub': 'alice',
            **claims}
    enc = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip('=')
    return f"{enc({'alg': 'RS256'})}.{enc(body)}.c2lnbmF0dXJl"


class FakeCognito:
    def __init__(self):
        self.calls = 0
        self.fail = None

    def get_user(self, AccessToken):
        self.calls += 1
        if self.fail:
            raise ClientError({'Error': {'Code': self.fail, 'Message': 'x'}}, 'GetUser')
        sub = json.loads(base64.urlsafe_b64decode(AccessToken.split('.')[1] + '==='))['sub']
        return {'Username': sub, 'UserAttributes': [{'Name': 'sub', 'Value': sub}]}


class FakeManagement:
    def __init__(self):
        self.sent = []
        self.gone = set()
        self.broken = set()

    def post_to_connection(self, ConnectionId, Data):
        if ConnectionId in self.gone:
            raise ClientError({'Error': {'Code': 'GoneException', 'Message': 'gone'}}, 'PostToConnection')
        if ConnectionId in self.broken:
            raise ClientError({'Error': {'Code': 'LimitExceededException', 'Message': 'x'}}, 'PostToConnection')
        self.sent.append((ConnectionId, json.loads(Data)))


@pytest.fixture
def rt(monkeypatch):
    monkeypatch.setenv('AWS_DEFAULT_REGION', REGION)
    monkeypatch.setenv('AWS_REGION', REGION)
    monkeypatch.setenv('TABLE_NAME', 'servicedesk-test')
    monkeypatch.setenv('USER_POOL_ID', POOL)
    monkeypatch.setenv('CLIENT_ID', CLIENT)
    with mock_aws():
        boto3.resource('dynamodb').create_table(
            TableName='servicedesk-test', BillingMode='PAY_PER_REQUEST',
            KeySchema=[{'AttributeName': 'pk', 'KeyType': 'HASH'}, {'AttributeName': 'sk', 'KeyType': 'RANGE'}],
            AttributeDefinitions=[{'AttributeName': n, 'AttributeType': 'S'} for n in ['pk', 'sk']])
        import realtime as module
        module = importlib.reload(module)
        module.cognito = FakeCognito()
        module._mgmt = FakeManagement()
        for uid, company, role in [('alice', 'a', 'CUSTOMER'), ('bob', 'b', 'CUSTOMER'), ('staff', 'provider', 'STAFF')]:
            module.table.put_item(Item={'pk': 'USER#' + uid, 'sk': 'PROFILE', 'sub': uid, 'companyId': company,
                                        'role': role, 'name': uid})
        yield module


def authorize(rt, token=None, **extra):
    event = {'type': 'REQUEST', 'methodArn': ARN, 'headers': {},
             'queryStringParameters': {} if token is None else {'token': token}, **extra}
    return rt.ws_handler(event, None)


def effect(result):
    return result['policyDocument']['Statement'][0]['Effect']


# --- authorizer --------------------------------------------------------------

@pytest.mark.parametrize('token', [None, '', 'not-a-jwt', 'a.b', 'x' * 5000])
def test_malformed_tokens_are_denied_without_calling_cognito(rt, token):
    assert effect(authorize(rt, token)) == 'Deny'
    assert rt.cognito.calls == 0


@pytest.mark.parametrize('claims', [
    {'iss': 'https://cognito-idp.us-east-1.amazonaws.com/us-east-1_Other'},
    {'client_id': 'other-client'},
    {'token_use': 'id'},
    {'exp': time.time() - 1},
])
def test_foreign_id_or_expired_tokens_are_denied_before_cognito(rt, claims):
    assert effect(authorize(rt, jwt(**claims))) == 'Deny'
    assert rt.cognito.calls == 0


def test_token_rejected_by_cognito_is_denied(rt):
    rt.cognito.fail = 'NotAuthorizedException'
    assert effect(authorize(rt, jwt())) == 'Deny'


def test_user_without_profile_is_denied(rt):
    assert effect(authorize(rt, jwt(sub='mallory'))) == 'Deny'


def test_customer_and_staff_get_their_scope(rt):
    customer = authorize(rt, jwt(sub='alice'))
    assert effect(customer) == 'Allow'
    assert customer['policyDocument']['Statement'][0]['Resource'] == ARN
    assert customer['context'] == {'sub': 'alice', 'role': 'CUSTOMER', 'scope': 'COMPANY#a'}
    assert authorize(rt, jwt(sub='staff'))['context']['scope'] == 'STAFF'


def test_token_never_logged(rt, caplog):
    token = jwt(sub='alice')
    with caplog.at_level(logging.INFO):
        authorize(rt, token)
        authorize(rt, jwt(token_use='id'))
        rt.cognito.fail = 'NotAuthorizedException'
        authorize(rt, token)
    assert caplog.records
    assert token not in caplog.text and 'eyJ' not in caplog.text


# --- connect / disconnect ---------------------------------------------------------

def connect(rt, connection_id, scope, sub='x', role='CUSTOMER'):
    return rt.ws_handler({'requestContext': {'eventType': 'CONNECT', 'connectionId': connection_id,
                                             'authorizer': {'scope': scope, 'sub': sub, 'role': role}}}, None)


def test_connect_stores_connection_under_scope_with_ttl(rt):
    assert connect(rt, 'c1', 'COMPANY#a')['statusCode'] == 200
    item = rt.table.get_item(Key={'pk': 'WSCONN#COMPANY#a', 'sk': 'CONN#c1'})['Item']
    assert item['connectionId'] == 'c1'
    assert time.time() + 7200 <= item['expiresAt'] <= time.time() + 7600


def test_connect_without_authorizer_scope_is_refused(rt):
    result = rt.ws_handler({'requestContext': {'eventType': 'CONNECT', 'connectionId': 'c1', 'authorizer': {}}}, None)
    assert result['statusCode'] == 403


def test_disconnect_removes_connection_and_tolerates_missing_context(rt):
    connect(rt, 'c1', 'COMPANY#a')
    rt.ws_handler({'requestContext': {'eventType': 'DISCONNECT', 'connectionId': 'c1',
                                      'authorizer': {'scope': 'COMPANY#a'}}}, None)
    assert 'Item' not in rt.table.get_item(Key={'pk': 'WSCONN#COMPANY#a', 'sk': 'CONN#c1'})
    result = rt.ws_handler({'requestContext': {'eventType': 'DISCONNECT', 'connectionId': 'c2'}}, None)
    assert result['statusCode'] == 200


# --- notifier -----------------------------------------------------------------------

def record(name, **image):
    return {'eventName': name, 'dynamodb': {'NewImage': {k: serializer.serialize(v) for k, v in image.items()}}}


def comment(ticket=TICKET, company='a'):
    return record('INSERT', pk='TICKET#' + ticket, sk='EVENT#2026#x', type='COMMENT', companyId=company,
                  message='secret printer details')


def test_change_reaches_owner_company_and_staff_only(rt):
    connect(rt, 'alice-1', 'COMPANY#a')
    connect(rt, 'bob-1', 'COMPANY#b')
    connect(rt, 'staff-1', 'STAFF')
    rt.notify_handler({'Records': [comment()]}, None)
    assert sorted(c for c, _ in rt._mgmt.sent) == ['alice-1', 'staff-1']


def test_frame_carries_no_ticket_data(rt):
    connect(rt, 'alice-1', 'COMPANY#a')
    rt.notify_handler({'Records': [comment()]}, None)
    (_, frame), = rt._mgmt.sent
    assert frame == {'type': 'ticket.changed', 'ticketId': TICKET, 'kind': 'comment'}


def test_gone_connection_is_pruned_and_other_errors_do_not_fail_batch(rt):
    connect(rt, 'gone-1', 'COMPANY#a')
    connect(rt, 'broken-1', 'COMPANY#a')
    connect(rt, 'ok-1', 'COMPANY#a')
    rt._mgmt.gone.add('gone-1')
    rt._mgmt.broken.add('broken-1')
    result = rt.notify_handler({'Records': [comment()]}, None)
    assert result == {'tickets': 1, 'sent': 1, 'gone': 1, 'failed': 1}
    assert 'Item' not in rt.table.get_item(Key={'pk': 'WSCONN#COMPANY#a', 'sk': 'CONN#gone-1'})


def test_one_frame_per_ticket_per_batch_with_highest_priority_kind(rt):
    connect(rt, 'alice-1', 'COMPANY#a')
    status = record('INSERT', pk='TICKET#' + TICKET, sk='EVENT#2026#y', type='STATUS', companyId='a')
    removed = record('REMOVE', pk='TICKET#' + TICKET, sk='META', companyId='a')
    rt.notify_handler({'Records': [comment(), status, removed]}, None)
    assert [frame['kind'] for _, frame in rt._mgmt.sent] == ['status']


def test_new_ticket_is_reported_as_created(rt):
    connect(rt, 'staff-1', 'STAFF')
    rt.notify_handler({'Records': [record('INSERT', pk='TICKET#' + TICKET, sk='META', companyId='a', version=1)]}, None)
    assert rt._mgmt.sent[0][1]['kind'] == 'created'


def test_expired_connection_and_non_ticket_records_are_ignored(rt):
    rt.table.put_item(Item={'pk': 'WSCONN#COMPANY#a', 'sk': 'CONN#old', 'connectionId': 'old',
                            'expiresAt': int(time.time()) - 10})
    other = record('INSERT', pk='USER#alice', sk='PROFILE', companyId='a')
    bad_id = comment(ticket='../../etc')
    rt.notify_handler({'Records': [comment(), other, bad_id]}, None)
    assert rt._mgmt.sent == []
