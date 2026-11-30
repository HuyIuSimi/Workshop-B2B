"""Realtime push for ServiceDesk over API Gateway WebSocket.

Two Lambda entry points share this module:
- ws_handler: REQUEST authorizer for $connect, plus the $connect / $disconnect routes.
- notify_handler: consumes the table's DynamoDB stream and pushes "ticket X changed" hints.

Pushed frames carry no ticket data ({type, ticketId, kind}); clients re-read through the
authenticated REST API, so authorization stays in one place (backend/app.py ticket_for()).
Tokens arrive in the query string and must never be logged.
"""
import base64
import json
import logging
import os
import re
import time
from datetime import datetime, timezone

import boto3
from boto3.dynamodb.conditions import Attr, Key
from boto3.dynamodb.types import TypeDeserializer
from botocore.config import Config
from botocore.exceptions import ClientError

log = logging.getLogger()
log.setLevel(logging.INFO)

REGION = os.environ.get('AWS_REGION') or os.environ.get('AWS_DEFAULT_REGION', 'us-east-1')
USER_POOL_ID = os.environ.get('USER_POOL_ID', '')
CLIENT_ID = os.environ.get('CLIENT_ID', '')
WS_ENDPOINT = os.environ.get('WS_ENDPOINT', '')
ISSUER = f'https://cognito-idp.{REGION}.amazonaws.com/{USER_POOL_ID}'

table = boto3.resource('dynamodb').Table(os.environ.get('TABLE_NAME', 'servicedesk'))
cognito = boto3.client('cognito-idp')
deserializer = TypeDeserializer()

ROLES = {'CUSTOMER', 'STAFF'}
JWT_RE = re.compile(r'[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+')
TICKET_ID_RE = re.compile(r'[a-f0-9]{32}')
SCOPE_RE = re.compile(r'STAFF|COMPANY#[A-Za-z0-9_-]{1,64}')
MAX_TOKEN_CHARS = 4096
# API Gateway closes a WebSocket after 2 hours; TTL is a safety net when $disconnect is missed.
CONNECTION_TTL_SECONDS = 2 * 3600 + 300
# Change kinds, lowest to highest priority when several changes of one ticket share a batch.
KIND_PRIORITY = {'comment': 0, 'status': 1, 'created': 2}

_mgmt = None


class Deny(Exception):
    """Authorization refused; the reason code is safe to log."""


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds')


def mgmt():
    """API Gateway Management API client for PostToConnection, created on first use."""
    global _mgmt
    if _mgmt is None:
        _mgmt = boto3.client('apigatewaymanagementapi', endpoint_url=WS_ENDPOINT,
                             config=Config(connect_timeout=2, read_timeout=3, retries={'max_attempts': 2}))
    return _mgmt


# --- $connect authorizer ------------------------------------------------------

def _unverified_claims(token):
    """Decode the JWT payload WITHOUT trusting it: only a cheap pre-filter before Cognito verifies."""
    payload = token.split('.')[1]
    return json.loads(base64.urlsafe_b64decode(payload + '=' * (-len(payload) % 4)))


def _policy(principal, effect, resource, context=None):
    out = {'principalId': principal,
           'policyDocument': {'Version': '2012-10-17', 'Statement': [
               {'Action': 'execute-api:Invoke', 'Effect': effect, 'Resource': resource}]}}
    if context:
        out['context'] = context
    return out


def authorize(event):
    resource = event.get('methodArn', '')
    try:
        token = (event.get('queryStringParameters') or {}).get('token') or ''
        if len(token) > MAX_TOKEN_CHARS or not JWT_RE.fullmatch(token):
            raise Deny('format')
        claims = _unverified_claims(token)
        if (claims.get('iss') != ISSUER or claims.get('client_id') != CLIENT_ID
                or claims.get('token_use') != 'access' or claims.get('exp', 0) <= time.time()):
            raise Deny('claims')
        # Cognito verifies signature, expiry and revocation. GetUser accepts tokens of any pool
        # in the Region, which is why the issuer/client checks above are mandatory.
        user = cognito.get_user(AccessToken=token)
        sub = next((a['Value'] for a in user.get('UserAttributes', []) if a['Name'] == 'sub'), None)
        if not sub or sub != claims.get('sub'):
            raise Deny('subject')
        profile = table.get_item(Key={'pk': 'USER#' + sub, 'sk': 'PROFILE'}).get('Item')
        if not profile or profile.get('role') not in ROLES:
            raise Deny('profile')
        scope = 'STAFF' if profile['role'] == 'STAFF' else 'COMPANY#' + profile['companyId']
        log.info(json.dumps({'event': 'ws.authorize', 'result': 'allow', 'role': profile['role']}))
        return _policy(sub, 'Allow', resource, {'sub': sub, 'role': profile['role'], 'scope': scope})
    except Deny as exc:
        reason = str(exc)
    except ClientError as exc:
        reason = 'cognito:' + exc.response.get('Error', {}).get('Code', 'Unknown')
    except (ValueError, KeyError, IndexError, TypeError):
        reason = 'malformed'
    # Never log the event, the token or exception text.
    log.info(json.dumps({'event': 'ws.authorize', 'result': 'deny', 'reason': reason}))
    return _policy('anonymous', 'Deny', resource)


# --- $connect / $disconnect -----------------------------------------------------

def _authorized_scope(context):
    scope = (context.get('authorizer') or {}).get('scope') or ''
    return scope if SCOPE_RE.fullmatch(scope) else None


def connect(context):
    scope = _authorized_scope(context)
    if not scope:
        return {'statusCode': 403}
    auth = context['authorizer']
    connection_id = context['connectionId']
    table.put_item(Item={'pk': 'WSCONN#' + scope, 'sk': 'CONN#' + connection_id,
                         'connectionId': connection_id, 'sub': auth.get('sub', ''), 'role': auth.get('role', ''),
                         'connectedAt': now_iso(), 'expiresAt': int(time.time()) + CONNECTION_TTL_SECONDS})
    log.info(json.dumps({'event': 'ws.connect', 'role': auth.get('role')}))
    return {'statusCode': 200}


def disconnect(context):
    scope = _authorized_scope(context)
    if scope:
        table.delete_item(Key={'pk': 'WSCONN#' + scope, 'sk': 'CONN#' + context['connectionId']})
    # Without authorizer context, TTL and GoneException handling in the notifier clean up.
    log.info(json.dumps({'event': 'ws.disconnect', 'hadScope': bool(scope)}))
    return {'statusCode': 200}


def ws_handler(event, context):
    if event.get('type') == 'REQUEST':
        return authorize(event)
    request = event.get('requestContext') or {}
    if request.get('eventType') == 'CONNECT':
        return connect(request)
    if request.get('eventType') == 'DISCONNECT':
        return disconnect(request)
    return {'statusCode': 400}


# --- Stream notifier --------------------------------------------------------------

def _changes(records):
    """Collapse stream INSERTs into {ticketId: (companyId, kind)}, keeping the highest-priority kind."""
    changes = {}
    for record in records:
        if record.get('eventName') != 'INSERT':
            continue
        image = {k: deserializer.deserialize(v) for k, v in record['dynamodb'].get('NewImage', {}).items()}
        ticket_id = str(image.get('pk', '')).removeprefix('TICKET#')
        if not TICKET_ID_RE.fullmatch(ticket_id):
            continue
        sk = str(image.get('sk', ''))
        if sk == 'META':
            kind = 'created'
        elif sk.startswith('EVENT#'):
            kind = 'status' if image.get('type') == 'STATUS' else 'comment'
        else:
            continue
        previous = changes.get(ticket_id)
        if not previous or KIND_PRIORITY[kind] > KIND_PRIORITY[previous[1]]:
            changes[ticket_id] = (image.get('companyId'), kind)
    return changes


def live_connections(scope):
    options = {'KeyConditionExpression': Key('pk').eq('WSCONN#' + scope),
               'FilterExpression': Attr('expiresAt').gt(int(time.time()))}
    while True:
        page = table.query(**options)
        yield from page['Items']
        if 'LastEvaluatedKey' not in page:
            return
        options['ExclusiveStartKey'] = page['LastEvaluatedKey']


def notify_handler(event, context):
    sent = gone = failed = 0
    changes = _changes(event.get('Records', []))
    for ticket_id, (company_id, kind) in changes.items():
        data = json.dumps({'type': 'ticket.changed', 'ticketId': ticket_id, 'kind': kind}).encode()
        scopes = ['STAFF'] + (['COMPANY#' + company_id] if company_id else [])
        for scope in scopes:
            for conn in live_connections(scope):
                try:
                    mgmt().post_to_connection(ConnectionId=conn['connectionId'], Data=data)
                    sent += 1
                except ClientError as exc:
                    if exc.response.get('Error', {}).get('Code') == 'GoneException':
                        table.delete_item(Key={'pk': conn['pk'], 'sk': conn['sk']})
                        gone += 1
                    else:
                        # One bad connection must not make the whole batch retry.
                        failed += 1
    log.info(json.dumps({'event': 'ws.notify', 'tickets': len(changes), 'sent': sent, 'gone': gone,
                         'failed': failed}))
    return {'tickets': len(changes), 'sent': sent, 'gone': gone, 'failed': failed}
