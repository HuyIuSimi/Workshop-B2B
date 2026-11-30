import {type CSSProperties, useEffect, useRef, useState} from 'react';
import {ChevronRight, Headphones, Plus, RefreshCw, Search, ShieldCheck, Ticket as TicketIcon} from 'lucide-react';
import {api} from '../auth';
import {PAGE_SIZE, categories, errorMessage, formatDate, isStaff, statuses, ticketCode} from '../constants';
import type {Profile, Ticket, TicketPage} from '../types';
import {Badge, ErrorBox, Skeleton} from './common';
import {useRealtime} from '../hooks/useRealtime';

type Props = {
  onOpen: (ticketId: string) => void;
  onCreate: () => void;
  profile: Profile;
};

const FILTERS: [string, string][] = [['', 'Tất cả'], ...Object.entries(statuses)];

function matches(ticket: Ticket, search: string) {
  return `${ticket.title} ${ticket.companyName} ${ticket.ticketId}`.toLowerCase().includes(search.toLowerCase());
}

const dayFormat = new Intl.DateTimeFormat('vi-VN', {day: '2-digit', month: '2-digit', year: 'numeric'});
const timeFormat = new Intl.DateTimeFormat('vi-VN', {hour: '2-digit', minute: '2-digit'});

/** Date on top, time underneath: easier to scan down a column than one long mixed string. */
function CreatedAt({value}: {value: string}) {
  const date = new Date(value);
  return (
    <time dateTime={value} title={formatDate(value)}>
      <span>{dayFormat.format(date)}</span>
      <small>{timeFormat.format(date)}</small>
    </time>
  );
}

type RowProps = {ticket: Ticket; index: number; staff: boolean; onOpen: (ticketId: string) => void};

function TicketRow({ticket, index, staff, onOpen}: RowProps) {
  // `--i` drives a small entry stagger, capped so long pages never wait.
  const style = {'--i': Math.min(index % Number(PAGE_SIZE), 8)} as CSSProperties;
  return (
    <button className="ticket-row" style={style} onClick={() => onOpen(ticket.ticketId)}>
      <div className="ticket-subject">
        <span className="ticket-symbol"><TicketIcon size={19} /></span>
        <div>
          <span className="ticket-code">{ticketCode(ticket.ticketId)} · {categories[ticket.category]}</span>
          <strong title={ticket.title}>{ticket.title}</strong>
          {/* Customers only ever see their own company, so show who opened it instead. */}
          <small>{staff ? ticket.companyName : ticket.createdByName && 'Tạo bởi ' + ticket.createdByName}</small>
        </div>
      </div>
      <Badge status={ticket.status} />
      <CreatedAt value={ticket.createdAt} />
      <ChevronRight size={18} />
    </button>
  );
}

function SkeletonRow() {
  return (
    <div className="ticket-row skeleton-row" aria-hidden="true">
      <div className="ticket-subject">
        <Skeleton width="40px" height="40px" />
        <div className="skeleton-lines">
          <Skeleton width="38%" height="10px" />
          <Skeleton width="72%" height="14px" />
          <Skeleton width="30%" height="10px" />
        </div>
      </div>
      <Skeleton width="96px" height="26px" />
      <Skeleton width="110px" height="10px" />
      <span />
    </div>
  );
}

function EmptyState({search, filter, hasMore, onCreate}: {search: string; filter: string; hasMore: boolean; onCreate: () => void}) {
  const heading = search
    ? 'Không tìm thấy trong các mục đã tải'
    : filter
      ? 'Chưa có yêu cầu phù hợp trong trang này'
      : 'Bắt đầu với yêu cầu đầu tiên';
  return (
    <div className="empty">
      <span className="empty-icon"><TicketIcon size={26} /></span>
      <h3>{heading}</h3>
      <p>{hasMore ? 'Bấm tải thêm để tiếp tục kiểm tra danh sách.' : 'Các yêu cầu của bạn sẽ xuất hiện ở đây.'}</p>
      {!filter && !search && (
        <button className="secondary" onClick={onCreate}><Plus size={17} />Tạo yêu cầu</button>
      )}
    </div>
  );
}

export function TicketList({onOpen, onCreate, profile}: Props) {
  const [items, setItems] = useState<Ticket[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [filter, setFilter] = useState('');
  const [search, setSearch] = useState('');
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState('');
  // Monotonic request id: responses from superseded requests are ignored.
  const sequence = useRef(0);
  const staff = isStaff(profile);

  async function load(more = false) {
    const id = ++sequence.current;
    const isCurrent = () => id === sequence.current;
    setBusy(true);
    setError('');
    try {
      const query = new URLSearchParams({limit: PAGE_SIZE});
      if (filter) query.set('status', filter);
      if (more && cursor) query.set('cursor', cursor);
      const data = await api<TicketPage>('/tickets?' + query);
      if (isCurrent()) {
        setItems(old => (more ? [...old, ...data.items] : data.items));
        setCursor(data.cursor);
      }
    } catch (e) {
      if (isCurrent()) setError(errorMessage(e));
    } finally {
      if (isCurrent()) setBusy(false);
    }
  }

  useEffect(() => {
    setItems([]);
    setCursor(null);
    void load();
    return () => {
      sequence.current++;
    };
  }, [filter]);

  // New tickets and status changes alter the list; comments do not.
  useRealtime(
    event => event.type === 'resync' || (event.type === 'ticket.changed' && event.kind !== 'comment'),
    () => void load(),
  );

  const visible = items.filter(ticket => matches(ticket, search));

  return (
    <>
      <div className="page-heading">
        <div>
          <span className="eyebrow">SERVICE WORKSPACE</span>
          <h1>Yêu cầu hỗ trợ<span className="heading-dot">.</span></h1>
          <p>
            {staff
              ? 'Tiếp nhận, phối hợp và xử lý yêu cầu từ khách hàng.'
              : 'Theo dõi từng yêu cầu. Giữ mọi công việc liền mạch.'}
          </p>
        </div>
        <button className="primary" onClick={onCreate}><Plus size={19} />Tạo yêu cầu</button>
      </div>

      <div className="intro-banner">
        <span className="banner-icon"><Headphones size={29} /></span>
        <div>
          <h2>Một nơi cho mọi vấn đề IT</h2>
          <p>Mạng, máy tính hay phần mềm — đội ngũ hỗ trợ sẵn sàng tiếp nhận.</p>
        </div>
        <div className="banner-decoration"><span /><span /><span /></div>
      </div>

      <section className="ticket-panel">
        {busy && items.length > 0 && <div className="panel-progress" aria-hidden="true" />}
        <div className="panel-toolbar">
          <div className="tabs" aria-label="Lọc trạng thái">
            {FILTERS.map(([value, label]) => (
              <button key={value} className={filter === value ? 'selected' : ''} aria-pressed={filter === value} onClick={() => setFilter(value)}>
                {label}
              </button>
            ))}
          </div>
          <button className="icon-button refresh" aria-label="Tải lại danh sách" disabled={busy} onClick={() => load()}>
            <RefreshCw size={18} className={busy ? 'spin' : ''} />
          </button>
        </div>

        <div className="search-row">
          <div className="search">
            <Search size={18} />
            <input
              aria-label="Tìm trong danh sách đã tải"
              placeholder="Tìm trong danh sách đã tải…"
              value={search}
              onChange={e => setSearch(e.target.value)}
            />
          </div>
          <small>{items.length} yêu cầu đã tải</small>
        </div>
        <ErrorBox text={error} />

        <div className="ticket-table">
          <div className="table-head">
            <span>YÊU CẦU</span><span>TRẠNG THÁI</span><span>NGÀY TẠO</span><span />
          </div>
          {visible.map((ticket, index) => <TicketRow key={ticket.ticketId} ticket={ticket} index={index} staff={staff} onOpen={onOpen} />)}
          {busy && !items.length && Array.from({length: 4}, (_, i) => <SkeletonRow key={i} />)}
        </div>

        {!busy && !visible.length && !error && (
          <EmptyState search={search} filter={filter} hasMore={Boolean(cursor)} onCreate={onCreate} />
        )}
        {busy && <span className="sr-only" role="status">Đang tải yêu cầu…</span>}

        <div className="panel-bottom">
          <small>Yêu cầu mới nhất hiển thị trước</small>
          {cursor && <button className="secondary" disabled={busy} onClick={() => load(true)}>Tải thêm</button>}
        </div>
      </section>

      <div className="assurance">
        <ShieldCheck size={18} />
        <span>
          {staff
            ? 'Bạn đang sử dụng quyền nhân viên hỗ trợ.'
            : 'Chỉ thành viên công ty bạn và đội ngũ hỗ trợ được truy cập yêu cầu.'}
        </span>
      </div>
    </>
  );
}
