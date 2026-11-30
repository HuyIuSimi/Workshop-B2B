// Live realtime-push check: three WebSocket clients (customer-a, customer-b, support-agent).
// customer-a creates a ticket and support comments / changes status through REST; customer-a and
// support must receive "ticket.changed" frames, customer-b (another company) must receive none.
// Passwords come from .local/demo-accounts.json (seed.py --generate) or a private prompt.
import fs from 'node:fs';
import path from 'node:path';
import readline from 'node:readline';
import {Writable} from 'node:stream';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
import {CognitoUserPool, CognitoUser, AuthenticationDetails} from 'amazon-cognito-identity-js';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const out = JSON.parse(fs.readFileSync(path.join(root, '.local', 'deployment.json'), 'utf8')).outputs;
if (!out.WebSocketUrl) throw new Error('Stack has no WebSocketUrl output; deploy the realtime stack first.');
const accountsFile = path.join(root, '.local', 'demo-accounts.json');
const stored = fs.existsSync(accountsFile) ? JSON.parse(fs.readFileSync(accountsFile, 'utf8')) : {};
const pool = new CognitoUserPool({UserPoolId: out.UserPoolId, ClientId: out.UserPoolClientId});
const WAIT_MS = 15000;
let passed = 0;

function secret(prompt) {
  return new Promise(resolve => {
    const rl = readline.createInterface({input: process.stdin, output: new Writable({write: (_c, _e, cb) => cb()}), terminal: true});
    process.stdout.write(prompt);
    rl.question('', answer => { rl.close(); process.stdout.write('\n'); resolve(answer); });
  });
}

async function signin(username) {
  const password = stored[username] ?? await secret(`Password for ${username}: `);
  const user = new CognitoUser({Username: username, Pool: pool});
  return new Promise((resolve, reject) => user.authenticateUser(new AuthenticationDetails({Username: username, Password: password}), {
    onSuccess: session => resolve({access: session.getAccessToken().getJwtToken(), id: session.getIdToken().getJwtToken()}),
    onFailure: () => reject(new Error(`Sign-in failed for ${username}`)),
  }));
}

async function api(token, method, route, body, key) {
  const response = await fetch(out.ApiUrl + route, {method, headers: {'Content-Type': 'application/json', Authorization: 'Bearer ' + token,
    ...(key ? {'Idempotency-Key': key} : {})}, body: body === undefined ? undefined : JSON.stringify(body)});
  return {status: response.status, data: await response.json().catch(() => ({}))};
}

function check(name, fn) { fn(); passed += 1; console.log('PASS', name); }

/** Open a socket and collect frames; resolves once open, rejects on handshake failure. */
function listen(token) {
  const frames = [];
  const ws = new WebSocket(out.WebSocketUrl + '?token=' + encodeURIComponent(token));
  ws.addEventListener('message', event => frames.push(JSON.parse(event.data)));
  return new Promise((resolve, reject) => {
    ws.addEventListener('open', () => resolve({ws, frames}));
    ws.addEventListener('error', () => reject(new Error('handshake failed')));
  });
}

/** Resolve true if a socket with this token opens, false if the handshake is refused. */
function opens(url) {
  return new Promise(resolve => {
    const ws = new WebSocket(url);
    ws.addEventListener('open', () => { ws.close(); resolve(true); });
    ws.addEventListener('error', () => resolve(false));
  });
}

async function waitFor(frames, predicate) {
  const deadline = Date.now() + WAIT_MS;
  while (Date.now() < deadline) {
    if (frames.some(predicate)) return true;
    await new Promise(r => setTimeout(r, 200));
  }
  return false;
}

const a = await signin('customer-a'), b = await signin('customer-b'), staff = await signin('support-agent');
console.log('Testing realtime push:', out.WebSocketUrl.replace(/\?.*/, ''));

assert.equal(await opens(out.WebSocketUrl), false);
check('Anonymous socket refused', () => {});
assert.equal(await opens(out.WebSocketUrl + '?token=not-a-token'), false);
assert.equal(await opens(out.WebSocketUrl + '?token=' + encodeURIComponent(a.id)), false);
check('Garbage and ID tokens refused', () => {});

const [la, lb, ls] = await Promise.all([listen(a.access), listen(b.access), listen(staff.access)]);
check('Authenticated sockets open for both tenants and staff', () => {});

const created = await api(a.access, 'POST', '/tickets',
  {title: 'Realtime smoke ticket', description: 'Synthetic realtime check', category: 'OTHER'}, 'realtime-smoke-' + Date.now());
assert.equal(created.status, 201);
const id = created.data.ticketId;
const about = kind => frame => frame.type === 'ticket.changed' && frame.ticketId === id && frame.kind === kind;

assert.ok(await waitFor(ls.frames, about('created')), 'staff did not receive created');
check('Staff notified of new ticket', () => {});

assert.equal((await api(staff.access, 'POST', `/tickets/${id}/comments`, {message: 'Đã nhận, đang kiểm tra.'})).status, 201);
assert.ok(await waitFor(la.frames, about('comment')), 'customer did not receive staff comment');
check('Customer notified of staff reply', () => {});

const detail = await api(staff.access, 'GET', `/tickets/${id}`);
assert.equal((await api(staff.access, 'PATCH', `/tickets/${id}/status`, {status: 'IN_PROGRESS', version: detail.data.ticket.version})).status, 200);
assert.ok(await waitFor(la.frames, about('status')), 'customer did not receive status change');
check('Customer notified of status change', () => {});

for (const frame of [...la.frames, ...ls.frames]) {
  assert.deepEqual(Object.keys(frame).sort(), ['kind', 'ticketId', 'type']);
}
check('Frames carry only type, ticketId, kind', () => {});

await new Promise(r => setTimeout(r, 2000));
assert.equal(lb.frames.filter(f => f.ticketId === id).length, 0, 'other company received a frame');
check('Other company received nothing', () => {});

for (const l of [la, lb, ls]) l.ws.close();
console.log(`${passed} realtime checks passed.`);
