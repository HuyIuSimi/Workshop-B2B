import {token} from './auth';

/**
 * Single shared WebSocket for realtime "ticket changed" hints.
 * Frames carry only {type, ticketId, kind}; components re-read data through the
 * authenticated REST API, so this channel never decides what a user may see.
 */
export type ChangeKind = 'created' | 'comment' | 'status';
export type RealtimeEvent =
  | {type: 'ticket.changed'; ticketId: string; kind: ChangeKind}
  /** Emitted after a reconnect: anything may have changed while offline. */
  | {type: 'resync'};
export type RealtimeStatus = 'off' | 'connecting' | 'live' | 'reconnecting';

const wsUrl = import.meta.env.VITE_WS_URL?.trim() || '';
export const realtimeEnabled = Boolean(wsUrl);

const TICKET_ID = /^[a-f0-9]{32}$/;
const KINDS = new Set<string>(['created', 'comment', 'status']);
const MAX_BACKOFF_MS = 30000;
// Access tokens live 60 minutes; reconnect earlier so the server-side session follows the refreshed token.
const TOKEN_REFRESH_MS = 50 * 60 * 1000;
const PLANNED_CLOSE = 4000;

const listeners = new Set<(event: RealtimeEvent) => void>();
const statusListeners = new Set<(status: RealtimeStatus) => void>();
let socket: WebSocket | null = null;
let status: RealtimeStatus = 'off';
let running = false;
let attempt = 0;
let connectedBefore = false;
let retryTimer: ReturnType<typeof setTimeout> | undefined;
let refreshTimer: ReturnType<typeof setTimeout> | undefined;

function setStatus(next: RealtimeStatus) {
  status = next;
  statusListeners.forEach(listener => listener(next));
}

function emit(event: RealtimeEvent) {
  listeners.forEach(listener => listener(event));
}

function parse(raw: unknown): RealtimeEvent | null {
  if (typeof raw !== 'string' || raw.length > 1000) return null;
  try {
    const data = JSON.parse(raw);
    if (data?.type === 'ticket.changed' && TICKET_ID.test(data.ticketId) && KINDS.has(data.kind)) {
      return {type: 'ticket.changed', ticketId: data.ticketId, kind: data.kind};
    }
  } catch {
    // Ignore malformed frames.
  }
  return null;
}

function scheduleReconnect(immediate = false) {
  if (!running) return;
  setStatus('reconnecting');
  const base = Math.min(MAX_BACKOFF_MS, 1000 * 2 ** attempt);
  const delay = immediate ? 0 : base / 2 + Math.random() * (base / 2);
  attempt += 1;
  retryTimer = setTimeout(() => void open(), delay);
}

async function open() {
  if (!running || socket) return;
  if (!connectedBefore) setStatus('connecting');
  let jwt: string;
  try {
    jwt = await token();
  } catch {
    scheduleReconnect();
    return;
  }
  if (!running) return;
  const ws = new WebSocket(wsUrl + '?token=' + encodeURIComponent(jwt));
  socket = ws;
  ws.onopen = () => {
    attempt = 0;
    setStatus('live');
    if (connectedBefore) emit({type: 'resync'});
    connectedBefore = true;
    refreshTimer = setTimeout(() => ws.close(PLANNED_CLOSE, 'token refresh'), TOKEN_REFRESH_MS);
  };
  ws.onmessage = message => {
    const event = parse(message.data);
    if (event) emit(event);
  };
  ws.onclose = closed => {
    clearTimeout(refreshTimer);
    if (socket === ws) socket = null;
    scheduleReconnect(closed.code === PLANNED_CLOSE);
  };
}

/** Open the shared connection (idempotent). No-op when VITE_WS_URL is not configured. */
export function startRealtime() {
  if (!realtimeEnabled || running) return;
  running = true;
  attempt = 0;
  connectedBefore = false;
  void open();
}

export function stopRealtime() {
  running = false;
  clearTimeout(retryTimer);
  clearTimeout(refreshTimer);
  const ws = socket;
  socket = null;
  ws?.close(1000, 'signed out');
  setStatus('off');
}

export function subscribe(listener: (event: RealtimeEvent) => void) {
  listeners.add(listener);
  return () => void listeners.delete(listener);
}

export function subscribeStatus(listener: (status: RealtimeStatus) => void) {
  statusListeners.add(listener);
  listener(status);
  return () => void statusListeners.delete(listener);
}
