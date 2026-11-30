import {Check, MessageSquare} from 'lucide-react';
import {formatDate, statuses} from '../constants';
import type {Entry} from '../types';

function TimelineEntry({entry}: {entry: Entry}) {
  const isStatus = entry.type === 'STATUS';
  return (
    <div className="timeline-entry">
      <span className={'event-icon ' + (isStatus ? 'status-event' : '')}>
        {isStatus ? <Check size={16} /> : <MessageSquare size={16} />}
      </span>
      <div>
        <div className="entry-meta">
          <strong>{entry.authorName}</strong>
          <span>{entry.authorRole === 'STAFF' ? 'Đội hỗ trợ' : 'Khách hàng'}</span>
        </div>
        <time>{formatDate(entry.createdAt)}</time>
        {isStatus
          ? <p>Chuyển trạng thái sang <strong>{statuses[entry.toStatus || '']}</strong></p>
          : <p className="description">{entry.message}</p>}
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
      {events.map((entry, i) => <TimelineEntry key={entry.createdAt + i} entry={entry} />)}
      {!events.length && <p className="muted">Chưa có phản hồi. Bạn có thể bổ sung thông tin tại đây.</p>}
      {hasMore && (
        <button className="secondary" disabled={loading} onClick={onLoadMore}>Xem trao đổi trước đó</button>
      )}
    </div>
  );
}
