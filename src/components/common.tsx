import {Headphones} from 'lucide-react';
import {statuses} from '../constants';

export function Badge({status}: {status: string}) {
  return (
    <span className={'badge ' + status.toLowerCase()}>
      <span />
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
