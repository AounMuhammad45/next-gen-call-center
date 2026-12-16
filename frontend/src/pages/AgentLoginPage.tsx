import React, { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, Headphones, Lock, User } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { apiRequest } from '../lib/api';

export const AgentLoginPage: React.FC = () => {
  const { slug } = useParams<{ slug?: string }>();
  const params = new URLSearchParams(window.location.search);
  const invitedId = params.get('agent_id') || params.get('email') || '';
  const companySlug = slug || params.get('company') || '';

  const { login } = useAuth();
  const [identifier, setIdentifier] = useState(invitedId);
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [brand, setBrand] = useState<{ display_name: string } | null>(null);

  useEffect(() => {
    if (!companySlug) return;
    apiRequest(`/auth/company-branding/${encodeURIComponent(companySlug)}`)
      .then(setBrand)
      .catch(() => setBrand(null));
  }, [companySlug]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setBusy(true);
    try {
      await login(identifier.trim(), password);
    } catch (err: any) {
      setError(err.message || 'Invalid Agent ID / Email or password');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen bg-white text-slate-900 flex items-center justify-center p-4">
      <div className="w-full max-w-[520px] shadow-md border border-[#9BB6D8] overflow-hidden">
        {/* Stylish Next Gen Call Center Blue Header */}
        <div className="bg-gradient-to-r from-[#0B3D91] via-[#015B91] to-[#1D4ED8] px-4 py-2.5 flex items-center justify-between">
          <div className="bg-white/95 px-2.5 py-1 rounded-md flex items-center gap-2 shadow-sm select-none">
            <div className="w-6 h-6 rounded bg-gradient-to-br from-[#2563EB] to-[#7C3AED] flex items-center justify-center">
              <Headphones className="w-3.5 h-3.5 text-white" />
            </div>
            <div className="leading-none">
              <div className="font-extrabold text-xs text-[#0F2C67]">NEXT GEN</div>
              <div className="text-[8px] font-bold tracking-widest text-slate-500">CALL CENTER</div>
            </div>
          </div>
          <h1 className="text-white font-bold text-base">Agent Login</h1>
          <Link to="/" className="text-xs text-sky-100 hover:text-white flex items-center gap-1 underline">
            <ArrowLeft className="w-3.5 h-3.5" /> Welcome
          </Link>
        </div>

        {/* Light Blue Content Panel */}
        <div className="bg-[#C6D9F1] p-6 space-y-4">
          {brand && (
            <div className="text-center font-bold text-sm text-[#015B91]">
              {brand.display_name} — Agent Dialer Portal
            </div>
          )}

          {error && (
            <div className="p-2.5 rounded bg-red-100 border border-red-300 text-red-800 text-xs font-medium">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="bg-white rounded border border-[#9BB6D8] p-5 space-y-4">
            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">
                Agent ID or Username / Email
              </label>
              <div className="relative">
                <User className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                <input
                  type="text"
                  required
                  className="w-full pl-9 pr-3 py-2 rounded border border-slate-300 bg-white text-slate-900 text-sm focus:outline-none focus:ring-2 focus:ring-[#015B91]"
                  placeholder="AGT-101 or agent@company.com"
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">
                Password
              </label>
              <div className="relative">
                <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                <input
                  type="password"
                  required
                  autoFocus={Boolean(invitedId)}
                  className="w-full pl-9 pr-3 py-2 rounded border border-slate-300 bg-white text-slate-900 text-sm focus:outline-none focus:ring-2 focus:ring-[#015B91]"
                  placeholder="••••••••"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
              </div>
            </div>

            <button
              type="submit"
              disabled={busy}
              className="w-full py-2.5 rounded bg-[#015B91] hover:bg-[#014873] text-white font-bold text-sm transition disabled:opacity-50"
            >
              {busy ? 'Signing in...' : 'Submit — Open Agent Dialer'}
            </button>
          </form>

          <div className="flex justify-between text-xs text-[#0000CC]">
            <Link to="/timeclock" className="underline hover:text-[#003399]">Timeclock</Link>
            <Link to="/admin-login" className="underline hover:text-[#003399]">Administration Login</Link>
          </div>
        </div>
      </div>
    </div>
  );
};
