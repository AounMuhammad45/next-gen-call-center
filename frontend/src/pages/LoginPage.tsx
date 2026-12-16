import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft, Building2, CheckCircle2, Headphones, Lock, Mail, ShieldCheck, UserPlus } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { apiRequest } from '../lib/api';

export const LoginPage: React.FC = () => {
  const { login } = useAuth();
  const params = new URLSearchParams(window.location.search);
  const invitedLogin = params.get('agent_id') || params.get('email') || '';
  const companySlug = params.get('company') || '';

  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState(invitedLogin);
  const [password, setPassword] = useState('');
  const [companyBrand, setCompanyBrand] = useState<string | null>(null);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!companySlug) return;
    apiRequest(`/auth/company-branding/${encodeURIComponent(companySlug)}`)
      .then((b) => setCompanyBrand(b.display_name || b.name))
      .catch(() => setCompanyBrand(null));
  }, [companySlug]);

  // Registration state
  const [reg, setReg] = useState({
    company_name: '',
    business_email: '',
    phone: '',
    country: 'United States',
    timezone: 'UTC',
    admin_full_name: '',
    admin_email: '',
    admin_password: '',
  });
  const [verificationToken, setVerificationToken] = useState<string | null>(null);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setBusy(true);
    try {
      await login(email, password);
    } catch (err: any) {
      setError(err.message || 'Login failed');
    } finally {
      setBusy(false);
    }
  };

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setSuccess('');
    setBusy(true);
    try {
      const res = await apiRequest('/auth/register-company', {
        method: 'POST',
        body: JSON.stringify(reg),
      });
      setVerificationToken(res.email_verification_token);
      setSuccess(
        `Company "${reg.company_name}" registered (status: ${res.status}). You can verify email and sign in now.`
      );
      setEmail(reg.admin_email);
      setPassword(reg.admin_password);
    } catch (err: any) {
      setError(err.message || 'Registration failed');
    } finally {
      setBusy(false);
    }
  };

  const handleVerifyEmail = async () => {
    if (!verificationToken) return;
    try {
      await apiRequest('/auth/verify-email', {
        method: 'POST',
        body: JSON.stringify({ token: verificationToken }),
      });
      setSuccess('Email verified successfully! Switch to Sign In to access your Company Admin dashboard.');
      setVerificationToken(null);
      setMode('login');
    } catch (err: any) {
      setError(err.message || 'Verification failed');
    }
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-navy-950 via-navy-900 to-slate-900 flex items-center justify-center p-4">
      <div className="w-full max-w-5xl grid lg:grid-cols-5 bg-white dark:bg-slate-900 rounded-2xl shadow-2xl overflow-hidden border border-slate-800">
        {/* Brand Panel */}
        <div className="lg:col-span-2 bg-navy-900 text-white p-8 flex flex-col justify-between">
          <div>
            <div className="flex items-center gap-3 mb-8">
              <div className="w-11 h-11 rounded-xl bg-blue-600 flex items-center justify-center shadow-lg">
                <Headphones className="w-6 h-6 text-white" />
              </div>
              <div>
                <div className="font-bold text-xl tracking-tight">NEXTGEN DIALER</div>
                <div className="text-xs text-blue-400">Enterprise Multi-Tenant Call Center SaaS</div>
              </div>
            </div>
            <h2 className="text-2xl font-bold leading-snug mb-4">
              Launch Your Cloud Call Center in Minutes
            </h2>
            <p className="text-sm text-slate-300 leading-relaxed mb-6">
              True multi-tenant isolation, Asterisk PBX + WebRTC SIP.js softphone, Manual/Preview/Progressive/Predictive dialing, full CRM, DNC compliance, and real-time analytics.
            </p>
            <div className="space-y-3 text-sm text-slate-300">
              <div className="flex items-center gap-2.5">
                <ShieldCheck className="w-4 h-4 text-blue-400 shrink-0" />
                <span>Strict tenant-level database & API isolation</span>
              </div>
              <div className="flex items-center gap-2.5">
                <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
                <span>Role-based Owner, Admin, Supervisor & Agent panels</span>
              </div>
              <div className="flex items-center gap-2.5">
                <Building2 className="w-4 h-4 text-blue-400 shrink-0" />
                <span>Unlimited agents, supervisors, campaigns & recordings</span>
              </div>
            </div>
          </div>

          <div className="mt-8 pt-6 border-t border-slate-800 text-xs text-slate-400">
            Commercial Multi-Tenant SaaS Platform • Asterisk & PostgreSQL Ready
          </div>
        </div>

        {/* Auth Form Panel */}
        <div className="lg:col-span-3 p-8 overflow-y-auto max-h-[90vh]">
          <div className="mb-4 flex items-center justify-between">
            <Link to="/" className="text-xs text-[#A78BFA] hover:underline flex items-center gap-1 font-medium">
              <ArrowLeft className="w-3.5 h-3.5" /> Back to Welcome Screen
            </Link>
            <Link to="/agent-login" className="text-xs text-slate-400 hover:text-white underline">
              Agent Login
            </Link>
          </div>
          {!params.get('agent_id') ? (
            <div className="flex gap-2 p-1 bg-slate-100 dark:bg-slate-800 rounded-lg mb-6">
              <button
                onClick={() => {
                  setMode('login');
                  setError('');
                }}
                className={`flex-1 py-2 text-sm font-medium rounded-md transition ${
                  mode === 'login'
                    ? 'bg-white dark:bg-slate-900 text-[#8B5CF6] shadow-sm'
                    : 'text-slate-600 dark:text-slate-400'
                }`}
              >
                Sign In
              </button>
              <button
                onClick={() => {
                  setMode('register');
                  setError('');
                }}
                className={`flex-1 py-2 text-sm font-medium rounded-md transition ${
                  mode === 'register'
                    ? 'bg-white dark:bg-slate-900 text-[#8B5CF6] shadow-sm'
                    : 'text-slate-600 dark:text-slate-400'
                }`}
              >
                Register Company
              </button>
            </div>
          ) : (
            <div className="mb-6">
              <div className="text-xs font-bold uppercase tracking-wider text-[#A78BFA]">
                Agent Dialer Login
              </div>
              <h3 className="text-xl font-bold mt-0.5">
                {companyBrand ? `${companyBrand} — Dialer` : 'Open Your Inbound & Outbound Dialer'}
              </h3>
            </div>
          )}

          {error && (
            <div className="mb-4 p-3 rounded-lg bg-red-50 dark:bg-red-950/40 border border-red-200 dark:border-red-900 text-red-700 dark:text-red-300 text-sm">
              {error}
            </div>
          )}
          {success && (
            <div className="mb-4 p-3 rounded-lg bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-900 text-emerald-800 dark:text-emerald-300 text-sm space-y-2">
              <div>{success}</div>
              {verificationToken && (
                <button onClick={handleVerifyEmail} className="btn-primary text-xs py-1.5">
                  Verify Email Now
                </button>
              )}
            </div>
          )}

          {mode === 'login' ? (
            <form onSubmit={handleLogin} className="space-y-4">
              {(companyBrand || invitedLogin) && (
                <div className="p-3 rounded-xl bg-[#8B5CF6]/15 border border-[#8B5CF6]/40 text-xs space-y-0.5">
                  <div className="font-semibold text-[#A78BFA]">
                    {companyBrand ? `Welcome to ${companyBrand}` : 'Direct Workspace Sign-In'}
                  </div>
                  <div className="text-slate-300">
                    Enter your password below to open your dashboard.
                  </div>
                </div>
              )}
              <div>
                <label className="block text-xs font-semibold text-slate-600 dark:text-slate-400 mb-1">
                  Agent ID or Work Email
                </label>
                <div className="relative">
                  <Mail className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                  <input
                    type="text"
                    required
                    className="input pl-9"
                    placeholder="AGT-101 or admin@company.com"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                  />
                </div>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-600 dark:text-slate-400 mb-1">
                  Password
                </label>
                <div className="relative">
                  <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                  <input
                    type="password"
                    required
                    autoFocus={Boolean(invitedLogin)}
                    className="input pl-9"
                    placeholder="••••••••"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                  />
                </div>
              </div>
              <button type="submit" disabled={busy} className="btn-primary w-full py-2.5">
                {busy ? 'Signing in...' : 'Sign In to NEXTGEN DIALER'}
              </button>
              <div className="text-xs text-slate-500 pt-2">
                Single Portal for Super Admin, Company Admin, Supervisor & Agents • Owner: <code className="text-[#A78BFA]">owner@nextgendialer.com</code>
              </div>
            </form>
          ) : (
            <form onSubmit={handleRegister} className="space-y-4">
              <div className="grid sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold mb-1">Company Name</label>
                  <input
                    required
                    className="input"
                    placeholder="Acme Support LLC"
                    value={reg.company_name}
                    onChange={(e) => setReg({ ...reg, company_name: e.target.value })}
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold mb-1">Business Email</label>
                  <input
                    type="email"
                    required
                    className="input"
                    placeholder="billing@acme.com"
                    value={reg.business_email}
                    onChange={(e) => setReg({ ...reg, business_email: e.target.value })}
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold mb-1">Contact Phone</label>
                  <input
                    className="input"
                    placeholder="+1 555 010 9999"
                    value={reg.phone}
                    onChange={(e) => setReg({ ...reg, phone: e.target.value })}
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold mb-1">Country</label>
                  <input
                    className="input"
                    value={reg.country}
                    onChange={(e) => setReg({ ...reg, country: e.target.value })}
                  />
                </div>
              </div>

              <div className="pt-2 border-t border-slate-200 dark:border-slate-800 grid sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold mb-1">Admin Full Name</label>
                  <input
                    required
                    className="input"
                    placeholder="Jane Doe"
                    value={reg.admin_full_name}
                    onChange={(e) => setReg({ ...reg, admin_full_name: e.target.value })}
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold mb-1">Admin Login Email</label>
                  <input
                    type="email"
                    required
                    className="input"
                    placeholder="jane@acme.com"
                    value={reg.admin_email}
                    onChange={(e) => setReg({ ...reg, admin_email: e.target.value })}
                  />
                </div>
                <div className="sm:col-span-2">
                  <label className="block text-xs font-semibold mb-1">Admin Password (min 8 chars)</label>
                  <input
                    type="password"
                    required
                    minLength={8}
                    className="input"
                    value={reg.admin_password}
                    onChange={(e) => setReg({ ...reg, admin_password: e.target.value })}
                  />
                </div>
              </div>

              <button type="submit" disabled={busy} className="btn-primary w-full py-2.5">
                <UserPlus className="w-4 h-4" /> {busy ? 'Creating Company...' : 'Create Company Account'}
              </button>
            </form>
          )}
        </div>
      </div>
    </div>
  );
};
