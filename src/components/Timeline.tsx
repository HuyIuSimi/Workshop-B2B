import {ArrowRight, Headphones, MessageSquare} from 'lucide-react';
import {formatDate} from '../constants';
import type {Entry} from '../types';
import {Badge} from './common';

function TimelineEntry({entry}: {entry: Entry}) {
  const staff = entry.authorRole === 'STAFF';
  const time = <time dateTime={entry.createdAt}>{formatDate(entry.createdAt)}</time>;

  if (entry.type === 'STATUS') {
    return (
      <div className="timeline-entry status-entry">
        <span className="event-icon status-event" aria-hidden="true"><ArrowRight size={15} /></span>
        <div>
          <p>
            <strong>{entry.authorName}</strong> chuyển trạng thái sang <Badge status={entry.toStatus || ''} />
          </p>
          {time}
        </div>
      </div>
    );
  }

  return (
    <div className={'timeline-entry' + (staff ? ' from-staff' : '')}>
      <span className="event-avatar" aria-hidden="true">
        {staff ? <Headphones size={16} /> : entry.authorName.trim().slice(0, 1) || '?'}
      </span>
      <div>
        <div className="entry-meta">
          <strong>{entry.authorName}</strong>
          <span>{staff ? 'Đội hỗ trợ' : 'Khách hàng'}</span>
          {time}
        </div>
        <p className="description">{entry.message}</p>
      </div>
    </div>
  );
}

type Props = {
  events: Entry[];
  hasMore: boolean;
  loading: boolean;
  onLoadMore: () => void;
};

export function Timeline({events, hasMore, loading, onLoadMore}: Props) {
  return (
    <div className="timeline">
      {/* Stable keys: a realtime refetch that prepends an entry must not replay every row's entry animation. */}
      {events.map(entry => (
        <TimelineEntry key={`${entry.createdAt}|${entry.type}|${entry.authorName}`} entry={entry} />
      ))}
      {!events.length && (
        <div className="timeline-empty">
          <span className="empty-icon"><MessageSquare size={22} /></span>
          <p className="muted">Chưa có phản hồi. Bạn có thể bổ sung thông tin tại đây.</p>
        </div>
      )}
      {hasMore && (
        <button className="secondary" disabled={loading} onClick={onLoadMore}>Xem trao đổi trước đó</button>
      )}
    </div>
  );
}
