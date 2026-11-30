import React, {useEffect, useRef, useState} from 'react';
import {Loader2, Send, X} from 'lucide-react';
import {api} from '../auth';
import {DESCRIPTION_MAX, TITLE_MAX, categories} from '../constants';
import {useAction} from '../hooks/useAction';
import type {Ticket} from '../types';
import {ErrorBox} from './common';

type Props = {
  onClose: () => void;
  onCreated: (ticket: Ticket) => void;
};

export function CreateTicket({onClose, onCreated}: Props) {
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [category, setCategory] = useState('NETWORK');
  const [error, setError] = useState('');
  const [busy, run] = useAction(setError);
  // Reuse the same Idempotency-Key while the payload is unchanged so retries never duplicate a ticket.
  const attempt = useRef<{payload: string; key: string} | null>(null);
  const titleInput = useRef<HTMLInputElement>(null);
  // Plays the short exit transition before the parent unmounts the dialog.
  const [closing, setClosing] = useState(false);

  useEffect(() => {
    titleInput.current?.focus();
  }, []);

  function close() {
    if (busy || closing) return;
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return onClose();
    setClosing(true);
    window.setTimeout(onClose, 160);
  }

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === 'Escape' && close();
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  });

  function idempotencyKey(body: object) {
    const payload = JSON.stringify(body);
    if (attempt.current?.payload !== payload) attempt.current = {payload, key: crypto.randomUUID()};
    return attempt.current.key;
  }

  function submit(event: React.FormEvent) {
    event.preventDefault();
    if (busy) return;
    const body = {title, description, category};
    const key = idempotencyKey(body);
    void run(async () => onCreated(await api<Ticket>('/tickets', 'POST', body, key)));
  }

  return (
    <div className={'modal-overlay' + (closing ? ' closing' : '')}>
      <section className="modal" role="dialog" aria-modal="true" aria-labelledby="create-title">
        <div className="modal-heading">
          <div>
            <span className="eyebrow">YÊU CẦU MỚI</span>
            <h2 id="create-title">Bạn cần hỗ trợ gì?</h2>
          </div>
          <button className="icon-button" aria-label="Đóng" disabled={busy} onClick={close}><X /></button>
        </div>
        <p>Mô tả vấn đề để đội ngũ kỹ thuật có thể hỗ trợ bạn nhanh hơn.</p>
        <ErrorBox text={error} />
        <form onSubmit={submit}>
          <label>
            Tiêu đề
            <input
              ref={titleInput}
              value={title}
              onChange={e => setTitle(e.target.value)}
              maxLength={TITLE_MAX}
              required
              placeholder="Ví dụ: Máy in tầng 2 không kết nối"
              disabled={busy}
            />
          </label>
          <label>
            Danh mục
            <select value={category} onChange={e => setCategory(e.target.value)} disabled={busy}>
              {Object.entries(categories).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
            </select>
          </label>
          <label>
            Mô tả
            <textarea
              value={description}
              onChange={e => setDescription(e.target.value)}
              maxLength={DESCRIPTION_MAX}
              rows={5}
              required
              placeholder="Vấn đề xảy ra khi nào? Bạn đã thử cách nào?"
              disabled={busy}
            />
            <small>{description.length}/{DESCRIPTION_MAX} ký tự · Không nhập mật khẩu hoặc thông tin nhạy cảm.</small>
          </label>
          <div className="modal-actions">
            <button type="button" className="ghost" disabled={busy} onClick={close}>Hủy</button>
            <button className="primary" disabled={busy}>
              {busy ? <Loader2 className="spin" size={18} /> : <Send size={18} />}
              Gửi yêu cầu
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}
