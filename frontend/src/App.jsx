import React, { useState, useEffect, useRef } from 'react';
import { LogIn, UserPlus, LogOut, Home, Key, DoorOpen, Send, User as UserIcon, Music } from 'lucide-react';
import { api, getWsUrl } from './api';

function App() {
  const [token, setToken] = useState(sessionStorage.getItem('token'));
  const [user, setUser] = useState(() => {
    try {
      const saved = sessionStorage.getItem('user');
      return saved ? JSON.parse(saved) : null;
    } catch {
      return null;
    }
  });
  const [view, setView] = useState(sessionStorage.getItem('token') ? 'dashboard' : 'auth'); // auth, dashboard, room
  const [isRegistering, setIsRegistering] = useState(false);
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  // Dashboard states
  const [bookRoomNumber, setBookRoomNumber] = useState('');
  const [joinRoomNumber, setJoinRoomNumber] = useState('');
  const [customerName, setCustomerName] = useState('');
  const [bookError, setBookError] = useState('');
  const [joinError, setJoinError] = useState('');

  // Room states
  const [currentRoom, setCurrentRoom] = useState(null);
  const [messages, setMessages] = useState([]);
  const [songName, setSongName] = useState('');
  const roomWs = useRef(null);
  const sessionWs = useRef(null);

  // Auto-login or session setup
  useEffect(() => {
    if (token && !sessionWs.current) {
      setupSessionWs(token);
    }

    const handleBeforeUnload = () => {
      // Promptly close WebSockets to trigger backend cleanup
      if (sessionWs.current) sessionWs.current.close();
      if (roomWs.current) roomWs.current.close();
    };

    window.addEventListener('beforeunload', handleBeforeUnload);
    return () => window.removeEventListener('beforeunload', handleBeforeUnload);
  }, [token]);

  const setupSessionWs = (t) => {
    if (sessionWs.current) sessionWs.current.close();
    const ws = new WebSocket(getWsUrl(`/session?token=${t}`));
    ws.onclose = (e) => {
      console.log("Session WS closed", e.code);
      // If closed with status 1008 (Policy Violation) or if the connection was lost
      // and we are NOT in the middle of a page unload, we should log out.
      if (e.code === 1008 || e.code === 1001) {
        handleLogout();
      }
    };
    sessionWs.current = ws;
  };

  const handleAuth = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      if (isRegistering) {
        await api.register(username, password);
        setIsRegistering(false);
        setError('Đăng ký thành công! Hãy đăng nhập.');
      } else {
        const data = await api.login(username, password);
        setToken(data.access_token);
        sessionStorage.setItem('token', data.access_token);
        const userData = { username };
        setUser(userData);
        sessionStorage.setItem('user', JSON.stringify(userData));
        setView('dashboard');
        setupSessionWs(data.access_token);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const handleLogout = async () => {
    try {
      await api.logout(token);
    } catch (err) {
      console.error(err);
    } finally {
      sessionStorage.removeItem('token');
      sessionStorage.removeItem('user');
      setToken(null);
      setUser(null);
      setView('auth');
      setUsername('');
      setPassword('');
      setError('');
      setBookRoomNumber('');
      setJoinRoomNumber('');
      setCustomerName('');
      setBookError('');
      setJoinError('');
      setSuccess('');
      setMessages([]);
      setCurrentRoom(null);
      if (sessionWs.current) sessionWs.current.close();
      if (roomWs.current) roomWs.current.close();
    }
  };

  const [success, setSuccess] = useState('');

  const handleBookRoom = async (e) => {
    e.preventDefault();
    setBookError('');
    setSuccess('');
    try {
      await api.bookRoom(token, bookRoomNumber, customerName);
      setSuccess(`Đặt phòng ${bookRoomNumber} thành công!`);
      setBookRoomNumber('');
      setCustomerName('');
    } catch (err) {
      setBookError(err.message);
    }
  };

  const handleJoinExisting = async (e) => {
    e.preventDefault();
    setJoinError('');
    try {
      await api.checkRoom(joinRoomNumber);
      joinRoom(joinRoomNumber);
    } catch (err) {
      setJoinError(err.message);
    }
  };

  const joinRoom = (id) => {
    setCurrentRoom(id);
    setView('room');
    setMessages([]);

    if (roomWs.current) roomWs.current.close();
    const ws = new WebSocket(getWsUrl(`/${id}?token=${token}`));

    ws.onmessage = (event) => {
      setMessages(prev => [...prev, { text: event.data, time: new Date().toLocaleTimeString() }]);
    };

    ws.onclose = () => {
      setView('dashboard');
      setCurrentRoom(null);
    };

    roomWs.current = ws;
  };

  const selectSong = (e) => {
    e.preventDefault();
    if (!songName) return;
    roomWs.current.send(JSON.stringify({ action: 'select_song', song_name: songName }));
    setSongName('');
  };

  const leaveRoom = () => {
    if (roomWs.current) roomWs.current.close();
  };

  return (
    <div className="app-container">
      <nav className="nav animate-fade-in">
        <div className="logo">VibeRoom</div>
        {token && (
          <div style={{ display: 'flex', alignItems: 'center', gap: '1rem' }}>
            {user && (
              <span style={{ color: 'var(--text-muted)', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                <UserIcon size={18} /> {user.username}
              </span>
            )}
            <button className="btn btn-secondary" onClick={handleLogout} style={{ padding: '0.4rem 0.8rem', fontSize: '0.8rem' }}>
              <LogOut size={16} /> Thoát
            </button>
          </div>
        )}
      </nav>

      <main style={{ flex: 1, display: 'flex', justifyContent: 'center', alignItems: 'center' }}>
        {view === 'auth' && (
          <div className="glass-card animate-fade-in" style={{ width: '100%', maxWidth: '400px' }}>
            <h2 style={{ marginBottom: '1.5rem', textAlign: 'center' }}>
              {isRegistering ? 'Tạo tài khoản mới' : 'Chào mừng quay lại'}
            </h2>
            <form onSubmit={handleAuth}>
              <div className="input-group">
                <label>Tên đăng nhập</label>
                <input type="text" value={username} onChange={e => setUsername(e.target.value)} required />
              </div>
              <div className="input-group">
                <label>Mật khẩu</label>
                <input type="password" value={password} onChange={e => setPassword(e.target.value)} required />
              </div>
              {error && <p style={{ color: '#ef4444', marginBottom: '1rem', fontSize: '0.875rem' }}>{error}</p>}
              <button className="btn btn-primary" style={{ width: '100%' }} disabled={loading}>
                {isRegistering ? <UserPlus size={20} /> : <LogIn size={20} />}
                {isRegistering ? 'Đăng ký' : 'Đăng nhập'}
              </button>
            </form>
            <p style={{ marginTop: '1.5rem', textAlign: 'center', fontSize: '0.875rem' }}>
              {isRegistering ? 'Đã có tài khoản?' : 'Chưa có tài khoản?'}
              <button
                onClick={() => setIsRegistering(!isRegistering)}
                style={{ background: 'none', border: 'none', color: 'var(--primary)', cursor: 'pointer', fontWeight: 600, marginLeft: '0.4rem' }}
              >
                {isRegistering ? 'Đăng nhập ngay' : 'Đăng ký ngay'}
              </button>
            </p>
          </div>
        )}

        {view === 'dashboard' && (
          <div className="animate-fade-in" style={{ width: '100%', display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))', gap: '2rem' }}>
            <div className="glass-card">
              <h3 style={{ marginBottom: '1.5rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                <Key size={20} color="var(--primary)" /> Đặt phòng mới
              </h3>
              <form onSubmit={handleBookRoom}>
                <div className="input-group">
                  <label>Số phòng</label>
                  <input type="text" value={bookRoomNumber} onChange={e => { setBookRoomNumber(e.target.value); setSuccess(''); setError(''); }} placeholder="VD: 101" required />
                </div>
                <div className="input-group">
                  <label>Tên khách hàng</label>
                  <input type="text" value={customerName} onChange={e => { setCustomerName(e.target.value); setSuccess(''); setError(''); }} placeholder="Tên của bạn" required />
                </div>
                {success && <p style={{ color: '#22c55e', marginBottom: '1rem', fontSize: '0.875rem' }}>{success}</p>}
                {bookError && <p style={{ color: '#ef4444', marginBottom: '1rem', fontSize: '0.875rem' }}>{bookError}</p>}
                <button className="btn btn-primary" style={{ width: '100%' }}>Xác nhận đặt</button>
              </form>
            </div>

            <div className="glass-card">
              <h3 style={{ marginBottom: '1.5rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                <DoorOpen size={20} color="var(--secondary)" /> Vào phòng đã đặt
              </h3>
              <form onSubmit={handleJoinExisting}>
                <div className="input-group">
                  <label>Số phòng</label>
                  <input type="text" value={joinRoomNumber} onChange={e => { setJoinRoomNumber(e.target.value); setError(''); setSuccess(''); }} placeholder="VD: 101" required />
                </div>
                <button className="btn btn-secondary" style={{ width: '100%' }}>Tham gia</button>
              </form>
              {joinError && <p style={{ color: '#ef4444', marginTop: '1rem', fontSize: '0.875rem' }}>{joinError}</p>}
            </div>
          </div>
        )}

        {view === 'room' && (
          <div className="glass-card animate-fade-in" style={{ width: '100%', maxWidth: '800px', height: '600px', display: 'flex', flexDirection: 'column' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1.5rem' }}>
              <h3>Phòng: {currentRoom}</h3>
              <button className="btn btn-secondary" onClick={leaveRoom} style={{ padding: '0.4rem 0.8rem', fontSize: '0.8rem' }}>Rời phòng</button>
            </div>

            <div style={{ flex: 1, backgroundColor: 'rgba(0,0,0,0.2)', borderRadius: '0.5rem', padding: '1rem', overflowY: 'auto', marginBottom: '1.5rem', display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
              {messages.map((m, i) => (
                <div key={i} style={{ padding: '0.75rem', borderRadius: '0.5rem', backgroundColor: 'var(--surface)', border: '1px solid var(--border)', maxWidth: '80%' }}>
                  <p style={{ margin: 0 }}>{m.text}</p>
                  <small style={{ color: 'var(--text-muted)' }}>{m.time}</small>
                </div>
              ))}
              {messages.length === 0 && <p style={{ textAlign: 'center', color: 'var(--text-muted)', marginTop: '2rem' }}>Chưa có tin nhắn nào...</p>}
            </div>

            <form onSubmit={selectSong} style={{ display: 'flex', gap: '1rem', width: '100%' }}>
              <input
                type="text"
                value={songName}
                onChange={e => setSongName(e.target.value)}
                placeholder="Nhập tên bài hát muốn chọn..."
                style={{
                  flex: 1,
                  minWidth: 0,
                  padding: '0.75rem',
                  borderRadius: '0.5rem',
                  border: '1px solid var(--border)',
                  background: 'rgba(15, 23, 42, 0.5)',
                  color: 'white',
                  outline: 'none',
                  boxSizing: 'border-box'
                }}
              />
              <button className="btn btn-primary" style={{ flexShrink: 0 }}><Music size={18} /> Chọn</button>
            </form>
          </div>
        )}
      </main>

      <footer style={{ marginTop: '2rem', textAlign: 'center', color: 'var(--text-muted)', fontSize: '0.875rem' }}>
        &copy; 2026 VibeRoom - Karaoke System
      </footer>
    </div>
  );
}

export default App;
