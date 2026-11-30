"""Generate the reviewable CloudFormation JSON template (no SAM CLI required).

Run `python infra/template.py` to write `infra/template.json`. `scripts/deploy.py`
imports `template()` from this module, so its name and output are a stable contract.
"""
import json
from pathlib import Path


# --------------------------------------------------------------------------- #
# Constants
# --------------------------------------------------------------------------- #

PROJECT_TAG = 'ServiceDesk'

# HTTP API routes: (logical-id suffix, route key). Every route is JWT-protected
# and proxies to the single Lambda integration.
ROUTES = [
    ('Me', 'GET /me'),
    ('Create', 'POST /tickets'),
    ('List', 'GET /tickets'),
    ('Detail', 'GET /tickets/{ticketId}'),
    ('Comment', 'POST /tickets/{ticketId}/comments'),
    ('Status', 'PATCH /tickets/{ticketId}/status'),
]

# Amplify rewrite: send every path without a static-asset extension to index.html
# so the single-page app handles client-side routing.
SPA_REWRITE_SOURCE = '</^[^.]+$|\\.(?!(css|gif|ico|jpg|jpeg|js|png|txt|svg|woff|woff2|ttf|map|json)$)([^.]+$)/>'

# CSP allows only this app, the regional HTTP API and Cognito.
# src/styles.css imports the Be Vietnam Pro font from Google Fonts.
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; script-src 'self'; style-src 'self' https://fonts.googleapis.com; img-src 'self' data:; "
    "font-src 'self' https://fonts.gstatic.com; "
    "connect-src 'self' https://*.execute-api.${AWS::Region}.amazonaws.com https://cognito-idp.${AWS::Region}.amazonaws.com "
    "wss://${WsApi}.execute-api.${AWS::Region}.amazonaws.com; "
    "frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'"
)

SECURITY_HEADERS = [
    ('Content-Security-Policy', CONTENT_SECURITY_POLICY),
    ('Strict-Transport-Security', 'max-age=31536000; includeSubDomains'),
    ('X-Content-Type-Options', 'nosniff'),
    ('Referrer-Policy', 'strict-origin-when-cross-origin'),
    ('X-Frame-Options', 'DENY'),
]


def _security_headers_yaml():
    """Render SECURITY_HEADERS as Amplify customHeaders YAML (${...} resolved by Fn::Sub)."""
    lines = ['customHeaders:', '  - pattern: "**"', '    headers:']
    for key, value in SECURITY_HEADERS:
        lines += [f'      - key: {key}', f'        value: "{value}"']
    return '\n'.join(lines) + '\n'


SECURITY_HEADERS_YAML = _security_headers_yaml()

# HTTP API access log line. Deliberately excludes request bodies, Authorization
# headers and tokens.
ACCESS_LOG_FORMAT = {
    'requestId': '$context.requestId',
    'ip': '$context.identity.sourceIp',
    'requestTime': '$context.requestTime',
    'routeKey': '$context.routeKey',
    'status': '$context.status',
    'latencyMs': '$context.responseLatency',
    'integrationStatus': '$context.integrationStatus',
    'integrationError': '$context.integrationErrorMessage',
    'authorizerError': '$context.authorizer.error',
    'userSub': '$context.authorizer.claims.sub',
}


# --------------------------------------------------------------------------- #
# Intrinsic-function and resource helpers
# --------------------------------------------------------------------------- #

def ref(name):
    return {'Ref': name}


def sub(value):
    return {'Fn::Sub': value}


def arn(name):
    return {'Fn::GetAtt': [name, 'Arn']}


def tags():
    """Standard resource tags."""
    return [{'Key': 'Project', 'Value': PROJECT_TAG}]


def resource(kind, props, why=None, must=None, **other):
    """Build a resource; `why`/`must` persist design intent in CloudFormation Metadata."""
    out = {'Type': 'AWS::' + kind, 'Properties': props, **other}
    if why or must:
        context = {}
        if why:
            context['why'] = why
        if must:
            context['must'] = must
        out['Metadata'] = {'com.aws.cloudformation.Context': context}
    return out


def policy_document(*statements):
    return {'Version': '2012-10-17', 'Statement': list(statements)}


def alarm(description, namespace, metric, dimensions, threshold=1, statistic='Sum', period=60, evaluations=1,
          name=None):
    """Standard alarm that notifies the alert topic on breach and on recovery.

    `name` defaults to the metric so existing alarm names stay stable; pass it when a
    second alarm watches the same metric (e.g. Errors of another function)."""
    return resource('CloudWatch::Alarm', {
        'AlarmName': sub('${AWS::StackName}-' + (name or metric.lower())),
        'AlarmDescription': description,
        'Namespace': namespace,
        'MetricName': metric,
        'Dimensions': dimensions,
        'Statistic': statistic,
        'Period': period,
        'EvaluationPeriods': evaluations,
        'Threshold': threshold,
        'ComparisonOperator': 'GreaterThanOrEqualToThreshold',
        'TreatMissingData': 'notBreaching',
        'AlarmActions': [ref('AlertTopic')],
        'OKActions': [ref('AlertTopic')],
    })


def dashboard_body():
    """CloudWatch dashboard JSON; ${...} placeholders are resolved by Fn::Sub."""
    def widget(x, y, title, metrics, stat='Sum'):
        return {'type': 'metric', 'x': x, 'y': y, 'width': 12, 'height': 6,
                'properties': {'title': title, 'region': '${AWS::Region}', 'stat': stat,
                               'period': 60, 'view': 'timeSeries', 'metrics': metrics}}

    api = ['ApiId', '${Api}']
    fn = ['FunctionName', '${Function}']
    table = ['TableName', '${Table}']
    return json.dumps({'widgets': [
        widget(0, 0, 'HTTP API requests / 4xx / 5xx', [
            ['AWS/ApiGateway', 'Count', *api],
            ['AWS/ApiGateway', '4xx', *api],
            ['AWS/ApiGateway', '5xx', *api]]),
        widget(12, 0, 'HTTP API latency p95 (ms)', [['AWS/ApiGateway', 'Latency', *api]], 'p95'),
        widget(0, 6, 'Lambda invocations / errors / throttles', [
            ['AWS/Lambda', 'Invocations', *fn],
            ['AWS/Lambda', 'Errors', *fn],
            ['AWS/Lambda', 'Throttles', *fn]]),
        widget(12, 6, 'Lambda duration p95 (ms)', [['AWS/Lambda', 'Duration', *fn]], 'p95'),
        widget(0, 12, 'DynamoDB consumed capacity', [
            ['AWS/DynamoDB', 'ConsumedReadCapacityUnits', *table],
            ['AWS/DynamoDB', 'ConsumedWriteCapacityUnits', *table]]),
        widget(12, 12, 'DynamoDB throttle events', [
            ['AWS/DynamoDB', 'ReadThrottleEvents', *table],
            ['AWS/DynamoDB', 'WriteThrottleEvents', *table]]),
        widget(0, 18, 'WebSocket connects / messages / errors', [
            ['AWS/ApiGateway', metric, 'ApiId', '${WsApi}', 'Stage', '${WsStage}']
            for metric in ('ConnectCount', 'MessageCount', 'ClientError', 'ExecutionError')]),
        widget(12, 18, 'Realtime notifier invocations / errors', [
            ['AWS/Lambda', 'Invocations', 'FunctionName', '${NotifyFunction}'],
            ['AWS/Lambda', 'Errors', 'FunctionName', '${NotifyFunction}'],
            ['AWS/Lambda', 'Errors', 'FunctionName', '${WsFunction}']]),
        widget(0, 24, 'Notifier stream IteratorAge max (ms)', [
            ['AWS/Lambda', 'IteratorAge', 'FunctionName', '${NotifyFunction}']], 'Maximum'),
    ]})


# --------------------------------------------------------------------------- #
# Resource groups (merged in this order by template())
# --------------------------------------------------------------------------- #

def data_resources():
    """DynamoDB single table."""
    r = {}
    gsis = [('CompanyIndex', 'companyPk'), ('StaffIndex', 'staffPk')]
    r['Table'] = resource('DynamoDB::Table', {
        'BillingMode': 'PAY_PER_REQUEST',
        'AttributeDefinitions': [{'AttributeName': n, 'AttributeType': 'S'}
                                 for n in ['pk', 'sk', 'companyPk', 'staffPk', 'listSk']],
        'KeySchema': [{'AttributeName': 'pk', 'KeyType': 'HASH'},
                      {'AttributeName': 'sk', 'KeyType': 'RANGE'}],
        'GlobalSecondaryIndexes': [
            {'IndexName': name,
             'KeySchema': [{'AttributeName': key, 'KeyType': 'HASH'},
                           {'AttributeName': 'listSk', 'KeyType': 'RANGE'}],
             'Projection': {'ProjectionType': 'ALL'}}
            for name, key in gsis],
        'SSESpecification': {'SSEEnabled': True},
        # Feeds the realtime notifier. NEW_IMAGE carries companyId, so no extra read is needed.
        'StreamSpecification': {'StreamViewType': 'NEW_IMAGE'},
        'PointInTimeRecoverySpecification': {'PointInTimeRecoveryEnabled': True},
        'TimeToLiveSpecification': {'AttributeName': 'expiresAt', 'Enabled': True},
        'Tags': tags()},
        DeletionPolicy='Delete', UpdateReplacePolicy='Delete',
        why='Single-table design: tickets, events, profiles, idempotency markers. Two GSIs avoid Scan for list routes.',
        must='DeletionPolicy Delete is deliberate so workshop clean-up removes all data. Use Retain plus deletion protection for production.')
    return r


def auth_resources():
    """Cognito user pool (admin-created users only) and public SPA client."""
    r = {}
    r['Pool'] = resource('Cognito::UserPool', {
        'UserPoolName': sub('${AWS::StackName}-users'),
        'UserPoolTier': 'LITE',
        'AdminCreateUserConfig': {'AllowAdminCreateUserOnly': True},
        'UsernameConfiguration': {'CaseSensitive': False},
        'Policies': {'PasswordPolicy': {
            'MinimumLength': 12, 'RequireLowercase': True, 'RequireUppercase': True,
            'RequireNumbers': True, 'RequireSymbols': True}},
        'AccountRecoverySetting': {'RecoveryMechanisms': [{'Name': 'admin_only', 'Priority': 1}]}})
    r['PoolClient'] = resource('Cognito::UserPoolClient', {
        'UserPoolId': ref('Pool'),
        'GenerateSecret': False,
        'ExplicitAuthFlows': ['ALLOW_USER_SRP_AUTH', 'ALLOW_REFRESH_TOKEN_AUTH'],
        'PreventUserExistenceErrors': 'ENABLED',
        'EnableTokenRevocation': True,
        'AccessTokenValidity': 60, 'IdTokenValidity': 60, 'RefreshTokenValidity': 1,
        'TokenValidityUnits': {'AccessToken': 'minutes', 'IdToken': 'minutes', 'RefreshToken': 'days'}})
    return r


def api_resources():
    """Backend and its operations: logs, alerting, budget, IAM role, Lambda,
    HTTP API (authorizer, integration, routes, stage), alarms and dashboard."""
    r = {}

    # Logs, alerting and cost guardrail
    r['LogGroup'] = resource('Logs::LogGroup', {
        'LogGroupName': sub('/aws/lambda/${AWS::StackName}-api'), 'RetentionInDays': 14},
        why='14 days keeps demo and grading evidence while log storage stays at cents per month.')
    r['ApiAccessLogs'] = resource('Logs::LogGroup', {
        'LogGroupName': sub('/aws/apigateway/${AWS::StackName}-http'), 'RetentionInDays': 14},
        why='HTTP API access logs: one JSON line per request for audit and troubleshooting.',
        must='Access log format must not include request bodies, Authorization headers or tokens.')
    r['AlertTopic'] = resource('SNS::Topic', {
        'TopicName': sub('${AWS::StackName}-alerts'),
        'Subscription': [{'Protocol': 'email', 'Endpoint': ref('AlertEmail')}],
        'Tags': tags()},
        why='Delivers CloudWatch alarm state changes to the operator by email.',
        must='Not encrypted with the AWS managed aws/sns key: CloudWatch alarms cannot publish to topics using it. '
             'Messages hold only alarm metadata, no customer data.')
    r['AlertTopicPolicy'] = resource('SNS::TopicPolicy', {
        'Topics': [ref('AlertTopic')],
        'PolicyDocument': policy_document(
            {'Sid': 'AllowCloudWatchAlarmsFromThisAccount', 'Effect': 'Allow',
             'Principal': {'Service': 'cloudwatch.amazonaws.com'}, 'Action': 'sns:Publish',
             'Resource': ref('AlertTopic'),
             'Condition': {'StringEquals': {'aws:SourceAccount': ref('AWS::AccountId')}}},
            {'Sid': 'DenyInsecureTransport', 'Effect': 'Deny', 'Principal': '*', 'Action': 'sns:Publish',
             'Resource': ref('AlertTopic'),
             'Condition': {'Bool': {'aws:SecureTransport': 'false'}}})},
        why='Only CloudWatch in this account may publish; non-TLS publishing is denied.')
    r['Budget'] = resource('Budgets::Budget', {
        'Budget': {'BudgetName': sub('${AWS::StackName}-monthly'), 'BudgetType': 'COST', 'TimeUnit': 'MONTHLY',
                   'BudgetLimit': {'Amount': ref('MonthlyBudgetUsd'), 'Unit': 'USD'}},
        'NotificationsWithSubscribers': [
            {'Notification': {'NotificationType': kind, 'ComparisonOperator': 'GREATER_THAN',
                              'Threshold': pct, 'ThresholdType': 'PERCENTAGE'},
             'Subscribers': [{'SubscriptionType': 'EMAIL', 'Address': ref('AlertEmail')}]}
            for kind, pct in [('ACTUAL', 80), ('FORECASTED', 100)]]},
        why='Cost guardrail: emails at 80 percent of actual and 100 percent of forecast monthly spend.',
        must='Budgets alert only; they are not a spending cap. Scope is the whole account.')

    # Compute
    r['Role'] = resource('IAM::Role', {
        'AssumeRolePolicyDocument': policy_document(
            {'Effect': 'Allow', 'Principal': {'Service': 'lambda.amazonaws.com'}, 'Action': 'sts:AssumeRole'}),
        'Policies': [{'PolicyName': 'ServiceDeskData', 'PolicyDocument': policy_document(
            {'Effect': 'Allow',
             'Action': ['dynamodb:GetItem', 'dynamodb:PutItem', 'dynamodb:UpdateItem', 'dynamodb:Query'],
             'Resource': [arn('Table'), sub('${Table.Arn}/index/*')]},
            {'Effect': 'Allow', 'Action': ['logs:CreateLogStream', 'logs:PutLogEvents'],
             'Resource': arn('LogGroup')},
            {'Effect': 'Allow', 'Action': ['xray:PutTraceSegments', 'xray:PutTelemetryRecords'],
             'Resource': '*'})}]},
        why='Least privilege: four DynamoDB actions on this table, writes to its own log group, X-Ray segments.',
        must='X-Ray PutTraceSegments/PutTelemetryRecords do not support resource-level permissions, so Resource is *.')
    r['Function'] = resource('Lambda::Function', {
        'FunctionName': sub('${AWS::StackName}-api'),
        'Runtime': 'python3.13',
        'Handler': 'app.handler',
        'Role': arn('Role'),
        'MemorySize': 256,
        'Timeout': 15,
        'Architectures': ['arm64'],
        'TracingConfig': {'Mode': 'Active'},
        'Code': {'S3Bucket': ref('CodeBucket'), 'S3Key': ref('CodeKey')},
        'Environment': {'Variables': {'TABLE_NAME': ref('Table')}}},
        DependsOn='LogGroup',
        why='X-Ray active tracing shows Lambda and DynamoDB latency per request (HTTP APIs do not emit X-Ray traces).')

    # HTTP API
    r['Api'] = resource('ApiGatewayV2::Api', {
        'Name': sub('${AWS::StackName}-http'),
        'ProtocolType': 'HTTP',
        'CorsConfiguration': {
            'AllowOrigins': [sub('https://main.${Hosting.DefaultDomain}')],
            'AllowMethods': ['GET', 'POST', 'PATCH', 'OPTIONS'],
            'AllowHeaders': ['content-type', 'authorization', 'idempotency-key'],
            'MaxAge': 300}})
    r['Authorizer'] = resource('ApiGatewayV2::Authorizer', {
        'ApiId': ref('Api'),
        'Name': 'CognitoJWT',
        'AuthorizerType': 'JWT',
        'IdentitySource': ['$request.header.Authorization'],
        'JwtConfiguration': {
            'Audience': [ref('PoolClient')],
            'Issuer': sub('https://cognito-idp.${AWS::Region}.amazonaws.com/${Pool}')}})
    r['Integration'] = resource('ApiGatewayV2::Integration', {
        'ApiId': ref('Api'),
        'IntegrationType': 'AWS_PROXY',
        'IntegrationUri': arn('Function'),
        'PayloadFormatVersion': '2.0',
        'TimeoutInMillis': 20000})
    for name, route in ROUTES:
        r['Route' + name] = resource('ApiGatewayV2::Route', {
            'ApiId': ref('Api'),
            'RouteKey': route,
            'AuthorizationType': 'JWT',
            'AuthorizationScopes': ['aws.cognito.signin.user.admin'],
            'AuthorizerId': ref('Authorizer'),
            'Target': sub('integrations/${Integration}')})
    r['Stage'] = resource('ApiGatewayV2::Stage', {
        'ApiId': ref('Api'),
        'StageName': '$default',
        'AutoDeploy': True,
        'DefaultRouteSettings': {'ThrottlingBurstLimit': 10, 'ThrottlingRateLimit': 5},
        'AccessLogSettings': {'DestinationArn': arn('ApiAccessLogs'), 'Format': json.dumps(ACCESS_LOG_FORMAT)}},
        why='Throttling protects Lambda/DynamoDB and cost; access logs record every request without bodies.')
    r['Permission'] = resource('Lambda::Permission', {
        'Action': 'lambda:InvokeFunction',
        'FunctionName': ref('Function'),
        'Principal': 'apigateway.amazonaws.com',
        'SourceArn': sub('arn:${AWS::Partition}:execute-api:${AWS::Region}:${AWS::AccountId}:${Api}/*/*')})

    # Alarms and dashboard
    function_dim = [{'Name': 'FunctionName', 'Value': ref('Function')}]
    r['ApiAlarm'] = alarm(
        'ServiceDesk HTTP API returned 5xx in the last minute. Check the dashboard, API access logs and Lambda logs.',
        'AWS/ApiGateway', '5xx', [{'Name': 'ApiId', 'Value': ref('Api')}])
    r['LambdaErrorAlarm'] = alarm(
        'ServiceDesk Lambda raised unhandled errors. Check Lambda logs and X-Ray traces.',
        'AWS/Lambda', 'Errors', function_dim)
    r['LambdaThrottleAlarm'] = alarm(
        'ServiceDesk Lambda was throttled. Check reserved concurrency and traffic.',
        'AWS/Lambda', 'Throttles', function_dim)

    def table_metric(metric_id, metric_name):
        return {'Id': metric_id, 'ReturnData': False, 'MetricStat': {'Stat': 'Sum', 'Period': 60, 'Metric': {
            'Namespace': 'AWS/DynamoDB', 'MetricName': metric_name,
            'Dimensions': [{'Name': 'TableName', 'Value': ref('Table')}]}}}

    r['TableThrottleAlarm'] = resource('CloudWatch::Alarm', {
        'AlarmName': sub('${AWS::StackName}-dynamodb-throttles'),
        'AlarmDescription': 'ServiceDesk DynamoDB table throttled reads or writes. Check the dashboard and hot keys.',
        'Metrics': [
            table_metric('r', 'ReadThrottleEvents'),
            table_metric('w', 'WriteThrottleEvents'),
            {'Id': 'total', 'Expression': 'FILL(r, 0) + FILL(w, 0)', 'Label': 'Throttle events', 'ReturnData': True}],
        'EvaluationPeriods': 1,
        'Threshold': 1,
        'ComparisonOperator': 'GreaterThanOrEqualToThreshold',
        'TreatMissingData': 'notBreaching',
        'AlarmActions': [ref('AlertTopic')],
        'OKActions': [ref('AlertTopic')]})
    r['Dashboard'] = resource('CloudWatch::Dashboard', {
        'DashboardName': sub('${AWS::StackName}-ops'),
        'DashboardBody': sub(dashboard_body())},
        why='One screen for the demo: API traffic and errors, Lambda health and latency, DynamoDB capacity and throttles.')
    return r


def lambda_role(log_group, *statements, why):
    """Execution role: the given statements plus its own log group and X-Ray segments."""
    return resource('IAM::Role', {
        'AssumeRolePolicyDocument': policy_document(
            {'Effect': 'Allow', 'Principal': {'Service': 'lambda.amazonaws.com'}, 'Action': 'sts:AssumeRole'}),
        'Policies': [{'PolicyName': 'ServiceDeskRealtime', 'PolicyDocument': policy_document(
            *statements,
            {'Effect': 'Allow', 'Action': ['logs:CreateLogStream', 'logs:PutLogEvents'], 'Resource': arn(log_group)},
            {'Effect': 'Allow', 'Action': ['xray:PutTraceSegments', 'xray:PutTelemetryRecords'], 'Resource': '*'})}]},
        why=why)


def leading_keys(*prefixes):
    """Restrict DynamoDB item access to partition keys with these prefixes."""
    return {'ForAllValues:StringLike': {'dynamodb:LeadingKeys': list(prefixes)}}


def realtime_function(name, handler, role, log_group, timeout, variables, why):
    return resource('Lambda::Function', {
        'FunctionName': sub('${AWS::StackName}-' + name),
        'Runtime': 'python3.13',
        'Handler': handler,
        'Role': arn(role),
        'MemorySize': 256,
        'Timeout': timeout,
        'Architectures': ['arm64'],
        'TracingConfig': {'Mode': 'Active'},
        'Code': {'S3Bucket': ref('CodeBucket'), 'S3Key': ref('CodeKey')},
        'Environment': {'Variables': {'TABLE_NAME': ref('Table'), **variables}}},
        DependsOn=log_group, why=why)


# Stream records the notifier needs: new ticket (META at version 1) and every ticket event.
# A status change also MODIFYs META, which is skipped here to avoid a duplicate push.
STREAM_FILTERS = [
    {'dynamodb': {'Keys': {'pk': {'S': [{'prefix': 'TICKET#'}]}, 'sk': {'S': [{'prefix': 'EVENT#'}]}}}},
    {'dynamodb': {'Keys': {'pk': {'S': [{'prefix': 'TICKET#'}]}, 'sk': {'S': ['META']}},
                  'NewImage': {'version': {'N': ['1']}}}},
]


def realtime_resources():
    """Realtime push: WebSocket API with a Cognito-backed authorizer, and a DynamoDB Streams notifier."""
    r = {}
    lambda_uri = 'arn:${AWS::Partition}:apigateway:${AWS::Region}:lambda:path/2015-03-31/functions/${WsFunction.Arn}/invocations'
    for log_group, name in [('WsLogGroup', 'ws'), ('NotifyLogGroup', 'notify')]:
        r[log_group] = resource('Logs::LogGroup', {
            'LogGroupName': sub('/aws/lambda/${AWS::StackName}-' + name), 'RetentionInDays': 14})

    r['WsRole'] = lambda_role(
        'WsLogGroup',
        {'Effect': 'Allow', 'Action': ['dynamodb:GetItem'], 'Resource': arn('Table'),
         'Condition': leading_keys('USER#*')},
        {'Effect': 'Allow', 'Action': ['dynamodb:PutItem', 'dynamodb:DeleteItem'], 'Resource': arn('Table'),
         'Condition': leading_keys('WSCONN#*')},
        why='Authorizer reads only user profiles; $connect/$disconnect write only WSCONN# items. '
            'cognito-idp:GetUser is authorized by the access token itself, not IAM.')
    r['NotifyRole'] = lambda_role(
        'NotifyLogGroup',
        {'Effect': 'Allow',
         'Action': ['dynamodb:DescribeStream', 'dynamodb:GetRecords', 'dynamodb:GetShardIterator',
                    'dynamodb:ListStreams'],
         'Resource': sub('${Table.Arn}/stream/*')},
        {'Effect': 'Allow', 'Action': ['dynamodb:Query', 'dynamodb:DeleteItem'], 'Resource': arn('Table'),
         'Condition': leading_keys('WSCONN#*')},
        {'Effect': 'Allow', 'Action': ['execute-api:ManageConnections'],
         'Resource': sub('arn:${AWS::Partition}:execute-api:${AWS::Region}:${AWS::AccountId}:${WsApi}/${WsStage}/POST/@connections/*')},
        why='Notifier reads the stream, looks up and prunes WSCONN# items, and may only post to this API stage.')

    r['WsFunction'] = realtime_function(
        'ws', 'realtime.ws_handler', 'WsRole', 'WsLogGroup', 10,
        {'USER_POOL_ID': ref('Pool'), 'CLIENT_ID': ref('PoolClient')},
        why='One function serves the $connect REQUEST authorizer and the $connect/$disconnect routes.')
    r['NotifyFunction'] = realtime_function(
        'notify', 'realtime.notify_handler', 'NotifyRole', 'NotifyLogGroup', 30,
        {'WS_ENDPOINT': sub('https://${WsApi}.execute-api.${AWS::Region}.amazonaws.com/${WsStage}')},
        why='Turns ticket writes into "ticket changed" hints. Frames carry no ticket data; clients re-read via REST.')

    r['WsApi'] = resource('ApiGatewayV2::Api', {
        'Name': sub('${AWS::StackName}-ws'),
        'ProtocolType': 'WEBSOCKET',
        'RouteSelectionExpression': '$request.body.action'},
        why='Server push to browsers without polling; only $connect/$disconnect exist, clients never send actions.')
    r['WsAuthorizer'] = resource('ApiGatewayV2::Authorizer', {
        'ApiId': ref('WsApi'),
        'Name': 'CognitoAccessToken',
        'AuthorizerType': 'REQUEST',
        'IdentitySource': ['route.request.querystring.token'],
        'AuthorizerUri': sub(lambda_uri)},
        why='WebSocket APIs have no JWT authorizer. Browsers cannot set headers on WebSocket, so the access token '
            'travels in the query string over TLS and is verified by Cognito GetUser.',
        must='No connection without a valid access token of this user pool and app client.')
    r['WsIntegration'] = resource('ApiGatewayV2::Integration', {
        'ApiId': ref('WsApi'),
        'IntegrationType': 'AWS_PROXY',
        'IntegrationUri': sub(lambda_uri)})
    r['WsRouteConnect'] = resource('ApiGatewayV2::Route', {
        'ApiId': ref('WsApi'),
        'RouteKey': '$connect',
        'AuthorizationType': 'CUSTOM',
        'AuthorizerId': ref('WsAuthorizer'),
        'Target': sub('integrations/${WsIntegration}')})
    r['WsRouteDisconnect'] = resource('ApiGatewayV2::Route', {
        'ApiId': ref('WsApi'),
        'RouteKey': '$disconnect',
        'AuthorizationType': 'NONE',
        'Target': sub('integrations/${WsIntegration}')})
    r['WsStage'] = resource('ApiGatewayV2::Stage', {
        'ApiId': ref('WsApi'),
        'StageName': 'live',
        'AutoDeploy': True,
        'DefaultRouteSettings': {'ThrottlingBurstLimit': 10, 'ThrottlingRateLimit': 5}},
        DependsOn=['WsRouteConnect', 'WsRouteDisconnect'],
        why='Throttling caps connection attempts. Lambda functions log structured, token-free events instead.',
        must='Do not enable execution logging or data trace: the query string carries the access token.')
    r['WsPermission'] = resource('Lambda::Permission', {
        'Action': 'lambda:InvokeFunction',
        'FunctionName': ref('WsFunction'),
        'Principal': 'apigateway.amazonaws.com',
        'SourceArn': sub('arn:${AWS::Partition}:execute-api:${AWS::Region}:${AWS::AccountId}:${WsApi}/*')})
    r['NotifyStream'] = resource('Lambda::EventSourceMapping', {
        'EventSourceArn': {'Fn::GetAtt': ['Table', 'StreamArn']},
        'FunctionName': ref('NotifyFunction'),
        'StartingPosition': 'LATEST',
        'BatchSize': 100,
        'MaximumBatchingWindowInSeconds': 0,
        'MaximumRetryAttempts': 2,
        'MaximumRecordAgeInSeconds': 60,
        'BisectBatchOnFunctionError': True,
        'FilterCriteria': {'Filters': [{'Pattern': json.dumps(f)} for f in STREAM_FILTERS]}},
        why='Event-driven fan-out decoupled from the API path. Hints older than 60 s are dropped: clients '
            'resync over REST when they (re)connect, so no DLQ is needed.')

    r['WsErrorAlarm'] = alarm(
        'ServiceDesk WebSocket authorizer/connect Lambda raised errors. Check /aws/lambda/<stack>-ws logs.',
        'AWS/Lambda', 'Errors', [{'Name': 'FunctionName', 'Value': ref('WsFunction')}], name='ws-errors')
    r['NotifyErrorAlarm'] = alarm(
        'ServiceDesk realtime notifier raised errors. Check /aws/lambda/<stack>-notify logs.',
        'AWS/Lambda', 'Errors', [{'Name': 'FunctionName', 'Value': ref('NotifyFunction')}], name='notify-errors')
    r['NotifyIteratorAgeAlarm'] = alarm(
        'ServiceDesk realtime notifier is falling behind the DynamoDB stream (IteratorAge >= 30 s).',
        'AWS/Lambda', 'IteratorAge', [{'Name': 'FunctionName', 'Value': ref('NotifyFunction')}],
        threshold=30000, statistic='Maximum', name='notify-iterator-age')
    return r


def hosting_resources():
    """Amplify static hosting for the SPA with security headers."""
    r = {}
    r['Hosting'] = resource('Amplify::App', {
        'Name': sub('${AWS::StackName}-web'),
        'Platform': 'WEB',
        'CustomRules': [{'Source': SPA_REWRITE_SOURCE, 'Target': '/index.html', 'Status': '200'}],
        'CustomHeaders': sub(SECURITY_HEADERS_YAML)},
        why='CSP limits scripts to this origin and API calls to the regional HTTP API and Cognito, '
            'reducing XSS risk to the session token kept in sessionStorage.')
    r['Branch'] = resource('Amplify::Branch', {
        'AppId': {'Fn::GetAtt': ['Hosting', 'AppId']},  # Ref returns the ARN
        'BranchName': 'main',
        'Stage': 'PRODUCTION',
        'EnableAutoBuild': False})
    return r


# --------------------------------------------------------------------------- #
# Template
# --------------------------------------------------------------------------- #

def parameters():
    return {
        'CodeBucket': {'Type': 'String'},
        'CodeKey': {'Type': 'String'},
        'AlertEmail': {
            'Type': 'String',
            'AllowedPattern': r'^[^@\s]+@[^@\s]+\.[^@\s]+$',
            'ConstraintDescription': 'A valid email address for alarm and budget alerts.',
            'Description': 'Receives CloudWatch alarm and AWS Budgets emails. Confirm the SNS subscription email after deploy.'},
        'MonthlyBudgetUsd': {
            'Type': 'Number', 'Default': 5, 'MinValue': 1,
            'Description': 'Monthly cost budget in USD for the alert thresholds.'},
    }


def outputs():
    return {
        'ApiUrl': {'Value': sub('https://${Api}.execute-api.${AWS::Region}.amazonaws.com')},
        'UserPoolId': {'Value': ref('Pool')},
        'UserPoolClientId': {'Value': ref('PoolClient')},
        'TableName': {'Value': ref('Table')},
        'FunctionName': {'Value': ref('Function')},
        'AmplifyAppId': {'Value': {'Fn::GetAtt': ['Hosting', 'AppId']}},
        'WebsiteUrl': {'Value': sub('https://main.${Hosting.DefaultDomain}')},
        'ApiId': {'Value': ref('Api')},
        'AlertTopicArn': {'Value': ref('AlertTopic')},
        'WebSocketUrl': {'Value': sub('wss://${WsApi}.execute-api.${AWS::Region}.amazonaws.com/${WsStage}')},
        'WsApiId': {'Value': ref('WsApi')},
        'WsFunctionName': {'Value': ref('WsFunction')},
        'NotifyFunctionName': {'Value': ref('NotifyFunction')},
        'DashboardUrl': {'Value': sub('https://${AWS::Region}.console.aws.amazon.com/cloudwatch/home'
                                      '?region=${AWS::Region}#dashboards:name=${Dashboard}')},
    }


def template():
    resources = {**data_resources(), **auth_resources(), **api_resources(), **realtime_resources(),
                 **hosting_resources()}
    return {
        'AWSTemplateFormatVersion': '2010-09-09',
        'Description': 'ServiceDesk workshop: authenticated B2B support portal',
        'Parameters': parameters(),
        'Resources': resources,
        'Outputs': outputs(),
    }


if __name__ == '__main__':
    path = Path(__file__).with_name('template.json')
    path.write_text(json.dumps(template(), indent=2), encoding='utf-8')
    print(path)
