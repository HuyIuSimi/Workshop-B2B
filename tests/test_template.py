"""Operational guardrails in the CloudFormation template; no AWS credentials are used."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'infra'))
from template import template  # noqa: E402

T = template()
R = T['Resources']


def of_type(kind):
    return {k: v for k, v in R.items() if v['Type'] == 'AWS::' + kind}


def test_every_alarm_notifies_the_alert_topic():
    alarms = of_type('CloudWatch::Alarm')
    assert len(alarms) >= 4
    for name, a in alarms.items():
        assert a['Properties']['AlarmActions'] == [{'Ref': 'AlertTopic'}], name
        assert a['Properties']['OKActions'] == [{'Ref': 'AlertTopic'}], name


def test_alert_topic_subscribes_parameter_email_not_hardcoded():
    topic = R['AlertTopic']['Properties']
    assert topic['Subscription'] == [{'Protocol': 'email', 'Endpoint': {'Ref': 'AlertEmail'}}]
    import re
    assert not re.search(r'[\w.+-]+@[\w-]+\.[\w.]+', json.dumps(R)), 'no literal email addresses in resources'
    assert 'AllowedPattern' in T['Parameters']['AlertEmail']


def test_topic_policy_scoped_to_cloudwatch_in_this_account_and_tls():
    statements = R['AlertTopicPolicy']['Properties']['PolicyDocument']['Statement']
    allow = next(s for s in statements if s['Effect'] == 'Allow')
    assert allow['Principal'] == {'Service': 'cloudwatch.amazonaws.com'}
    assert allow['Condition']['StringEquals']['aws:SourceAccount'] == {'Ref': 'AWS::AccountId'}
    assert any(s['Effect'] == 'Deny' and s['Condition']['Bool']['aws:SecureTransport'] == 'false' for s in statements)


def test_budget_alerts_on_actual_and_forecast():
    budget = R['Budget']['Properties']
    kinds = {n['Notification']['NotificationType'] for n in budget['NotificationsWithSubscribers']}
    assert kinds == {'ACTUAL', 'FORECASTED'}
    assert budget['Budget']['BudgetLimit']['Amount'] == {'Ref': 'MonthlyBudgetUsd'}


def test_tracing_access_logs_and_retention():
    assert R['Function']['Properties']['TracingConfig'] == {'Mode': 'Active'}
    access = R['Stage']['Properties']['AccessLogSettings']
    assert access['DestinationArn'] == {'Fn::GetAtt': ['ApiAccessLogs', 'Arn']}
    fmt = json.loads(access['Format'])
    assert 'requestId' in fmt and not any('body' in v.lower() or 'authorization' in v.lower() for v in fmt.values())
    for name, group in of_type('Logs::LogGroup').items():
        assert group['Properties']['RetentionInDays'] == 14, name


def test_role_stays_least_privilege():
    statements = R['Role']['Properties']['Policies'][0]['PolicyDocument']['Statement']
    wildcard = [s for s in statements if s['Resource'] == '*']
    assert len(wildcard) == 1 and set(wildcard[0]['Action']) == {'xray:PutTraceSegments', 'xray:PutTelemetryRecords'}
    assert not any(a.endswith('*') for s in statements for a in s['Action'])


def test_security_headers_include_csp_and_hsts():
    headers = R['Hosting']['Properties']['CustomHeaders']['Fn::Sub']
    for key in ['Content-Security-Policy', 'Strict-Transport-Security', 'X-Frame-Options', 'X-Content-Type-Options']:
        assert key in headers
    assert "frame-ancestors 'none'" in headers and 'unsafe-inline' not in headers


def test_amplify_branch_and_output_use_app_id_not_arn():
    # Ref on AWS::Amplify::App returns the ARN; Branch.AppId (max 20 chars) and
    # the deploy script's create_deployment both need the short AppId.
    app_id = {'Fn::GetAtt': ['Hosting', 'AppId']}
    assert R['Branch']['Properties']['AppId'] == app_id
    assert T['Outputs']['AmplifyAppId']['Value'] == app_id


# --- realtime push -------------------------------------------------------------

def test_every_alarm_name_is_unique():
    names = [json.dumps(a['Properties']['AlarmName']) for a in of_type('CloudWatch::Alarm').values()]
    assert len(names) == len(set(names))


def test_every_lambda_role_is_least_privilege():
    for name, role in of_type('IAM::Role').items():
        statements = [s for p in role['Properties']['Policies'] for s in p['PolicyDocument']['Statement']]
        assert not any(a.endswith('*') for s in statements for a in s['Action']), name
        for s in statements:
            if s['Resource'] == '*':
                assert set(s['Action']) <= {'xray:PutTraceSegments', 'xray:PutTelemetryRecords'}, name


def test_realtime_roles_limit_items_by_partition_prefix():
    for name in ('WsRole', 'NotifyRole'):
        statements = R[name]['Properties']['Policies'][0]['PolicyDocument']['Statement']
        item_access = [s for s in statements
                       if any(a in s['Action'] for a in ('dynamodb:GetItem', 'dynamodb:PutItem',
                                                         'dynamodb:DeleteItem', 'dynamodb:Query'))]
        assert item_access, name
        for s in item_access:
            assert 'dynamodb:LeadingKeys' in s['Condition']['ForAllValues:StringLike'], name
    manage = [s for s in R['NotifyRole']['Properties']['Policies'][0]['PolicyDocument']['Statement']
              if s['Action'] == ['execute-api:ManageConnections']]
    assert manage[0]['Resource']['Fn::Sub'].endswith('/POST/@connections/*')


def test_websocket_connect_requires_authorizer_and_stage_does_not_log_tokens():
    assert R['WsApi']['Properties']['ProtocolType'] == 'WEBSOCKET'
    assert R['WsRouteConnect']['Properties']['AuthorizationType'] == 'CUSTOM'
    assert R['WsAuthorizer']['Properties']['IdentitySource'] == ['route.request.querystring.token']
    stage = R['WsStage']['Properties']
    assert 'AccessLogSettings' not in stage
    settings = stage.get('DefaultRouteSettings', {})
    assert settings.get('LoggingLevel', 'OFF') == 'OFF' and not settings.get('DataTraceEnabled', False)


def test_stream_feeds_notifier_with_ticket_items_only():
    assert R['Table']['Properties']['StreamSpecification'] == {'StreamViewType': 'NEW_IMAGE'}
    mapping = R['NotifyStream']['Properties']
    assert mapping['StartingPosition'] == 'LATEST' and mapping['BisectBatchOnFunctionError'] is True
    assert mapping['MaximumRecordAgeInSeconds'] == 60
    for f in mapping['FilterCriteria']['Filters']:
        pattern = json.loads(f['Pattern'])
        assert pattern['dynamodb']['Keys']['pk'] == {'S': [{'prefix': 'TICKET#'}]}


def test_realtime_functions_named_for_deploy_role_scope_with_logs():
    for fn, group in (('WsFunction', 'WsLogGroup'), ('NotifyFunction', 'NotifyLogGroup')):
        assert R[fn]['Properties']['FunctionName']['Fn::Sub'].startswith('${AWS::StackName}-')
        assert R[fn]['DependsOn'] == group


def test_csp_allows_only_this_websocket_api_and_url_is_output():
    headers = R['Hosting']['Properties']['CustomHeaders']['Fn::Sub']
    assert 'wss://${WsApi}.execute-api.${AWS::Region}.amazonaws.com' in headers
    assert 'wss://*' not in headers
    assert T['Outputs']['WebSocketUrl']['Value']['Fn::Sub'].startswith('wss://${WsApi}')
