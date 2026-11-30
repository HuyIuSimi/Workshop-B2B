import React, {useEffect, useState} from 'react';
import {ArrowLeft, Check, CheckCircle2, Clock3, Loader2, RefreshCw, Send, ShieldCheck} from 'lucide-react';
import {api} from '../auth';
import {COMMENT_MAX, NEXT_STATUS, categories, formatDate, isStaff, statuses, ticketCode} from '../constants';
import {useAction} from '../hooks/useAction';
import {useRealtime} from '../hooks/useRealtime';
import type {Detail, Profile, Ticket} from '../types';
import {Badge, ErrorBox, Skeleton} from './common';
import {Timeline} from './Timeline';

type Props = {
  ticketId: string;
  profile: Profile;
  onBack: () => void;
  notify: (text: string) => void;
};

const STEPS = ['NEW', 'IN_PROGRESS', 'RESOLVED'];

/** Read-only progress of the ticket; each step keeps its text label and done steps get a check icon. */
function StatusSteps({status}: {status: string}) {
  const current = STEPS.indexOf(status);
  return (
    <ol className="status-steps" aria-label="Tiến độ xử lý">
      {STEPS.map((step, i) => {
        const done = i < current || (i === current && step === 'RESOLVED');
        return (
          <li key={step} className={done ? 'done' : i === current ? 'current' : ''} aria-current={i === current ? 'step' : undefined}>
            <span className="step-dot" aria-hidden="true">{done && <Check size={12} strokeWidth={3} />}</span>
            <span>{statuses[step]}</span>
          </li>
        );
      })}
    </ol>
  );
}

type InfoProps = {ticket: Ticket; canAdvance: boolean; busy: boolean; advancing: boolean; onAdvance: () => void};

function TicketInfo({ticket, canAdvance, busy, advancing, onAdvance}: InfoProps) {
  const isNew = ticket.status === 'NEW';
  const Icon = advancing ? Loader2 : isNew ? Clock3 : CheckCircle2;
  return (
    <section className="card info-card">
      <h2>Thông tin yêu cầu</h2>
      <StatusSteps status={ticket.status} />
      <dl>
        <div><dt>Danh mục</dt><dd>{categories[ticket.category]}</dd></div>
        <div><dt>Ngày tạo</dt><dd>{formatDate(ticket.createdAt)}</dd></div>
        <div><dt>Doanh nghiệp</dt><dd>{ticket.companyName}</dd></div>
      </dl>
      {canAdvance && (
        <button className="primary full" disabled={busy} onClick={onAdvance}>
          <Icon size={17} className={advancing ? 'spin' : ''} />{isNew ? 'Tiếp nhận xử lý' : 'Đánh dấu hoàn thành'}
        </button>
      )}
    </section>
  );
}

export function TicketDetail({ticketId, profile, onBack, notify}: Props) {
  const [data, setData] = useState<Detail | null>(null);
  const [comment, setComment] = useState('');
  const [error, setError] = useState('');
  // `loading` covers fetching the ticket; `busy` covers writes. Both report into one error box.
  const [loading, runLoad] = useAction(setError, true);
  const [busy, runWrite] = useAction(setError);
  // Which write is in flight, so only the control that was pressed shows a spinner.
  const [pending, setPending] = useState<'comment' | 'status' | null>(null);

  function load(more = false) {
    return runLoad(async () => {
      const cursor = more && data?.cursor ? '?cursor=' + encodeURIComponent(data.cursor) : '';
      const next = await api<Detail>('/tickets/' + ticketId + cursor);
      setData(old => (more && old ? {...next, events: [...old.events, ...next.events]} : next));
    });
  }

  useEffect(() => {
    void load();
  }, [ticketId]);

  // The other party commented or changed status: refetch (the reply being typed is kept).
  useRealtime(
    event => event.type === 'resync' || (event.type === 'ticket.changed' && event.ticketId === ticketId),
    () => void load(),
  );

  function send(event: React.FormEvent) {
    event.preventDefault();
    setPending('comment');
    void runWrite(async () => {
      await api('/tickets/' + ticketId + '/comments', 'POST', {message: comment});
      setComment('');
      await load();
      notify('Đã gửi phản hồi.');
    }).finally(() => setPending(null));
  }

  function advanceStatus() {
    if (!data) return;
    const {status, version} = data.ticket;
    setPending('status');
    void runWrite(async () => {
      await api('/tickets/' + ticketId + '/status', 'PATCH', {status: NEXT_STATUS[status], version});
      await load();
      notify('Đã cập nhật trạng thái.');
    }).finally(() => setPending(null));
  }

  const backLink = (
    <button className="back-link" onClick={onBack}><ArrowLeft size={17} />Tất cả yêu cầu</button>
  );

  if (!data) {
    return (
      <>
        {backLink}
        <ErrorBox text={error} />
        {loading ? (
          <div className="detail-skeleton" aria-hidden="true">
            <Skeleton width="120px" height="12px" />
            <Skeleton width="min(560px, 90%)" height="32px" />
            <Skeleton width="220px" height="12px" />
            <div className="detail-grid">
              <div className="card skeleton-lines"><Skeleton width="30%" height="14px" /><Skeleton height="12px" /><Skeleton height="12px" /><Skeleton width="65%" height="12px" /></div>
              <div className="card skeleton-lines"><Skeleton width="50%" height="14px" /><Skeleton height="12px" /><Skeleton width="70%" height="12px" /></div>
            </div>
          </div>
        ) : (
          <div className="empty"><button className="secondary" onClick={() => load()}><RefreshCw size={16} />Thử tải lại</button></div>
        )}
        {loading && <span className="sr-only" role="status">Đang tải yêu cầu…</span>}
      </>
    );
  }

  const {ticket} = data;
  return (
    <>
      {backLink}
      <ErrorBox text={error} />
      <div className="page-heading detail-heading">
        <div className="detail-meta">
          <span className="code-chip">{ticketCode(ticketId)}</span>
          <Badge status={ticket.status} />
        </div>
        <h1>{ticket.title}</h1>
        <p>{ticket.companyName} · Tạo bởi {ticket.createdByName}</p>
      </div>

      <div className="detail-grid">
        <section className="detail-main">
          <article className="card">
            <h2>Mô tả yêu cầu</h2>
            <p className="description">{ticket.description}</p>
          </article>
          <article className="card">
            <div className="card-title">
              <h2>Trao đổi & tiến độ</h2>
              <button className="icon-button" disabled={loading || busy} aria-label="Tải lại yêu cầu" onClick={() => load()}>
                <RefreshCw size={17} className={loading ? 'spin' : ''} />
              </button>
            </div>
            <form className="comment-form" onSubmit={send}>
              <label className="sr-only" htmlFor="reply">Nội dung phản hồi</label>
              <textarea
                id="reply"
                rows={3}
                placeholder="Viết phản hồi cho yêu cầu này…"
                value={comment}
                onChange={e => setComment(e.target.value)}
                maxLength={COMMENT_MAX}
                required
                disabled={busy}
              />
              <div className="comment-actions">
                <small>{comment.length}/{COMMENT_MAX}</small>
                <button className="primary" disabled={busy || !comment.trim()}>
                  {pending === 'comment' ? <Loader2 className="spin" size={16} /> : <Send size={16} />}
                  Gửi phản hồi
                </button>
              </div>
            </form>
            <Timeline events={data.events} hasMore={Boolean(data.cursor)} loading={loading} onLoadMore={() => load(true)} />
          </article>
        </section>

        <aside className="detail-aside">
          <TicketInfo
            ticket={ticket}
            canAdvance={isStaff(profile) && ticket.status !== 'RESOLVED'}
            busy={busy}
            advancing={pending === 'status'}
            onAdvance={advanceStatus}
          />
          <div className="detail-tip">
            <ShieldCheck size={21} />
            <p>Trao đổi trong yêu cầu giúp hai bên theo dõi thông tin và tiến độ rõ ràng.</p>
          </div>
        </aside>
      </div>
    </>
  );
}
