import React, {useState} from 'react';
import {CheckCircle2, ChevronRight, Headphones, Loader2, MessageSquare, ShieldCheck, Ticket as TicketIcon} from 'lucide-react';
import {configured, login} from '../auth';
import {useAction} from '../hooks/useAction';
import {Brand, ErrorBox} from './common';

function LoginStory() {
  return (
    <section className="login-story">
      <Brand />
      <div>
        <span className="eyebrow">HỖ TRỢ IT, KẾT NỐI DOANH NGHIỆP</span>
        <h1>
          Mỗi yêu cầu.<br />Một bước<br /><em>tiến gần hơn.</em>
        </h1>
        <p>Gửi yêu cầu, trao đổi với đội ngũ kỹ thuật và theo dõi tiến độ — trong cùng một không gian.</p>
        <div className="story-path">
          <span><TicketIcon />Gửi yêu cầu</span>
          <ChevronRight />
          <span><MessageSquare />Phối hợp</span>
          <ChevronRight />
          <span><CheckCircle2 />Hoàn thành</span>
        </div>
      </div>
      <small>ServiceDesk / Business support portal</small>
    </section>
  );
}

export function Login({onSuccess}: {onSuccess: () => void}) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, run] = useAction(setError);

  function submit(event: React.FormEvent) {
    event.preventDefault();
    void run(async () => {
      await login(username, password);
      onSuccess();
    });
  }

  return (
    <main className="login-shell">
      <LoginStory />
      <section className="login-form">
        <div className="login-card">
          <div className="welcome-icon"><Headphones size={28} /></div>
          <span className="eyebrow">CHÀO MỪNG TRỞ LẠI</span>
          <h2>Không gian hỗ trợ<br />của bạn.</h2>
          <p>Đăng nhập bằng tài khoản doanh nghiệp được cấp.</p>
          <ErrorBox text={error} />
          {!configured && (
            <div className="setup-note">
              Bản local chưa kết nối AWS. Cấu hình đăng nhập sẽ được tạo sau khi triển khai backend.
            </div>
          )}
          <form onSubmit={submit}>
            <label>
              Tên đăng nhập
              <input
                autoComplete="username"
                value={username}
                onChange={e => setUsername(e.target.value)}
                placeholder="Tên đăng nhập của bạn"
                required
                maxLength={128}
              />
            </label>
            <label>
              Mật khẩu
              <input
                type="password"
                autoComplete="current-password"
                value={password}
                onChange={e => setPassword(e.target.value)}
                placeholder="Nhập mật khẩu"
                required
              />
            </label>
            <button className="primary full" disabled={busy || !configured}>
              {busy ? <Loader2 className="spin" size={18} /> : null}
              Đăng nhập
            </button>
          </form>
          <div className="login-help">
            <ShieldCheck size={17} />
            <span>Tài khoản do quản trị viên cấp. Liên hệ quản trị viên nếu bạn cần đặt lại mật khẩu.</span>
          </div>
        </div>
        <small className="login-foot">Một nơi để công việc tiếp tục.</small>
      </section>
    </main>
  );
}
