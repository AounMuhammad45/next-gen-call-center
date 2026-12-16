import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft, CheckCircle2, Clock, LogIn, LogOut } from 'lucide-react';
import { apiRequest } from '../lib/api';

export const TimeclockPage: React.FC = () => {
  const [identifier, setIdentifier] = useState('');
  const [password, setPassword] = useState('');
  const [now, setNow] = useState(() => new Date());
  const [statusData, setStatusData] = useState<any>(null);
  const [error, setError] = useState('');
  const [msg, setMsg] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const t = window.setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(t);
  }, []);

  const submitAction = async (action: 'status' | 'clock_in' | 'clock_out') => {
    if (!identifier.trim() || !password) {
      setError('Please enter your Agent ID / Email and Password.');
      return;
    }
    setError('');
    setMsg('');
    setBusy(true);
    try {
      const res = await apiRequest('/auth/timeclock', {
        method: 'POST',
        body: JSON.stringify({ identifier: identifier.trim(), password, action }),
      });
      setStatusData(res);
      if (action === 'clock_in') setMsg(`Clocked IN successfully at ${new Date(res.server_time).toLocaleTimeString()}`);
      if (action === 'clock_out') setMsg(`Clocked OUT successfully at ${new Date(res.server_time).toLocaleTimeString()}`);
    } catch (e: any) {
      setError(e.message || 'Timeclock request failed');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen bg-white text-slate-900 flex items-center justify-center p-4">
      <div className="w-full max-w-[580px] shadow-md border border-[#9BB6D8] overflow-hidden">
        {/* Stylish Next Gen Call Center Blue Header */}
        <div className="bg-gradient-to-r from-[#0B3D91] via-[#015B91] to-[#1D4ED8] px-4 py-2.5 flex items-center justify-between">
          <div className="bg-white/95 px-2.5 py-1 rounded-md flex items-center gap-2 shadow-sm select-none">
            <div className="leading-none">
              <div className="font-extrabold text-xs text-[#0F2C67]">NEXT GEN</div>
              <div className="text-[8px] font-bold tracking-widest text-slate-500">CALL CENTER</div>
            </div>
          </div>
          <h1 className="text-white font-bold text-base flex items-center gap-1.5">
            <Clock className="w-4 h-4" /> Timeclock
          </h1>
          <Link to="/" className="text-xs text-sky-100 hover:text-white flex items-center gap-1 underline">
            <ArrowLeft className="w-3.5 h-3.5" /> Welcome
          </Link>
        </div>

        {/* Light Blue Content Panel */}
        <div className="bg-[#C6D9F1] p-6 space-y-5">
          <div className="text-center">
            <div className="text-xs font-semibold text-slate-700 uppercase tracking-wider">Current Server Date & Time</div>
            <div className="text-2xl font-mono font-bold text-[#015B91] mt-0.5">
              {now.toISOString().slice(0, 10)} {now.toTimeString().slice(0, 8)}
            </div>
          </div>

          {error && (
            <div className="p-2.5 rounded bg-red-100 border border-red-300 text-red-800 text-xs font-medium">
              {error}
            </div>
          )}
          {msg && (
            <div className="p-2.5 rounded bg-emerald-100 border border-emerald-300 text-emerald-800 text-xs font-semibold flex items-center gap-1.5">
              <CheckCircle2 className="w-4 h-4" /> {msg}
            </div>
          )}

          <div className="bg-white rounded border border-[#9BB6D8] p-4 space-y-3">
            <div className="grid sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">Agent ID or Email</label>
                <input
                  className="w-full px-3 py-1.5 rounded border border-slate-300 text-sm bg-white text-slate-900 focus:outline-none focus:ring-2 focus:ring-[#015B91]"
                  placeholder="AGT-101 or user@company.com"
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                />
              </div>
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">Password</label>
                <input
                  type="password"
                  className="w-full px-3 py-1.5 rounded border border-slate-300 text-sm bg-white text-slate-900 focus:outline-none focus:ring-2 focus:ring-[#015B91]"
                  placeholder="••••••••"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
              </div>
            </div>

            <div className="flex flex-wrap gap-2 pt-1">
              <button
                type="button"
                disabled={busy}
                onClick={() => submitAction('status')}
                className="px-4 py-2 rounded bg-[#015B91] hover:bg-[#014873] text-white text-xs font-bold"
              >
                Check Status
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => submitAction('clock_in')}
                className="px-4 py-2 rounded bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold flex items-center gap-1"
              >
                <LogIn className="w-3.5 h-3.5" /> Clock In
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => submitAction('clock_out')}
                className="px-4 py-2 rounded bg-red-600 hover:bg-red-700 text-white text-xs font-bold flex items-center gap-1"
              >
                <LogOut className="w-3.5 h-3.5" /> Clock Out
              </button>
            </div>
          </div>

          {statusData && (
            <div className="bg-white rounded border border-[#9BB6D8] p-4 space-y-3 text-xs">
              <div className="flex items-center justify-between border-b border-slate-200 pb-2">
                <div>
                  <div className="font-bold text-sm text-slate-900">{statusData.user.full_name}</div>
                  <div className="text-slate-500">
                    {statusData.user.agent_code ? `Agent ID: ${statusData.user.agent_code}` : statusData.user.email}
                  </div>
                </div>
                <span
                  className={`px-3 py-1 rounded-full font-bold text-xs ${
                    statusData.clocked_in ? 'bg-emerald-100 text-emerald-700' : 'bg-slate-200 text-slate-700'
                  }`}
                >
                  {statusData.clocked_in ? 'CLOCKED IN' : 'CLOCKED OUT'}
                </span>
              </div>

              <div>
                <div className="font-bold text-slate-700 mb-1.5">Recent Timeclock Punches</div>
                {statusData.punches.length === 0 ? (
                  <div className="text-slate-400">No punches recorded yet.</div>
                ) : (
                  <div className="space-y-1 max-h-40 overflow-y-auto">
                    {statusData.punches.map((p: any) => (
                      <div key={p.id} className="flex justify-between py-1 border-b border-slate-100 font-mono">
                        <span className={p.action === 'CLOCK IN' ? 'text-emerald-700 font-bold' : 'text-red-700 font-bold'}>
                          {p.action}
                        </span>
                        <span>{new Date(p.timestamp).toLocaleString()}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
