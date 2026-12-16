import React, { useEffect, useState } from 'react';
import {
  Activity,
  BarChart3,
  Building2,
  FileAudio,
  FileText,
  KeyRound,
  LayoutDashboard,
  LifeBuoy,
  Megaphone,
  PhoneCall,
  PlusCircle,
  Settings,
  ShieldCheck,
  Users,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { CallRecordingsPanel } from '../components/CallRecordingsPanel';
import { Layout, NavItem } from '../components/Layout';
import { RealTimeMonitorPanel } from '../components/RealTimeMonitorPanel';
import { apiRequest } from '../lib/api';

export const PlatformDashboard: React.FC = () => {
  const [tab, setTab] = useState('overview');
  const [overview, setOverview] = useState<any>(null);
  const [companies, setCompanies] = useState<any[]>([]);
  const [auditLogs, setAuditLogs] = useState<any[]>([]);
  const [configs, setConfigs] = useState<any[]>([]);
  const [tickets, setTickets] = useState<any[]>([]);
  const [msg, setMsg] = useState('');
  const [companySearch, setCompanySearch] = useState('');

  const [newCompany, setNewCompany] = useState({
    company_name: '',
    business_email: '',
    phone: '',
    country: 'United States',
    admin_full_name: '',
    admin_email: '',
    admin_password: '',
  });
  const [announcement, setAnnouncement] = useState({ title: '', message: '', notification_type: 'announcement' });
  const [replyText, setReplyText] = useState<Record<string, string>>({});

  const navItems: NavItem[] = [
    { id: 'overview', label: 'Dashboard', icon: <LayoutDashboard className="w-4 h-4" /> },
    { id: 'realtime', label: 'Real-Time Monitor', icon: <Activity className="w-4 h-4" /> },
    { id: 'analytics', label: 'Analytics', icon: <BarChart3 className="w-4 h-4" /> },
    { id: 'companies', label: 'Companies', icon: <Building2 className="w-4 h-4" /> },
    { id: 'register', label: 'Company Registration', icon: <PlusCircle className="w-4 h-4" /> },
    { id: 'recordings', label: 'Call Recordings', icon: <FileAudio className="w-4 h-4" /> },
    { id: 'config', label: 'System Settings', icon: <Settings className="w-4 h-4" /> },
    { id: 'api', label: 'API Management', icon: <KeyRound className="w-4 h-4" /> },
    { id: 'audit', label: 'Audit Logs', icon: <FileText className="w-4 h-4" /> },
    { id: 'health', label: 'System Health', icon: <Activity className="w-4 h-4" /> },
    { id: 'support', label: 'Support Management', icon: <LifeBuoy className="w-4 h-4" /> },
    { id: 'announcements', label: 'Announcements', icon: <Megaphone className="w-4 h-4" /> },
  ];

  const loadAll = async () => {
    try {
      const [ov, comps, logs, cfgs, tks] = await Promise.all([
        apiRequest('/platform/overview'),
        apiRequest('/platform/companies'),
        apiRequest('/platform/audit-logs?limit=50'),
        apiRequest('/platform/config'),
        apiRequest('/support/tickets'),
      ]);
      setOverview(ov);
      setCompanies(comps);
      setAuditLogs(logs);
      setConfigs(cfgs);
      setTickets(tks);
    } catch (e: any) {
      setMsg(e.message);
    }
  };

  useEffect(() => {
    loadAll();
  }, [tab]);

  const companyAction = async (tenantId: string, action: 'approve' | 'suspend' | 'activate') => {
    await apiRequest(`/platform/companies/${tenantId}/${action}`, { method: 'POST' });
    setMsg(`Company ${action}d successfully`);
    loadAll();
  };

  const deleteCompany = async (tenantId: string, slug: string) => {
    const entered = window.prompt(`Safeguard: Type "${slug}" to confirm soft-deletion of this company:`);
    if (entered !== slug) return;
    await apiRequest(`/platform/companies/${tenantId}`, {
      method: 'DELETE',
      body: JSON.stringify({ confirm_slug: slug }),
    });
    setMsg(`Company ${slug} safely deleted`);
    loadAll();
  };

  const handleRegisterCompany = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const res = await apiRequest('/auth/register-company', {
        method: 'POST',
        body: JSON.stringify(newCompany),
      });
      setMsg(`Company "${newCompany.company_name}" created (${res.slug}) with status ${res.status}.`);
      setNewCompany({ company_name: '', business_email: '', phone: '', country: 'United States', admin_full_name: '', admin_email: '', admin_password: '' });
      setTab('companies');
      loadAll();
    } catch (e: any) {
      setMsg(e.message);
    }
  };

  const sendAnnouncement = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiRequest('/platform/announcements', {
      method: 'POST',
      body: JSON.stringify(announcement),
    });
    setAnnouncement({ title: '', message: '', notification_type: 'announcement' });
    setMsg('Platform announcement published');
  };

  const replyToTicket = async (ticketId: string) => {
    const text = replyText[ticketId];
    if (!text?.trim()) return;
    await apiRequest(`/support/tickets/${ticketId}/messages`, {
      method: 'POST',
      body: JSON.stringify({ message: text }),
    });
    setReplyText((prev) => ({ ...prev, [ticketId]: '' }));
    loadAll();
  };

  const filteredCompanies = companies.filter(
    (c) =>
      !companySearch.trim() ||
      c.name.toLowerCase().includes(companySearch.toLowerCase()) ||
      c.slug.toLowerCase().includes(companySearch.toLowerCase())
  );

  return (
    <Layout navItems={navItems} activeTab={tab} onSelectTab={setTab} title="Platform Overview — Super Admin">
      {msg && (
        <div className="mb-4 p-3 rounded-xl bg-[#8B5CF6]/15 border border-[#8B5CF6]/40 text-purple-200 dark:text-purple-200 text-slate-900 text-sm flex justify-between">
          <span>{msg}</span>
          <button onClick={() => setMsg('')} className="font-bold">×</button>
        </div>
      )}

      {tab === 'realtime' && <RealTimeMonitorPanel />}

      {(tab === 'overview' || tab === 'analytics') && overview && (
        <div className="space-y-6">
          {/* Reference-Style KPI Row */}
          <div className="grid sm:grid-cols-2 lg:grid-cols-5 gap-4">
            <div className="card p-5">
              <div className="w-9 h-9 rounded-lg bg-[#3B82F6]/15 text-[#3B82F6] flex items-center justify-center mb-3">
                <Building2 className="w-5 h-5" />
              </div>
              <div className="text-2xl font-bold">{overview.companies.total}</div>
              <div className="text-xs text-slate-400 mt-1">Total Companies</div>
              <div className="text-[11px] text-[#22C55E] mt-1">{overview.companies.active} active</div>
            </div>
            <div className="card p-5">
              <div className="w-9 h-9 rounded-lg bg-[#22C55E]/15 text-[#22C55E] flex items-center justify-center mb-3">
                <ShieldCheck className="w-5 h-5" />
              </div>
              <div className="text-2xl font-bold">{overview.companies.active}</div>
              <div className="text-xs text-slate-400 mt-1">Active Tenants</div>
              <div className="text-[11px] text-amber-400 mt-1">{overview.companies.suspended} suspended</div>
            </div>
            <div className="card p-5">
              <div className="w-9 h-9 rounded-lg bg-[#8B5CF6]/15 text-[#8B5CF6] flex items-center justify-center mb-3">
                <Users className="w-5 h-5" />
              </div>
              <div className="text-2xl font-bold">{overview.users.total_agents}</div>
              <div className="text-xs text-slate-400 mt-1">Total Agents</div>
              <div className="text-[11px] text-slate-400 mt-1">{overview.users.total_users} total users</div>
            </div>
            <div className="card p-5">
              <div className="w-9 h-9 rounded-lg bg-[#F59E0B]/15 text-[#F59E0B] flex items-center justify-center mb-3">
                <PhoneCall className="w-5 h-5" />
              </div>
              <div className="text-2xl font-bold">{overview.calls?.calls_today ?? 0}</div>
              <div className="text-xs text-slate-400 mt-1">Total Calls Today</div>
              <div className="text-[11px] text-slate-400 mt-1">{overview.calls?.total_calls ?? 0} all-time</div>
            </div>
            <div className="card p-5">
              <div className="w-9 h-9 rounded-lg bg-[#3B82F6]/15 text-[#3B82F6] flex items-center justify-center mb-3">
                <Megaphone className="w-5 h-5" />
              </div>
              <div className="text-2xl font-bold">{overview.campaigns.total_campaigns}</div>
              <div className="text-xs text-slate-400 mt-1">Total Campaigns</div>
              <div className="text-[11px] text-[#22C55E] mt-1">{overview.campaigns.active_campaigns} active now</div>
            </div>
          </div>

          {/* Main Chart + Recent Activity (Reference Layout) */}
          <div className="grid lg:grid-cols-3 gap-6">
            <div className="lg:col-span-2 card p-5">
              <div className="flex items-center justify-between mb-4">
                <div>
                  <h3 className="font-semibold text-base">New Company Registrations</h3>
                  <p className="text-xs text-slate-400">Real database tenant signups by period</p>
                </div>
                <button onClick={() => setTab('companies')} className="text-xs text-[#A78BFA] hover:underline">
                  View all →
                </button>
              </div>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={overview.registration_trend || []}>
                    <defs>
                      <linearGradient id="purpleGlow" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#8B5CF6" stopOpacity={0.5} />
                        <stop offset="95%" stopColor="#8B5CF6" stopOpacity={0.0} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="#24304B" />
                    <XAxis dataKey="period" stroke="#94A3B8" fontSize={12} />
                    <YAxis stroke="#94A3B8" fontSize={12} allowDecimals={false} />
                    <Tooltip contentStyle={{ backgroundColor: '#111827', borderColor: '#24304B', borderRadius: 8 }} />
                    <Area type="monotone" dataKey="companies" stroke="#8B5CF6" strokeWidth={2.5} fill="url(#purpleGlow)" />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="card p-5 flex flex-col">
              <h3 className="font-semibold text-base mb-3">Recent Platform Activity</h3>
              <div className="space-y-2.5 flex-1 overflow-y-auto max-h-64">
                {(overview.recent_activity || []).length === 0 ? (
                  <p className="text-xs text-slate-400">No recent activity logged.</p>
                ) : (
                  overview.recent_activity.map((act: any) => (
                    <div key={act.id} className="flex items-start gap-2.5 text-xs p-2 rounded-lg bg-slate-50 dark:bg-[#111827]">
                      <span className="w-2 h-2 rounded-full bg-[#F59E0B] mt-1.5 shrink-0" />
                      <div className="min-w-0">
                        <div className="font-mono font-medium truncate">{act.action}</div>
                        <div className="text-slate-400 truncate">
                          {act.actor_email} • {new Date(act.created_at).toLocaleTimeString()}
                        </div>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>

          {/* Top Performing Companies Table */}
          <div className="card overflow-x-auto">
            <div className="p-5 border-b border-slate-200 dark:border-[#24304B] flex justify-between items-center">
              <div>
                <h3 className="font-semibold">Top Performing Companies</h3>
                <p className="text-xs text-slate-400">Ranked by call volume and active agent seats</p>
              </div>
              <button onClick={() => setTab('companies')} className="btn-secondary text-xs">Manage All</button>
            </div>
            <table className="w-full text-sm">
              <thead className="bg-slate-50 dark:bg-[#111827] text-left text-xs uppercase text-slate-400">
                <tr>
                  <th className="p-4">Company Name</th>
                  <th className="p-4">Users</th>
                  <th className="p-4">Agents</th>
                  <th className="p-4">Campaigns</th>
                  <th className="p-4">Total Calls</th>
                  <th className="p-4">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-[#24304B]">
                {(overview.top_companies || []).map((c: any) => (
                  <tr key={c.id} className="hover:bg-slate-50/60 dark:hover:bg-[#1E293B]/40">
                    <td className="p-4 flex items-center gap-3">
                      <div className="w-8 h-8 rounded-lg bg-[#8B5CF6]/20 text-[#A78BFA] font-bold text-xs flex items-center justify-center">
                        {c.name.slice(0, 2).toUpperCase()}
                      </div>
                      <div>
                        <div className="font-semibold">{c.name}</div>
                        <div className="text-xs text-slate-400">{c.slug}</div>
                      </div>
                    </td>
                    <td className="p-4">{c.users}</td>
                    <td className="p-4">{c.agents}</td>
                    <td className="p-4">{c.campaigns}</td>
                    <td className="p-4 font-mono">{c.calls}</td>
                    <td className="p-4">
                      <span className={`px-2.5 py-0.5 rounded-full text-xs font-medium ${
                        c.status === 'active' ? 'bg-[#22C55E]/15 text-[#22C55E]' : 'bg-[#EF4444]/15 text-[#EF4444]'
                      }`}>
                        {c.status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Bottom Quick Actions Bar (matching Reference) */}
          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <button onClick={() => setTab('companies')} className="card p-4 hover:border-[#8B5CF6] flex items-center justify-between text-sm font-medium transition">
              <span className="flex items-center gap-2.5"><Building2 className="w-4 h-4 text-[#3B82F6]" /> Manage Companies</span>
              <span className="text-slate-400">→</span>
            </button>
            <button onClick={() => setTab('register')} className="card p-4 hover:border-[#8B5CF6] flex items-center justify-between text-sm font-medium transition">
              <span className="flex items-center gap-2.5"><PlusCircle className="w-4 h-4 text-[#8B5CF6]" /> Register Company</span>
              <span className="text-slate-400">→</span>
            </button>
            <button onClick={() => setTab('config')} className="card p-4 hover:border-[#8B5CF6] flex items-center justify-between text-sm font-medium transition">
              <span className="flex items-center gap-2.5"><Settings className="w-4 h-4 text-[#F59E0B]" /> System Settings</span>
              <span className="text-slate-400">→</span>
            </button>
            <button onClick={() => setTab('health')} className="card p-4 hover:border-[#8B5CF6] flex items-center justify-between text-sm font-medium transition">
              <span className="flex items-center gap-2.5"><Activity className="w-4 h-4 text-[#22C55E]" /> System Health</span>
              <span className="text-slate-400">→</span>
            </button>
          </div>
        </div>
      )}

      {tab === 'companies' && (
        <div className="space-y-4">
          <div className="flex flex-wrap gap-3 justify-between">
            <input
              className="input max-w-xs"
              placeholder="Search companies by name or slug..."
              value={companySearch}
              onChange={(e) => setCompanySearch(e.target.value)}
            />
            <button onClick={() => setTab('register')} className="btn-primary text-xs">
              <PlusCircle className="w-4 h-4" /> Register New Company
            </button>
          </div>
          <div className="card overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 dark:bg-[#111827] text-left text-xs uppercase text-slate-400">
                <tr>
                  <th className="p-4">Company</th>
                  <th className="p-4">Status</th>
                  <th className="p-4">Users</th>
                  <th className="p-4">Agents</th>
                  <th className="p-4">Campaigns</th>
                  <th className="p-4">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-[#24304B]">
                {filteredCompanies.map((c) => (
                  <tr key={c.id}>
                    <td className="p-4">
                      <div className="font-semibold">{c.name}</div>
                      <div className="text-xs text-slate-400">{c.business_email} • {c.slug}</div>
                    </td>
                    <td className="p-4">
                      <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${
                        c.status === 'active' ? 'bg-[#22C55E]/15 text-[#22C55E]' :
                        c.status === 'suspended' ? 'bg-[#EF4444]/15 text-[#EF4444]' : 'bg-[#F59E0B]/15 text-[#F59E0B]'
                      }`}>
                        {c.status}
                      </span>
                    </td>
                    <td className="p-4">{c.usage.users}</td>
                    <td className="p-4">{c.usage.agents}</td>
                    <td className="p-4">{c.usage.campaigns}</td>
                    <td className="p-4 flex flex-wrap gap-1.5">
                      {c.status === 'pending' && (
                        <button onClick={() => companyAction(c.id, 'approve')} className="btn-primary text-xs py-1 px-2.5">Approve</button>
                      )}
                      {c.status !== 'suspended' ? (
                        <button onClick={() => companyAction(c.id, 'suspend')} className="btn-secondary text-xs py-1 px-2.5">Suspend</button>
                      ) : (
                        <button onClick={() => companyAction(c.id, 'activate')} className="btn-primary text-xs py-1 px-2.5">Activate</button>
                      )}
                      <button onClick={() => deleteCompany(c.id, c.slug)} className="btn-danger text-xs py-1 px-2.5">Delete</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === 'register' && (
        <form onSubmit={handleRegisterCompany} className="card p-6 max-w-2xl space-y-4">
          <h3 className="font-semibold text-base">Register New Company Tenant</h3>
          <div className="grid sm:grid-cols-2 gap-3">
            <input required className="input" placeholder="Company Name" value={newCompany.company_name} onChange={(e) => setNewCompany({ ...newCompany, company_name: e.target.value })} />
            <input required type="email" className="input" placeholder="Business Email" value={newCompany.business_email} onChange={(e) => setNewCompany({ ...newCompany, business_email: e.target.value })} />
            <input className="input" placeholder="Phone" value={newCompany.phone} onChange={(e) => setNewCompany({ ...newCompany, phone: e.target.value })} />
            <input className="input" placeholder="Country" value={newCompany.country} onChange={(e) => setNewCompany({ ...newCompany, country: e.target.value })} />
            <input required className="input" placeholder="Company Admin Name" value={newCompany.admin_full_name} onChange={(e) => setNewCompany({ ...newCompany, admin_full_name: e.target.value })} />
            <input required type="email" className="input" placeholder="Company Admin Email" value={newCompany.admin_email} onChange={(e) => setNewCompany({ ...newCompany, admin_email: e.target.value })} />
          </div>
          <input required type="password" minLength={8} className="input" placeholder="Admin Initial Password (8+ chars)" value={newCompany.admin_password} onChange={(e) => setNewCompany({ ...newCompany, admin_password: e.target.value })} />
          <button type="submit" className="btn-primary">Create Company Tenant</button>
        </form>
      )}

      {tab === 'recordings' && <CallRecordingsPanel role="super_admin" />}

      {tab === 'health' && overview && (
        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="card p-5">
            <div className="text-xs text-slate-400">PostgreSQL / Database</div>
            <div className="text-xl font-bold text-[#22C55E] mt-1">{overview.system_health.database}</div>
          </div>
          <div className="card p-5">
            <div className="text-xs text-slate-400">Redis Cache</div>
            <div className="text-xl font-bold mt-1">{overview.system_health.redis}</div>
          </div>
          <div className="card p-5">
            <div className="text-xs text-slate-400">Asterisk PBX</div>
            <div className={`text-xl font-bold mt-1 ${overview.system_health.asterisk.connected ? 'text-[#22C55E]' : 'text-[#F59E0B]'}`}>
              {overview.system_health.asterisk.connected ? 'Connected' : 'Disconnected'}
            </div>
            <div className="text-xs text-slate-400 mt-1">{overview.system_health.asterisk.error || 'ARI/AMI Online'}</div>
          </div>
          <div className="card p-5">
            <div className="text-xs text-slate-400">Active WebSockets</div>
            <div className="text-xl font-bold text-[#8B5CF6] mt-1">{overview.system_health.websockets.total_connections}</div>
          </div>
        </div>
      )}

      {tab === 'api' && (
        <div className="card p-6 space-y-4">
          <h3 className="font-semibold">Platform REST & WebSocket API Management</h3>
          <div className="grid sm:grid-cols-2 gap-4 text-xs">
            <div className="p-4 rounded-lg bg-slate-50 dark:bg-[#111827] space-y-1">
              <div className="font-semibold text-sm">REST API Base URL</div>
              <code className="text-[#A78BFA]">/api/v1</code>
              <p className="text-slate-400">JWT Bearer authentication + tenant isolation enforced on all routes.</p>
            </div>
            <div className="p-4 rounded-lg bg-slate-50 dark:bg-[#111827] space-y-1">
              <div className="font-semibold text-sm">Real-Time WebSocket Endpoint</div>
              <code className="text-[#A78BFA]">/ws?token=&lt;JWT&gt;</code>
              <p className="text-slate-400">Tenant-scoped live broadcasts for agent status, calls, and recordings.</p>
            </div>
          </div>
          <a href="/docs" target="_blank" rel="noreferrer" className="btn-primary text-xs">
            Open Interactive Swagger / OpenAPI Docs
          </a>
        </div>
      )}

      {tab === 'support' && (
        <div className="space-y-4">
          {tickets.map((t) => (
            <div key={t.id} className="card p-5 space-y-3">
              <div>
                <div className="font-semibold">{t.subject}</div>
                <div className="text-xs text-slate-400">Priority: {t.priority} • Status: {t.status}</div>
              </div>
              <p className="text-sm text-slate-300">{t.description}</p>
              <div className="space-y-1.5">
                {t.messages?.map((m: any) => (
                  <div key={m.id} className="text-xs p-2 rounded bg-slate-50 dark:bg-[#111827]">
                    <b>{m.author_role}:</b> {m.message}
                  </div>
                ))}
              </div>
              <div className="flex gap-2">
                <input
                  className="input"
                  placeholder="Write admin response..."
                  value={replyText[t.id] || ''}
                  onChange={(e) => setReplyText({ ...replyText, [t.id]: e.target.value })}
                />
                <button onClick={() => replyToTicket(t.id)} className="btn-primary shrink-0">Reply</button>
              </div>
            </div>
          ))}
        </div>
      )}

      {tab === 'announcements' && (
        <form onSubmit={sendAnnouncement} className="card p-6 max-w-xl space-y-4">
          <h3 className="font-semibold">Publish Platform Announcement / Maintenance Alert</h3>
          <select
            className="input"
            value={announcement.notification_type}
            onChange={(e) => setAnnouncement({ ...announcement, notification_type: e.target.value })}
          >
            <option value="announcement">System Announcement</option>
            <option value="maintenance">Maintenance Notification</option>
          </select>
          <input required className="input" placeholder="Title" value={announcement.title} onChange={(e) => setAnnouncement({ ...announcement, title: e.target.value })} />
          <textarea required rows={4} className="input" placeholder="Message to all tenants..." value={announcement.message} onChange={(e) => setAnnouncement({ ...announcement, message: e.target.value })} />
          <button type="submit" className="btn-primary">Broadcast Announcement</button>
        </form>
      )}

      {tab === 'audit' && (
        <div className="card overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-slate-50 dark:bg-[#111827] text-left uppercase text-slate-400">
              <tr>
                <th className="p-3">Time</th>
                <th className="p-3">Actor</th>
                <th className="p-3">Action</th>
                <th className="p-3">Resource</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-[#24304B]">
              {auditLogs.map((l) => (
                <tr key={l.id}>
                  <td className="p-3">{new Date(l.created_at).toLocaleString()}</td>
                  <td className="p-3">{l.actor_email || 'system'} ({l.actor_role})</td>
                  <td className="p-3 font-mono">{l.action}</td>
                  <td className="p-3">{l.resource_type} {l.resource_id?.slice(0, 8)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'config' && (
        <div className="grid sm:grid-cols-2 gap-4">
          {configs.map((c) => (
            <div key={c.key} className="card p-4 space-y-1">
              <div className="font-mono font-semibold text-sm text-[#A78BFA]">{c.key}</div>
              <div className="text-xs text-slate-400">{c.description}</div>
              <pre className="text-xs bg-slate-100 dark:bg-[#111827] p-2.5 rounded mt-2 overflow-x-auto">
                {JSON.stringify(c.value, null, 2)}
              </pre>
            </div>
          ))}
        </div>
      )}
    </Layout>
  );
};
