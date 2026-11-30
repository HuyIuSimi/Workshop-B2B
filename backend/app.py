"""ServiceDesk HTTP API. Authoritative identity comes from verified JWT + profile.

Deployed as a single file: scripts/deploy.py zips only this module into the Lambda.
"""
import hashlib
import json
import logging
import os
import re
import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import boto3
from boto3.dynamodb.conditions import Key, Attr
from boto3.dynamodb.types import TypeSerializer
from botocore.exceptions import ClientError

log = logging.getLogger()
log.setLevel(logging.INFO)
db = boto3.resource('dynamodb')
table = db.Table(os.environ.get('TABLE_NAME', 'servicedesk'))
client = boto3.client('dynamodb')
serializer = TypeSerializer()

# --- Domain constants -------------------------------------------------------

CATEGORIES = {'NETWORK', 'COMPUTER', 'PRINTER', 'SOFTWARE', 'OTHER'}
STATUSES = {'NEW', 'IN_PROGRESS', 'RESOLVED'}
STATUS_FLOW = {'NEW': 'IN_PROGRESS', 'IN_PROGRESS': 'RESOLVED'}  # allowed next status
ROLES = {'CUSTOMER', 'STAFF'}

# Storage/index attributes that are never returned to clients.
HIDDEN_FIELDS = {'pk', 'sk', 'companyPk', 'staffPk', 'listSk', 'expiresAt', 'payloadHash'}

TICKET_ID_RE = re.compile(r'[a-f0-9]{32}')
IDEMPOTENCY_KEY_RE = re.compile(r'[A-Za-z0-9-]{16,80}')

MAX_BODY_BYTES = 12000
IDEMPOTENCY_TTL_SECONDS = 7 * 86400

DEFAULT_PAGE_LIMIT = 20
MAX_PAGE_LIMIT = 50
EVENT_PAGE_LIMIT = 50
MAX_FILTER_ROUNDS = 5  # caps read cost and latency of one filtered list request

NOT_FOUND = 'Không tìm thấy yêu cầu.'
STALE_VERSION = 'Dữ liệu đã thay đổi. Hãy tải lại yêu cầu.'
BAD_CURSOR = 'Con trỏ phân trang không hợp lệ.'


class Problem(Exception):
    """An expected client-facing error carrying an HTTP status and message."""

    def __init__(self, status, message):
        self.status, self.message = status, message


# --- Helpers ----------------------------------------------------------------

def pack(item):
    return {k: serializer.serialize(v) for k, v in item.items()}


def now():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds')


def read(pk, sk):
    return table.get_item(Key={'pk': pk, 'sk': sk}, ConsistentRead=True).get('Item')


def public(item):
    return {k: v for k, v in item.items() if k not in HIDDEN_FIELDS}


def text(body, field, maximum, minimum=1):
    value = body.get(field)
    if not isinstance(value, str) or not minimum <= len(value.strip()) <= maximum:
        raise Problem(400, f'{field}: yêu cầu {minimum}–{maximum} ký tự.')
    return value.strip()


def put_tx(item, **kwargs):
    return {'Put': {'TableName': table.name, 'Item': pack(item), **kwargs}}


def is_tx_cancelled(exc):
    return exc.response['Error']['Code'] == 'TransactionCanceledException'


def json_default(value):
    return int(value) if isinstance(value, Decimal) else str(value)


# --- Identity and access ----------------------------------------------------

def identity(event):
    claims = event.get('requestContext', {}).get('authorizer', {}).get('jwt', {}).get('claims', {})
    sub = claims.get('sub')
    if not sub:
        raise Problem(401, 'Bạn cần đăng nhập.')
    profile = read('USER#' + sub, 'PROFILE')
    if not profile or profile.get('role') not in ROLES:
        raise Problem(403, 'Tài khoản chưa được cấp quyền.')
    return profile


def ticket_for(user, ticket_id):
    if not TICKET_ID_RE.fullmatch(ticket_id):
        raise Problem(404, NOT_FOUND)
    item = read('TICKET#' + ticket_id, 'META')
    if not item or (user['role'] != 'STAFF' and item['companyId'] != user['companyId']):
        raise Problem(404, NOT_FOUND)
    return item


# --- Tickets ----------------------------------------------------------------

def _build_ticket_item(user, ticket_id, timestamp, title, description, category):
    return {'pk': 'TICKET#' + ticket_id, 'sk': 'META', 'ticketId': ticket_id,
            'title': title, 'description': description, 'category': category,
            'status': 'NEW', 'version': 1, 'companyId': user['companyId'],
            'companyName': user['companyName'], 'createdBy': user['sub'],
            'createdByName': user['name'], 'createdAt': timestamp, 'updatedAt': timestamp,
            'companyPk': 'COMPANY#' + user['companyId'], 'staffPk': 'ALL',
            'listSk': timestamp + '#' + ticket_id}


def _replay_idempotent(user, idpk, idsk, digest):
    """Return the ticket already created with this idempotency key, or None."""
    old = read(idpk, idsk)
    if not old:
        return None
    if old['payloadHash'] != digest:
        raise Problem(409, 'Mã gửi này đã được dùng cho nội dung khác.')
    return public(ticket_for(user, old['ticketId']))


def create_ticket(user, body, headers):
    title, description = text(body, 'title', 160), text(body, 'description', 4000)
    category = body.get('category')
    if category not in CATEGORIES:
        raise Problem(400, 'Danh mục không hợp lệ.')
    token = headers.get('idempotency-key', '')
    if not IDEMPOTENCY_KEY_RE.fullmatch(token):
        raise Problem(400, 'Thiếu Idempotency-Key hợp lệ.')
    digest = hashlib.sha256(json.dumps([title, description, category], ensure_ascii=False).encode()).hexdigest()
    idpk, idsk = 'USER#' + user['sub'], 'IDEMP#' + token

    previous = _replay_idempotent(user, idpk, idsk, digest)
    if previous:
        return 200, previous
    ticket_id, timestamp = uuid.uuid4().hex, now()
    item = _build_ticket_item(user, ticket_id, timestamp, title, description, category)
    marker = {'pk': idpk, 'sk': idsk, 'ticketId': ticket_id, 'payloadHash': digest,
              'expiresAt': int(time.time()) + IDEMPOTENCY_TTL_SECONDS}
    try:
        client.transact_write_items(TransactItems=[
            put_tx(item, ConditionExpression='attribute_not_exists(pk)'),
            put_tx(marker, ConditionExpression='attribute_not_exists(pk)')])
    except ClientError as exc:
        if not is_tx_cancelled(exc):
            raise
        # A concurrent request with the same key may have won the race.
        previous = _replay_idempotent(user, idpk, idsk, digest)
        if previous:
            return 200, previous
        raise Problem(409, 'Yêu cầu đang được xử lý. Vui lòng thử lại.') from exc
    return 201, public(item)


def _page_limit(query):
    try:
        limit = int(query.get('limit', str(DEFAULT_PAGE_LIMIT)))
    except ValueError:
        raise Problem(400, 'limit phải là số nguyên.')
    if not 1 <= limit <= MAX_PAGE_LIMIT:
        raise Problem(400, f'limit phải từ 1 đến {MAX_PAGE_LIMIT}.')
    return limit


def list_tickets(user, query):
    limit = _page_limit(query)
    staff = user['role'] == 'STAFF'
    attr, scope = ('staffPk', 'ALL') if staff else ('companyPk', 'COMPANY#' + user['companyId'])
    options = {'IndexName': 'StaffIndex' if staff else 'CompanyIndex',
               'KeyConditionExpression': Key(attr).eq(scope), 'Limit': limit, 'ScanIndexForward': False}

    status_filter = query.get('status')
    if status_filter:
        if status_filter not in STATUSES:
            raise Problem(400, 'Trạng thái không hợp lệ.')
        options['FilterExpression'] = Attr('status').eq(status_filter)

    cursor = query.get('cursor')
    if cursor:
        # Cursor encodes only a sort key. Scope is always rebuilt from server-side identity.
        if len(cursor) > 100 or '#' not in cursor:
            raise Problem(400, BAD_CURSOR)
        tid = cursor.rsplit('#', 1)[-1]
        if not TICKET_ID_RE.fullmatch(tid):
            raise Problem(400, BAD_CURSOR)
        options['ExclusiveStartKey'] = {'pk': 'TICKET#' + tid, 'sk': 'META', attr: scope, 'listSk': cursor}

    # DynamoDB applies Limit before FilterExpression, so a filtered page can come back short
    # while more matches exist. Keep reading (bounded) until the page is full or the index ends.
    items, last_key = [], None
    for _ in range(MAX_FILTER_ROUNDS if status_filter else 1):
        result = table.query(**options)
        items.extend(result['Items'])
        last_key = result.get('LastEvaluatedKey')
        if len(items) >= limit or not last_key:
            break
        options['ExclusiveStartKey'] = last_key

    if len(items) > limit:
        items = items[:limit]
        next_cursor = items[-1]['listSk']
    else:
        next_cursor = last_key.get('listSk') if last_key else None
    return {'items': [public(x) for x in items], 'cursor': next_cursor}


def detail(user, ticket_id, query):
    item = ticket_for(user, ticket_id)
    options = {'KeyConditionExpression': Key('pk').eq(item['pk']) & Key('sk').begins_with('EVENT#'),
               'Limit': EVENT_PAGE_LIMIT, 'ScanIndexForward': False, 'ConsistentRead': True}
    cursor = query.get('cursor')
    if cursor:
        if not cursor.startswith('EVENT#') or len(cursor) > 120:
            raise Problem(400, 'Con trỏ không hợp lệ.')
        options['ExclusiveStartKey'] = {'pk': item['pk'], 'sk': cursor}
    result = table.query(**options)
    return {'ticket': public(item), 'events': [public(x) for x in result['Items']],
            'cursor': result.get('LastEvaluatedKey', {}).get('sk')}


# --- Ticket events (comments and status changes) ----------------------------

def _new_event(user, item, event_type):
    timestamp = now()
    # companyId lets the realtime notifier (DynamoDB Streams) route the change to the owning company.
    return {'pk': item['pk'], 'sk': 'EVENT#' + timestamp + '#' + uuid.uuid4().hex,
            'companyId': item['companyId'],
            'createdAt': timestamp, 'authorName': user['name'], 'authorId': user['sub'],
            'authorRole': user['role'], 'type': event_type}


def add_comment(user, ticket_id, body):
    item = ticket_for(user, ticket_id)
    entry = _new_event(user, item, 'COMMENT')
    entry['message'] = text(body, 'message', 2000)
    table.put_item(Item=entry)
    return public(entry)


def change_status(user, ticket_id, body):
    item = ticket_for(user, ticket_id)
    if user['role'] != 'STAFF':
        raise Problem(403, 'Chỉ nhân viên được cập nhật trạng thái.')
    target = body.get('status')
    if STATUS_FLOW.get(item['status']) != target:
        raise Problem(409, 'Chuyển trạng thái không hợp lệ.')
    if type(body.get('version')) is not int or body['version'] != item['version']:
        raise Problem(409, STALE_VERSION)

    entry = _new_event(user, item, 'STATUS')
    entry.update({'fromStatus': item['status'], 'toStatus': target})
    # Optimistic locking: the update only applies if nobody bumped the version meanwhile.
    update = {'Update': {'TableName': table.name, 'Key': pack({'pk': item['pk'], 'sk': 'META'}),
              'UpdateExpression': 'SET #s = :s, #v = :next, updatedAt = :t',
              'ConditionExpression': '#v = :old',
              'ExpressionAttributeNames': {'#s': 'status', '#v': 'version'},
              'ExpressionAttributeValues': pack({':s': target, ':next': int(item['version']) + 1,
                                                 ':old': body['version'], ':t': entry['createdAt']})}}
    try:
        client.transact_write_items(TransactItems=[update, put_tx(entry)])
    except ClientError as exc:
        if is_tx_cancelled(exc):
            raise Problem(409, STALE_VERSION) from exc
        raise
    return public(entry)


# --- Routing ----------------------------------------------------------------

def parse_request(event):
    """Validate the raw body and normalise the parts of the event that routes use."""
    raw = event.get('body') or '{}'
    if event.get('isBase64Encoded') or len(raw.encode()) > MAX_BODY_BYTES:
        raise Problem(400, 'Nội dung gửi không hợp lệ hoặc quá lớn.')
    try:
        body = json.loads(raw)
    except (ValueError, TypeError):
        raise Problem(400, 'JSON không hợp lệ.')
    if not isinstance(body, dict):
        raise Problem(400, 'Body phải là JSON object.')
    return {'body': body,
            'query': event.get('queryStringParameters') or {},
            'ticket_id': (event.get('pathParameters') or {}).get('ticketId', ''),
            'headers': {k.lower(): v for k, v in (event.get('headers') or {}).items()}}


# Each route returns (status, data).
ROUTES = {
    'GET /me': lambda user, req: (200, public(user)),
    'POST /tickets': lambda user, req: create_ticket(user, req['body'], req['headers']),
    'GET /tickets': lambda user, req: (200, list_tickets(user, req['query'])),
    'GET /tickets/{ticketId}': lambda user, req: (200, detail(user, req['ticket_id'], req['query'])),
    'POST /tickets/{ticketId}/comments':
        lambda user, req: (201, add_comment(user, req['ticket_id'], req['body'])),
    'PATCH /tickets/{ticketId}/status':
        lambda user, req: (200, change_status(user, req['ticket_id'], req['body'])),
}


def handler(event, context):
    started = time.monotonic()
    request_id = event.get('requestContext', {}).get('requestId')
    route = event.get('routeKey', 'unknown')
    status = 500
    try:
        # Authenticate first so 401/403 take precedence over body validation errors.
        user = identity(event)
        req = parse_request(event)
        action = ROUTES.get(route)
        if action is None:
            raise Problem(404, 'Không tìm thấy API.')
        status, data = action(user, req)
    except Problem as exc:
        status, data = exc.status, {'message': exc.message}
    except ClientError as exc:
        code = exc.response.get('Error', {}).get('Code', 'Unknown')
        log.error(json.dumps({'requestId': request_id, 'awsErrorCode': code}))
        status, data = 503, {'message': 'Dịch vụ tạm thời chưa sẵn sàng. Vui lòng thử lại.'}
    except Exception as exc:
        # Do not log request bodies or exception text that could contain user input.
        log.error(json.dumps({'requestId': request_id, 'errorType': type(exc).__name__}))
        status, data = 500, {'message': 'Có lỗi xử lý. Vui lòng thử lại.'}
    log.info(json.dumps({'requestId': request_id, 'route': route,
                         'status': status, 'latencyMs': round((time.monotonic() - started) * 1000)}))
    return {'statusCode': status,
            'headers': {'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store'},
            'body': json.dumps(data, ensure_ascii=False, default=json_default)}
