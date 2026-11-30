import importlib
import json
import sys
from pathlib import Path

import boto3
import pytest
from moto import mock_aws

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setenv('AWS_DEFAULT_REGION', 'us-east-1')
    monkeypatch.setenv('TABLE_NAME', 'servicedesk-test')
    with mock_aws():
        db = boto3.resource('dynamodb')
        db.create_table(TableName='servicedesk-test', BillingMode='PAY_PER_REQUEST',
            KeySchema=[{'AttributeName':'pk','KeyType':'HASH'},{'AttributeName':'sk','KeyType':'RANGE'}],
            AttributeDefinitions=[{'AttributeName':n,'AttributeType':'S'} for n in ['pk','sk','companyPk','staffPk','listSk']],
            GlobalSecondaryIndexes=[{'IndexName':n,'KeySchema':[{'AttributeName':k,'KeyType':'HASH'},
                {'AttributeName':'listSk','KeyType':'RANGE'}],'Projection':{'ProjectionType':'ALL'}}
                for n,k in [('CompanyIndex','companyPk'),('StaffIndex','staffPk')]])
        import app as module
        module = importlib.reload(module)
        for uid, company, role in [('alice','a','CUSTOMER'),('bob','b','CUSTOMER'),('staff','provider','STAFF')]:
            module.table.put_item(Item={'pk':'USER#'+uid,'sk':'PROFILE','sub':uid,'companyId':company,
                                        'companyName':company,'name':uid,'role':role})
        yield module


def call(app, route, uid='alice', body=None, tid='', query=None, key='test-idempotency-0001'):
    event = {'routeKey':route,'requestContext':{'requestId':'test','authorizer':{'jwt':{'claims':{'sub':uid}}}},
             'body':json.dumps(body or {}),'headers':{'Idempotency-Key':key},'pathParameters':{'ticketId':tid},
             'queryStringParameters':query}
    result = app.handler(event, None)
    return result['statusCode'], json.loads(result['body'])


def create(app, uid='alice', key='test-idempotency-0001', **extra):
    body = {'title':'Printer offline','description':'Second floor printer not responding','category':'PRINTER',**extra}
    status, item = call(app,'POST /tickets',uid,body,key=key)
    assert status == 201, item
    return item


def test_no_identity_and_unknown_profile(app):
    assert call(app,'GET /me',uid='')[0] == 401
    assert call(app,'GET /me',uid='unknown')[0] == 403


def test_tenant_isolation_and_forged_fields(app):
    ticket = create(app, companyId='b', role='STAFF', createdBy='bob')
    assert ticket['companyId'] == 'a'
    assert ticket['createdBy'] == 'alice'
    tid = ticket['ticketId']
    assert call(app,'GET /tickets/{ticketId}','bob',tid=tid)[0] == 404
    assert call(app,'POST /tickets/{ticketId}/comments','bob',{'message':'intrusion'},tid)[0] == 404
    assert call(app,'GET /tickets','bob')[1]['items'] == []
    assert len(call(app,'GET /tickets','staff')[1]['items']) == 1


def test_duplicate_create_and_payload_conflict(app):
    first = create(app)
    status, again = call(app,'POST /tickets',body={'title':first['title'],'description':first['description'],'category':'PRINTER'})
    assert status == 200 and again['ticketId'] == first['ticketId']
    assert len(call(app,'GET /tickets')[1]['items']) == 1
    assert call(app,'POST /tickets',body={'title':'Changed','description':'Changed','category':'PRINTER'})[0] == 409
    # Same key for another user is an independent operation.
    assert create(app,uid='bob')['ticketId'] != first['ticketId']


def test_status_permissions_versions_and_history(app):
    tid = create(app)['ticketId']
    assert call(app,'PATCH /tickets/{ticketId}/status',body={'status':'IN_PROGRESS','version':1},tid=tid)[0] == 403
    assert call(app,'PATCH /tickets/{ticketId}/status','staff',{'status':'RESOLVED','version':1},tid)[0] == 409
    assert call(app,'PATCH /tickets/{ticketId}/status','staff',{'status':'IN_PROGRESS','version':1},tid)[0] == 200
    assert call(app,'PATCH /tickets/{ticketId}/status','staff',{'status':'RESOLVED','version':1},tid)[0] == 409
    assert call(app,'POST /tickets/{ticketId}/comments','staff',{'message':'Checking now'},tid)[0] == 201
    assert call(app,'PATCH /tickets/{ticketId}/status','staff',{'status':'RESOLVED','version':2},tid)[0] == 200
    status, detail = call(app,'GET /tickets/{ticketId}',tid=tid)
    assert status == 200 and detail['ticket']['status'] == 'RESOLVED'
    assert detail['ticket']['version'] == 3 and len(detail['events']) == 3


@pytest.mark.parametrize('body',[{'title':'','description':'x','category':'OTHER'},
    {'title':'x'*161,'description':'x','category':'OTHER'},
    {'title':'x','description':'x','category':'ADMIN'},
    {'title':'x','description':99,'category':'OTHER'}])
def test_validation(app,body):
    assert call(app,'POST /tickets',body=body)[0] == 400


def test_pagination_cannot_change_scope(app):
    own = create(app)
    other = create(app,uid='bob')
    status, result = call(app,'GET /tickets',query={'limit':'1'})
    assert status == 200 and len(result['items']) == 1
    # A foreign sort key is never used as a tenant key.
    foreign_cursor = other['createdAt']+'#'+other['ticketId']
    status, result = call(app,'GET /tickets',query={'cursor':foreign_cursor})
    assert status == 200
    assert all(x['companyId']=='a' for x in result['items'])
    assert call(app,'GET /tickets',query={'limit':'100'})[0] == 400


def test_dependency_failure_is_safe_and_retryable(app,monkeypatch):
    from botocore.exceptions import ClientError
    def fail(*args,**kwargs):
        raise ClientError({'Error':{'Code':'ProvisionedThroughputExceededException','Message':'private payload'}},'GetItem')
    monkeypatch.setattr(app.table,'get_item',fail)
    status, data = call(app,'GET /me')
    assert status == 503 and 'private payload' not in json.dumps(data)


def test_status_filter_fills_page_past_non_matching_items(app):
    # Newest-first: one NEW ticket buried under three IN_PROGRESS ones. With limit=1 a single
    # DynamoDB page would contain only a non-matching item and return an empty list.
    target = create(app, key='filter-idempotency-0000')
    for i in range(3):
        tid = create(app, key=f'filter-idempotency-000{i + 1}')['ticketId']
        assert call(app,'PATCH /tickets/{ticketId}/status','staff',{'status':'IN_PROGRESS','version':1},tid)[0] == 200
    status, result = call(app,'GET /tickets',query={'status':'NEW','limit':'1'})
    assert status == 200 and [x['ticketId'] for x in result['items']] == [target['ticketId']]
    status, result = call(app,'GET /tickets',query={'status':'IN_PROGRESS','limit':'2'})
    assert len(result['items']) == 2 and result['cursor']
    status, rest = call(app,'GET /tickets',query={'status':'IN_PROGRESS','limit':'2','cursor':result['cursor']})
    assert status == 200 and len(rest['items']) == 1
    assert not {x['ticketId'] for x in rest['items']} & {x['ticketId'] for x in result['items']}


def test_deploy_requires_alert_email():
    import importlib.util
    spec = importlib.util.spec_from_file_location('deploy_script', Path(__file__).resolve().parents[1] / 'scripts' / 'deploy.py')
    deploy = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(deploy)
    with pytest.raises(SystemExit):
        deploy.check_alert_email(None)
    with pytest.raises(SystemExit):
        deploy.check_alert_email('not-an-email')
    keys = {p['ParameterKey'] for p in deploy.stack_parameters('b', 'k', 'ops@example.com', 5)}
    assert keys == {'CodeBucket', 'CodeKey', 'AlertEmail', 'MonthlyBudgetUsd'}


def test_status_filter_and_comment_validation(app):
    ticket = create(app)
    assert call(app,'GET /tickets',query={'status':'RESOLVED'})[1]['items'] == []
    assert call(app,'GET /tickets',query={'status':'NEW'})[1]['items'][0]['ticketId'] == ticket['ticketId']
    assert call(app,'POST /tickets/{ticketId}/comments',body={'message':' '},tid=ticket['ticketId'])[0] == 400


def test_events_carry_company_for_realtime_routing(app):
    status, ticket = call(app, 'POST /tickets', body={'title': 'Printer', 'description': 'Offline', 'category': 'PRINTER'})
    assert status == 201
    call(app, 'POST /tickets/{ticketId}/comments', body={'message': 'Any update?'}, tid=ticket['ticketId'])
    events = app.table.query(KeyConditionExpression=boto3.dynamodb.conditions.Key('pk').eq('TICKET#' + ticket['ticketId'])
                             & boto3.dynamodb.conditions.Key('sk').begins_with('EVENT#'))['Items']
    assert events and all(e['companyId'] == 'a' for e in events)
