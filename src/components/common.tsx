import {CheckCircle2, CircleDot, Clock3, Headphones} from 'lucide-react';
import {statuses} from '../constants';

const STATUS_ICONS: Record<string, typeof CircleDot> = {NEW: CircleDot, IN_PROGRESS: Clock3, RESOLVED: CheckCircle2};

export function Badge({status}: {status: string}) {
  const Icon = STATUS_ICONS[status] || CircleDot;
  // Keyed by status so a status change remounts the badge and replays its entry transition.
  return (
    <span key={status} className={'badge ' + status.toLowerCase()}>
      <Icon size={13} aria-hidden="true" />
      {statuses[status] || status}
    </span>
  );
}

export function Brand() {
  return (
    <div className="brand">
      <span className="brand-icon">
        <Headphones size={22} />
      </span>
      <span>
        service<span className="brand-light">desk</span>
        <small>BUSINESS SUPPORT</small>
      </span>
    </div>
  );
}

export function ErrorBox({text}: {text: string}) {
  return text ? <div className="error" role="alert">{text}</div> : null;
}

/** Placeholder block shown while content loads. */
export function Skeleton({width, height}: {width?: string; height?: string}) {
  return <span className="skeleton" style={{width, height}} aria-hidden="true" />;
}
