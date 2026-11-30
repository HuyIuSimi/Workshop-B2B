import React, {useEffect, useState} from 'react';
import {createRoot} from 'react-dom/client';
import {CheckCircle2, Loader2} from 'lucide-react';
import {api, hasSession, logout} from './auth';
import {NOTICE_MS, TICKET_PATH, errorMessage} from './constants';
import {usePath} from './hooks/usePath';
import {startRealtime, stopRealtime} from './realtime';
import type {Profile, Ticket} from './types';
import {AppShell} from './components/AppShell';
import {Brand, ErrorBox} from './components/common';
import {CreateTicket} from './components/CreateTicket';
import {Login} from './components/Login';
import {TicketDetail} from './components/TicketDetail';
import {TicketList} from './components/TicketList';
import './styles.css';

function ProfileLoading({error, onRetry, onSignout}: {error: string; onRetry: () => void; onSignout: () => void}) {
  return (
    <main className="loading-screen">
      <Brand />
      <ErrorBox text={error} />
      {error ? (
        <>
          <button className="primary" onClick={onRetry}>Thử lại</button>
          <button className="ghost" onClick={onSignout}>Đăng xuất</button>
        </>
      ) : (
        <Loader2 className="spin" />
      )}
    </main>
  );
}

function App() {
  const [authenticated, setAuthenticated] = useState(hasSession());
  const [profile, setProfile] = useState<Profile | null>(null);
  const [error, setError] = useState('');
  const [path, navigate] = usePath();
  const [creating, setCreating] = useState(false);
  // Bumped to refetch the profile and remount the ticket list.
  const [revision, setRevision] = useState(0);
  const [notice, setNotice] = useState('');

  useEffect(() => {
    if (authenticated) api<Profile>('/me').then(setProfile).catch(e => setError(errorMessage(e)));
  }, [authenticated, revision]);

  // Realtime push runs while a signed-in profile is loaded; it stops on sign-out.
  const signedIn = Boolean(profile);
  useEffect(() => {
    if (!signedIn) return;
    startRealtime();
    return stopRealtime;
  }, [signedIn]);

  useEffect(() => {
    if (!notice) return;
    const timer = setTimeout(() => setNotice(''), NOTICE_MS);
    return () => clearTimeout(timer);
  }, [notice]);

  const goHome = () => navigate('/');
  const openTicket = (ticketId: string) => navigate('/tickets/' + ticketId);

  function signout() {
    logout();
    setAuthenticated(false);
    setProfile(null);
    setError('');
    goHome();
  }

  function retryProfile() {
    setError('');
    setRevision(v => v + 1);
  }

  function handleCreated(ticket: Ticket) {
    setCreating(false);
    setRevision(v => v + 1);
    openTicket(ticket.ticketId);
    setNotice('Đã gửi yêu cầu. Đội ngũ hỗ trợ sẽ tiếp nhận.');
  }

  if (!authenticated) {
    return <Login onSuccess={() => { setError(''); setAuthenticated(true); }} />;
  }
  if (!profile) {
    return <ProfileLoading error={error} onRetry={retryProfile} onSignout={signout} />;
  }

  const ticketId = TICKET_PATH.exec(path)?.[1];
  const overlays = (
    <>
      {creating && <CreateTicket onClose={() => setCreating(false)} onCreated={handleCreated} />}
      {notice && <div key={notice} className="toast" role="status"><CheckCircle2 size={20} />{notice}</div>}
    </>
  );

  return (
    <AppShell
      profile={profile}
      pageTitle={ticketId ? 'Chi tiết yêu cầu' : 'Tất cả yêu cầu'}
      onHome={goHome}
      onSignout={signout}
      overlays={overlays}
    >
      {ticketId ? (
        <TicketDetail key={ticketId} ticketId={ticketId} profile={profile} onBack={goHome} notify={setNotice} />
      ) : (
        <TicketList key={revision} onOpen={openTicket} onCreate={() => setCreating(true)} profile={profile} />
      )}
    </AppShell>
  );
}

createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
