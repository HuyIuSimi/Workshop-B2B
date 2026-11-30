import type {ReactNode} from 'react';
import {ChevronRight, LayoutList, LogOut, ShieldCheck} from 'lucide-react';
import {isStaff} from '../constants';
import {useRealtimeStatus} from '../hooks/useRealtime';
import {realtimeEnabled} from '../realtime';
import type {Profile} from '../types';
import {Brand} from './common';

type Props = {
  profile: Profile;
  pageTitle: string;
  onHome: () => void;
  onSignout: () => void;
  /** Modals and toasts rendered on top of the layout. */
  overlays?: ReactNode;
  children: ReactNode;
};

function Sidebar({profile, onHome, onSignout}: Pick<Props, 'profile' | 'onHome' | 'onSignout'>) {
  return (
    <aside className="sidebar">
      <Brand />
      <div className="workspace-label">KHÔNG GIAN LÀM VIỆC</div>
      <button className="nav-item active" onClick={onHome}>
        <LayoutList size={19} />Yêu cầu hỗ trợ<ChevronRight size={16} />
      </button>
      <div className="sidebar-note">
        <ShieldCheck size={24} />
        <strong>Đồng hành cùng doanh nghiệp</strong>
        <p>Mọi yêu cầu, phản hồi và tiến độ trong một không gian.</p>
      </div>
      <div className="account">
        <span className="avatar">{profile.name.slice(0, 1)}</span>
        <div>
          <strong>{profile.name}</strong>
          <small>{isStaff(profile) ? 'Nhân viên hỗ trợ' : profile.companyName}</small>
        </div>
        <button className="icon-button" aria-label="Đăng xuất" onClick={onSignout}><LogOut size={18} /></button>
      </div>
    </aside>
  );
}

const LIVE_LABELS = {off: '', connecting: 'Đang kết nối…', live: 'Trực tiếp', reconnecting: 'Đang kết nối lại…'};

/** Small indicator of the realtime connection; hidden when realtime is not configured. */
function LiveStatus() {
  const status = useRealtimeStatus();
  if (!realtimeEnabled || status === 'off') return null;
  return (
    <span className={'live-chip ' + status} role="status" title="Cập nhật tự động không cần tải lại trang">
      <span className="live-dot" />{LIVE_LABELS[status]}
    </span>
  );
}

export function AppShell({profile, pageTitle, onHome, onSignout, overlays, children}: Props) {
  return (
    <div className="app-shell">
      <Sidebar profile={profile} onHome={onHome} onSignout={onSignout} />
      <div className="main-shell">
        <header className="topbar">
          <span>Không gian hỗ trợ <ChevronRight size={14} /> <strong>{pageTitle}</strong></span>
          <span className="topbar-chips">
            <LiveStatus />
            <span className="workspace-chip">{isStaff(profile) ? 'Đội ngũ ServiceDesk' : profile.companyName}</span>
          </span>
        </header>
        <main className="content">{children}</main>
        <footer>
          ServiceDesk · Cổng hỗ trợ IT doanh nghiệp <span>Dữ liệu dùng thử · Không nhập thông tin nhạy cảm</span>
        </footer>
      </div>
      {overlays}
    </div>
  );
}
