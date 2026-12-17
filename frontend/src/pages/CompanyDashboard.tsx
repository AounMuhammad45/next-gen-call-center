import React, { useEffect, useState } from 'react';
import {
  Activity,
  BarChart3,
  CreditCard,
  Download,
  FileAudio,
  LayoutDashboard,
  LifeBuoy,
  Megaphone,
  PhoneCall,
  Radio,
  Settings,
  ShieldAlert,
  Upload,
  Users,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { CallRecordingsPanel } from '../components/CallRecordingsPanel';
import { Layout, NavItem } from '../components/Layout';
import { RealTimeMonitorPanel } from '../components/RealTimeMonitorPanel';
import { VicidialProPanel } from '../components/VicidialProPanel';
import { useAuth } from '../context/AuthContext';
import { apiRequest, downloadFile } from '../lib/api';
import { copyToClipboard } from '../lib/clipboard';

export const CompanyDashboard: React.FC = () => {
  const { tenant } = useAuth();
  const [tab, setTab] = useState('overview');
  const [msg, setMsg] = useState('');
  const [overview, setOverview] = useState<any>(null);
  const [users, setUsers] = useState<any[]>([]);
  const [agents, setAgents] = useState<any[]>([]);
  const [campaigns, setCampaigns] = useState<any[]>([]);
  const [customers, setCustomers] = useState<any[]>([]);
  const [leads, setLeads] = useState<any[]>([]);
  const [sipProviders, setSipProviders] = useState<any[]>([]);
  const [extensions, setExtensions] = useState<any[]>([]);
  const [queues, setQueues] = useState<any[]>([]);
  const [ivrs, setIvrs] = useState<any[]>([]);
  const [telephonyStatus, setTelephonyStatus] = useState<any>(null);
  const [calls, setCalls] = useState<any[]>([]);
  const [recordings, setRecordings] = useState<any[]>([]);
  const [report, setReport] = useState<any>(null);
  const [granularity, setGranularity] = useState('daily');
  const [reportCampaignId, setReportCampaignId] = useState('');
  const [reportDirection, setReportDirection] = useState('');
  const [settings, setSettings] = useState<any>(null);
  const [supervisors, setSupervisors] = useState<any[]>([]);
  const [tickets, setTickets] = useState<any[]>([]);

  // Forms
  const [newUser, setNewUser] = useState({ full_name: '', agent_code: '', email: '', password: '', role: 'agent', skills: '' });
  const [newCamp, setNewCamp] = useState({ name: '', dialing_mode: 'preview', direction: 'outbound', caller_id: '', script: '' });
  const [newLead, setNewLead] = useState({ first_name: '', last_name: '', phone: '', email: '', campaign_id: '' });
  const [newSip, setNewSip] = useState({ name: '', host: '', port: 5060, transport: 'udp', username: '', password: '', verified_caller_id: '' });
  const [newExt, setNewExt] = useState({ extension_number: '', sip_secret: '', caller_id_name: '' });
  const [newQueue, setNewQueue] = useState({ name: '', extension: '', routing_strategy: 'round_robin' });
  const [newIvr, setNewIvr] = useState({ name: '', did_number: '', welcome_message: 'Thank you for calling. Press 1 for Sales.' });
  const [newTicket, setNewTicket] = useState({ subject: '', description: '', priority: 'medium' });

  const navItems: NavItem[] = [
    { id: 'overview', label: 'Company Overview', icon: <LayoutDashboard className="w-4 h-4" /> },
    { id: 'realtime', label: 'Real-Time Monitor', icon: <Activity className="w-4 h-4" /> },
    { id: 'vicidial_pro', label: 'VICIdial+ & AI Suite', icon: <ShieldAlert className="w-4 h-4" /> },
    { id: 'team', label: 'Users & Agents', icon: <Users className="w-4 h-4" /> },
    { id: 'campaigns', label: 'Campaigns & Dialer', icon: <Megaphone className="w-4 h-4" /> },
    { id: 'crm', label: 'CRM & Leads', icon: <Users className="w-4 h-4" /> },
    { id: 'telephony', label: 'SIP, Queues & IVR', icon: <Radio className="w-4 h-4" /> },
    { id: 'calls', label: 'Call History', icon: <PhoneCall className="w-4 h-4" /> },
    { id: 'recordings', label: 'Call Recordings', icon: <FileAudio className="w-4 h-4" /> },
    { id: 'reports', label: 'Reports & Analytics', icon: <BarChart3 className="w-4 h-4" /> },
    { id: 'settings', label: 'Company Settings', icon: <Settings className="w-4 h-4" /> },
    { id: 'support', label: 'Support Tickets', icon: <LifeBuoy className="w-4 h-4" /> },
  ];

  const loadData = async () => {
    try {
      const repParams = new URLSearchParams({ granularity });
      if (reportCampaignId) repParams.set('campaign_id', reportCampaignId);
      if (reportDirection) repParams.set('direction', reportDirection);

      const [ov, us, ag, sups, ca, cu, le, sp, ex, qu, iv, ts, cl, rc, rp, st, tk] = await Promise.all([
        apiRequest('/company/overview'),
        apiRequest('/company/users'),
        apiRequest('/company/agents'),
        apiRequest('/company/supervisors'),
        apiRequest('/campaigns'),
        apiRequest('/crm/customers'),
        apiRequest('/crm/leads'),
        apiRequest('/telephony/sip-providers'),
        apiRequest('/telephony/extensions'),
        apiRequest('/telephony/queues'),
        apiRequest('/telephony/ivrs'),
        apiRequest('/telephony/status'),
        apiRequest('/dialer/calls'),
        apiRequest('/dialer/recordings'),
        apiRequest(`/reports/analytics?${repParams.toString()}`),
        apiRequest('/company/settings'),
        apiRequest('/support/tickets'),
      ]);
      setOverview(ov);
      setUsers(us);
      setAgents(ag);
      setSupervisors(sups);
      setCampaigns(ca);
      setCustomers(cu);
      setLeads(le);
      setSipProviders(sp);
      setExtensions(ex);
      setQueues(qu);
      setIvrs(iv);
      setTelephonyStatus(ts);
      setCalls(cl);
      setRecordings(rc);
      setReport(rp);
      setSettings(st);
      setTickets(tk);
    } catch (e: any) {
      setMsg(e.message);
    }
  };

  useEffect(() => {
    loadData();
  }, [tab, granularity, reportCampaignId, reportDirection]);

  const [lastCreatedLink, setLastCreatedLink] = useState<{ label: string; role: string; url: string } | null>(null);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  const handleCopyLink = async (url: string, key: string, label: string) => {
    const ok = await copyToClipboard(url);
    if (ok) {
      setCopiedKey(key);
      setMsg(`Copied login link for ${label}: ${url}`);
      window.setTimeout(() => setCopiedKey((prev) => (prev === key ? null : prev)), 2500);
    } else {
      window.prompt('Copy this login link (Ctrl+C):', url);
    }
  };

  const buildUserLoginLink = (loginId?: string, isAgentId?: boolean) => {
    const qs = new URLSearchParams();
    if (loginId) qs.set(isAgentId ? 'agent_id' : 'email', loginId);
    if (tenant?.slug) qs.set('company', tenant.slug);
    const query = qs.toString();
    return `${window.location.origin}/${query ? `?${query}` : ''}`;
  };

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const isAgent = newUser.role === 'agent';
      const payload: any = {
        full_name: newUser.full_name.trim(),
        password: newUser.password,
        role: newUser.role,
        skills: newUser.skills ? newUser.skills.split(',').map((s) => s.trim()).filter(Boolean) : [],
      };
      if (isAgent) {
        payload.agent_code = newUser.agent_code.trim();
      } else {
        payload.email = newUser.email.trim().toLowerCase();
      }

      const created = await apiRequest('/company/users', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
      const loginKey = isAgent ? (created.agent_code || payload.agent_code) : created.email;
      const shareUrl = buildUserLoginLink(loginKey, isAgent);
      setLastCreatedLink({ label: loginKey, role: newUser.role, url: shareUrl });
      setNewUser({ full_name: '', agent_code: '', email: '', password: '', role: 'agent', skills: '' });
      setMsg(`${isAgent ? 'Agent' : 'User'} created! Share this login link with ${loginKey}.`);
      loadData();
    } catch (e: any) {
      setMsg(e.message);
    }
  };

  const handleCreateCampaign = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiRequest('/campaigns', { method: 'POST', body: JSON.stringify(newCamp) });
      setNewCamp({ name: '', dialing_mode: 'preview', direction: 'outbound', caller_id: '', script: '' });
      setMsg('Campaign created');
      loadData();
    } catch (e: any) {
      setMsg(e.message);
    }
  };

  const campaignAction = async (id: string, action: string) => {
    await apiRequest(`/campaigns/${id}/${action}`, { method: 'POST' });
    setMsg(`Campaign ${action} executed`);
    loadData();
  };

  const handleCreateLead = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiRequest('/crm/leads', {
        method: 'POST',
        body: JSON.stringify({ ...newLead, campaign_id: newLead.campaign_id || null }),
      });
      setNewLead({ first_name: '', last_name: '', phone: '', email: '', campaign_id: '' });
      setMsg('Lead created');
      loadData();
    } catch (e: any) {
      setMsg(e.message);
    }
  };

  const handleCsvUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const form = new FormData();
    form.append('file', file);
    const res = await apiRequest('/crm/leads/import-csv', { method: 'POST', body: form });
    setMsg(`CSV import complete: ${res.imported} imported, ${res.duplicates_skipped} duplicates skipped`);
    loadData();
  };

  const toggleDnc = async (customerId: string, current: boolean) => {
    await apiRequest(`/crm/customers/${customerId}`, {
      method: 'PATCH',
      body: JSON.stringify({ dnc_flag: !current, dnc_reason: !current ? 'Admin marked DNC' : null }),
    });
    loadData();
  };

  const handleCreateSip = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiRequest('/telephony/sip-providers', { method: 'POST', body: JSON.stringify(newSip) });
    setNewSip({ name: '', host: '', port: 5060, transport: 'udp', username: '', password: '', verified_caller_id: '' });
    setMsg('SIP Provider configured (credentials encrypted at rest)');
    loadData();
  };

  const handleCreateExt = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiRequest('/telephony/extensions', { method: 'POST', body: JSON.stringify(newExt) });
    setNewExt({ extension_number: '', sip_secret: '', caller_id_name: '' });
    setMsg('SIP Extension created');
    loadData();
  };

  const handleCreateQueue = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiRequest('/telephony/queues', { method: 'POST', body: JSON.stringify(newQueue) });
    setNewQueue({ name: '', extension: '', routing_strategy: 'round_robin' });
    setMsg('Inbound Call Queue created');
    loadData();
  };

  const handleCreateIvr = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiRequest('/telephony/ivrs', { method: 'POST', body: JSON.stringify(newIvr) });
    setNewIvr({ name: '', did_number: '', welcome_message: '' });
    setMsg('IVR configuration created');
    loadData();
  };

  const handleSaveSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiRequest('/company/settings', { method: 'PATCH', body: JSON.stringify(settings) });
    setMsg('Company settings & branding saved');
  };

  const handleCreateTicket = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiRequest('/support/tickets', { method: 'POST', body: JSON.stringify(newTicket) });
    setNewTicket({ subject: '', description: '', priority: 'medium' });
    setMsg('Support ticket submitted');
    loadData();
  };

  return (
    <Layout navItems={navItems} activeTab={tab} onSelectTab={setTab} title="Company Admin Dashboard">
      {msg && (
        <div className="mb-4 p-3 rounded-lg bg-blue-50 dark:bg-blue-950/40 border border-blue-200 dark:border-blue-900 text-blue-800 dark:text-blue-300 text-sm flex justify-between">
          <span>{msg}</span>
          <button onClick={() => setMsg('')} className="font-bold">×</button>
        </div>
      )}

      {tab === 'realtime' && <RealTimeMonitorPanel />}

      {tab === 'overview' && overview && (
        <div className="space-y-6">
          {/* Reference Dashboard 4 KPI Row */}
          <div className="grid sm:grid-cols-2 lg:grid-cols-5 gap-4">
            <div className="card p-5">
              <div className="text-xs text-slate-400">Active Agents</div>
              <div className="text-3xl font-bold mt-1">{overview.agents.total}</div>
              <div className="text-xs text-[#22C55E] mt-2">
                Ready: {overview.agents.ready} • On Call: {overview.agents.on_call}
              </div>
            </div>
            <div className="card p-5">
              <div className="text-xs text-slate-400">Total Campaigns</div>
              <div className="text-3xl font-bold text-[#8B5CF6] mt-1">{overview.campaigns.total}</div>
              <div className="text-xs text-[#22C55E] mt-2">{overview.campaigns.active} active now</div>
            </div>
            <div className="card p-5">
              <div className="text-xs text-slate-400">Monthly Calls</div>
              <div className="text-3xl font-bold text-[#3B82F6] mt-1">{overview.calls_month?.total ?? overview.calls_today.total}</div>
              <div className="text-xs text-slate-400 mt-2">Today: {overview.calls_today.total}</div>
            </div>
            <div className="card p-5">
              <div className="text-xs text-slate-400">Connected Calls</div>
              <div className="text-3xl font-bold text-[#22C55E] mt-1">{overview.calls_month?.connected ?? overview.calls_today.answered}</div>
              <div className="text-xs text-slate-400 mt-2">SLA: {overview.calls_month?.sla_percent ?? 100}%</div>
            </div>
            <div className="card p-5">
              <div className="text-xs text-slate-400">Missed Calls</div>
              <div className="text-3xl font-bold text-[#F59E0B] mt-1">{overview.calls_month?.missed ?? overview.calls_today.missed}</div>
              <div className="text-xs text-slate-400 mt-2">Leads: {overview.crm.leads}</div>
            </div>
          </div>

          {/* Middle Row: Campaign Analytics + Stacked Quick Actions (Reference Dashboard 4) */}
          <div className="grid lg:grid-cols-3 gap-6">
            <div className="lg:col-span-2 card p-5 space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="font-semibold">Company Performance & Active Campaigns</h3>
                  <p className="text-xs text-slate-400">Live status of your dialer campaigns</p>
                </div>
                <button onClick={() => setTab('campaigns')} className="text-xs text-[#A78BFA] hover:underline">Manage →</button>
              </div>
              <div className="space-y-2">
                {campaigns.length === 0 ? (
                  <p className="text-xs text-slate-400 py-4">No campaigns yet. Click "Create Campaign" in Quick Actions.</p>
                ) : (
                  campaigns.slice(0, 6).map((c) => (
                    <div key={c.id} className="p-3 rounded-lg bg-slate-50 dark:bg-[#111827] flex items-center justify-between text-xs">
                      <div>
                        <div className="font-semibold text-sm">{c.name}</div>
                        <div className="text-slate-400">Mode: {c.dialing_mode} • Leads: {c.total_leads} • Calls: {c.total_calls}</div>
                      </div>
                      <span className={`px-2.5 py-0.5 rounded-full font-semibold uppercase ${
                        c.status === 'active' ? 'bg-[#8B5CF6] text-white' : 'bg-slate-200 dark:bg-slate-800 text-slate-500'
                      }`}>
                        {c.status}
                      </span>
                    </div>
                  ))
                )}
              </div>
            </div>

            <div className="card p-5 space-y-2.5">
              <h3 className="font-semibold mb-2">Quick Actions</h3>
              <button onClick={() => setTab('team')} className="btn-primary w-full justify-start">
                <Users className="w-4 h-4" /> Add New Agent / Supervisor
              </button>
              <button onClick={() => setTab('campaigns')} className="btn-secondary w-full justify-start">
                <Megaphone className="w-4 h-4 text-[#8B5CF6]" /> Create Campaign
              </button>
              <button onClick={() => setTab('crm')} className="btn-secondary w-full justify-start">
                <Users className="w-4 h-4 text-[#3B82F6]" /> Add Customer / Import Leads
              </button>
              <button onClick={() => setTab('reports')} className="btn-secondary w-full justify-start">
                <BarChart3 className="w-4 h-4 text-[#22C55E]" /> View Reports & Export
              </button>
              <button onClick={() => setTab('telephony')} className="btn-secondary w-full justify-start">
                <Radio className="w-4 h-4 text-[#F59E0B]" /> Manage SIP Settings
              </button>
            </div>
          </div>

          {/* Bottom Row: Agent Status Breakdown + This Month Growth + Recent Activity */}
          <div className="grid md:grid-cols-3 gap-6">
            <div className="card p-5 space-y-3">
              <h3 className="font-semibold text-sm">Agent Status</h3>
              <div className="space-y-2 text-xs">
                {[
                  ['Ready', overview.agents.ready, 'bg-[#22C55E]'],
                  ['On Call', overview.agents.on_call, 'bg-[#8B5CF6]'],
                  ['Paused / Break', overview.agents.paused, 'bg-[#F59E0B]'],
                  ['Offline', overview.agents.offline, 'bg-slate-600'],
                ].map(([lbl, val, bg]: any) => (
                  <div key={lbl} className="flex justify-between items-center py-1 border-b border-slate-100 dark:border-[#24304B]">
                    <span className="text-slate-400">{lbl}</span>
                    <span className={`px-2 py-0.5 rounded-full text-white font-bold ${bg}`}>{val}</span>
                  </div>
                ))}
              </div>
            </div>

            <div className="card p-5 space-y-3">
              <h3 className="font-semibold text-sm">This Month Growth</h3>
              <div className="space-y-2 text-xs">
                <div className="flex justify-between py-1 border-b border-slate-100 dark:border-[#24304B]">
                  <span className="text-slate-400">New Customers</span>
                  <span className="text-[#22C55E] font-bold">+{overview.crm.new_customers_month ?? 0}</span>
                </div>
                <div className="flex justify-between py-1 border-b border-slate-100 dark:border-[#24304B]">
                  <span className="text-slate-400">New Leads</span>
                  <span className="text-[#3B82F6] font-bold">+{overview.crm.new_leads_month ?? 0}</span>
                </div>
                <div className="flex justify-between py-1">
                  <span className="text-slate-400">Asterisk PBX</span>
                  <span className={telephonyStatus?.connected ? 'text-[#22C55E] font-bold' : 'text-[#F59E0B] font-bold'}>
                    {telephonyStatus?.connected ? 'Connected' : 'Disconnected'}
                  </span>
                </div>
              </div>
            </div>

            <div className="card p-5 space-y-2">
              <h3 className="font-semibold text-sm">Recent Activity</h3>
              <div className="space-y-1.5 max-h-40 overflow-y-auto text-xs">
                {(overview.recent_activity || []).map((a: any) => (
                  <div key={a.id} className="p-2 rounded bg-slate-50 dark:bg-[#111827] flex justify-between gap-2">
                    <span className="font-mono truncate">{a.action}</span>
                    <span className="text-slate-400 shrink-0">{new Date(a.created_at).toLocaleTimeString()}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {tab === 'team' && (
        <div className="space-y-6">
          {/* Unified Single-Link Share Bar */}
          <div className="card p-4 border-[#8B5CF6]/40 flex flex-wrap items-center justify-between gap-3">
            <div className="min-w-0 flex-1">
              <div className="text-xs font-bold uppercase text-[#A78BFA]">Single Unified Login Link (Share with Agents & Supervisors)</div>
              <input
                readOnly
                onFocus={(e) => e.target.select()}
                className="input font-mono text-xs mt-1.5 py-1.5"
                value={buildUserLoginLink()}
              />
            </div>
            <button
              type="button"
              onClick={() => handleCopyLink(buildUserLoginLink(), 'company', 'Company Portal')}
              className="btn-primary text-xs py-2 shrink-0"
            >
              {copiedKey === 'company' ? 'Copied ✓' : 'Copy Company Login Link'}
            </button>
          </div>

          {lastCreatedLink && (
            <div className="card p-4 border-[#22C55E]/50 bg-[#22C55E]/10 flex flex-wrap items-center justify-between gap-3">
              <div className="min-w-0 flex-1">
                <div className="text-xs font-bold text-[#22C55E]">
                  New {lastCreatedLink.role.toUpperCase()} Ready — Share Direct Dialer Login Link ({lastCreatedLink.label})
                </div>
                <input
                  readOnly
                  onFocus={(e) => e.target.select()}
                  className="input font-mono text-xs mt-1.5 py-1.5"
                  value={lastCreatedLink.url}
                />
              </div>
              <div className="flex gap-2 shrink-0">
                <button
                  type="button"
                  onClick={() => handleCopyLink(lastCreatedLink.url, 'created', lastCreatedLink.label)}
                  className="btn-success text-xs py-2"
                >
                  {copiedKey === 'created' ? 'Copied ✓' : 'Copy Agent Link'}
                </button>
                <a href={lastCreatedLink.url} target="_blank" rel="noreferrer" className="btn-secondary text-xs py-2">
                  Open
                </a>
              </div>
            </div>
          )}

          <div className="grid lg:grid-cols-3 gap-6">
            <div className="lg:col-span-2 card overflow-x-auto">
              <div className="p-4 border-b border-slate-200 dark:border-slate-800 font-semibold text-sm">
                Company Users ({users.length})
              </div>
              <table className="w-full text-sm">
                <thead className="bg-slate-50 dark:bg-slate-800/60 text-left text-xs uppercase text-slate-500">
                  <tr>
                    <th className="p-3">Name</th>
                    <th className="p-3">Agent ID / Email</th>
                    <th className="p-3">Role</th>
                    <th className="p-3">Login Link</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                  {users.map((u) => {
                    const hasAgentId = Boolean(u.agent_code);
                    const loginKey = u.agent_code || u.email;
                    const rowUrl = buildUserLoginLink(loginKey, hasAgentId);
                    return (
                      <tr key={u.id}>
                        <td className="p-3 font-medium">{u.full_name}</td>
                        <td className="p-3 text-xs font-mono">
                          {u.agent_code ? (
                            <span className="px-2 py-0.5 rounded bg-[#8B5CF6]/20 text-[#A78BFA] font-semibold">
                              {u.agent_code}
                            </span>
                          ) : (
                            u.email
                          )}
                        </td>
                        <td className="p-3 uppercase text-xs font-semibold text-[#A78BFA]">{u.role}</td>
                        <td className="p-3">
                          <button
                            type="button"
                            onClick={() => handleCopyLink(rowUrl, u.id, u.full_name)}
                            className={copiedKey === u.id ? 'btn-success text-xs py-1 px-2.5' : 'btn-secondary text-xs py-1 px-2.5'}
                          >
                            {copiedKey === u.id ? 'Copied ✓' : 'Copy Link'}
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <form onSubmit={handleCreateUser} className="card p-5 space-y-3">
              <h3 className="font-semibold">
                {newUser.role === 'agent' ? 'Add Agent' : 'Add Supervisor / Admin'}
              </h3>
              <select className="input" value={newUser.role} onChange={(e) => setNewUser({ ...newUser, role: e.target.value })}>
                <option value="agent">Agent</option>
                <option value="supervisor">Supervisor</option>
                <option value="company_admin">Company Admin</option>
              </select>
              <div>
                <label className="text-xs font-semibold text-slate-400 block mb-1">
                  {newUser.role === 'agent' ? 'Agent Name' : 'Full Name'}
                </label>
                <input
                  required
                  className="input"
                  placeholder={newUser.role === 'agent' ? 'e.g. Ali Khan' : 'Full Name'}
                  value={newUser.full_name}
                  onChange={(e) => setNewUser({ ...newUser, full_name: e.target.value })}
                />
              </div>
              {newUser.role === 'agent' ? (
                <div>
                  <label className="text-xs font-semibold text-slate-400 block mb-1">Agent ID</label>
                  <input
                    required
                    minLength={2}
                    className="input font-mono"
                    placeholder="e.g. AGT-101 or 1001"
                    value={newUser.agent_code}
                    onChange={(e) => setNewUser({ ...newUser, agent_code: e.target.value })}
                  />
                </div>
              ) : (
                <div>
                  <label className="text-xs font-semibold text-slate-400 block mb-1">Email</label>
                  <input
                    required
                    type="email"
                    className="input"
                    placeholder="supervisor@company.com"
                    value={newUser.email}
                    onChange={(e) => setNewUser({ ...newUser, email: e.target.value })}
                  />
                </div>
              )}
              <div>
                <label className="text-xs font-semibold text-slate-400 block mb-1">
                  {newUser.role === 'agent' ? 'Agent Password' : 'Password'}
                </label>
                <input
                  required
                  type="password"
                  minLength={6}
                  className="input"
                  placeholder="Password (6+ chars)"
                  value={newUser.password}
                  onChange={(e) => setNewUser({ ...newUser, password: e.target.value })}
                />
              </div>
              <button type="submit" className="btn-primary w-full">
                {newUser.role === 'agent' ? 'Add Agent & Generate Link' : 'Create User'}
              </button>
            </form>
          </div>

          {/* Agent Supervisor & SIP Extension Assignment */}
          <div className="card overflow-x-auto">
            <div className="p-4 border-b border-slate-200 dark:border-slate-800 font-semibold text-sm">
              Agent Assignments (Supervisor & SIP Extension)
            </div>
            <table className="w-full text-sm">
              <thead className="bg-slate-50 dark:bg-slate-800/60 text-left text-xs uppercase text-slate-500">
                <tr>
                  <th className="p-3">Agent</th>
                  <th className="p-3">Status</th>
                  <th className="p-3">Assigned Supervisor</th>
                  <th className="p-3">SIP Extension</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                {agents.map((a) => (
                  <tr key={a.id}>
                    <td className="p-3 font-medium">{a.full_name}</td>
                    <td className="p-3 uppercase text-xs">{a.status}</td>
                    <td className="p-3">
                      <select
                        className="input py-1 text-xs"
                        value={a.supervisor_id || ''}
                        onChange={async (e) => {
                          await apiRequest(`/company/agents/${a.id}`, {
                            method: 'PATCH',
                            body: JSON.stringify({ supervisor_id: e.target.value || null }),
                          });
                          setMsg(`Updated supervisor for ${a.full_name}`);
                          loadData();
                        }}
                      >
                        <option value="">Unassigned</option>
                        {supervisors.map((s) => (
                          <option key={s.id} value={s.id}>{s.full_name}</option>
                        ))}
                      </select>
                    </td>
                    <td className="p-3">
                      <select
                        className="input py-1 text-xs"
                        value={a.sip_extension_id || ''}
                        onChange={async (e) => {
                          await apiRequest(`/company/agents/${a.id}`, {
                            method: 'PATCH',
                            body: JSON.stringify({ sip_extension_id: e.target.value || null }),
                          });
                          setMsg(`Assigned SIP extension to ${a.full_name}`);
                          loadData();
                        }}
                      >
                        <option value="">No Extension</option>
                        {extensions.map((ext) => (
                          <option key={ext.id} value={ext.id}>Ext {ext.extension_number} ({ext.sip_username})</option>
                        ))}
                      </select>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === 'campaigns' && (
        <div className="grid lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2 space-y-3">
            {campaigns.map((c) => (
              <div key={c.id} className="card p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                <div>
                  <div className="flex items-center gap-2">
                    <h4 className="font-bold">{c.name}</h4>
                    <span className="px-2 py-0.5 rounded-full text-xs bg-blue-100 text-blue-700 uppercase">{c.dialing_mode}</span>
                    <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${
                      c.status === 'active' ? 'bg-emerald-100 text-emerald-700' :
                      c.status === 'emergency_stopped' ? 'bg-red-100 text-red-700' : 'bg-slate-100 text-slate-700'
                    }`}>
                      {c.status}
                    </span>
                  </div>
                  <div className="text-xs text-slate-500 mt-1">
                    Leads: {c.total_leads} • Calls: {c.total_calls} • Hours: {c.calling_hours_start}-{c.calling_hours_end} ({c.schedule_timezone})
                  </div>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  <button onClick={() => campaignAction(c.id, 'activate')} className="btn-primary text-xs py-1 px-2.5">Activate</button>
                  <button onClick={() => campaignAction(c.id, 'pause')} className="btn-secondary text-xs py-1 px-2.5">Pause</button>
                  <button onClick={() => campaignAction(c.id, 'stop')} className="btn-secondary text-xs py-1 px-2.5">Stop</button>
                  <button onClick={() => campaignAction(c.id, 'emergency-stop')} className="btn-danger text-xs py-1 px-2.5">
                    <ShieldAlert className="w-3.5 h-3.5" /> Emergency Stop
                  </button>
                </div>
              </div>
            ))}
          </div>
          <form onSubmit={handleCreateCampaign} className="card p-5 space-y-3">
            <h3 className="font-semibold">Create Campaign</h3>
            <input required className="input" placeholder="Campaign Name" value={newCamp.name} onChange={(e) => setNewCamp({ ...newCamp, name: e.target.value })} />
            <select className="input" value={newCamp.dialing_mode} onChange={(e) => setNewCamp({ ...newCamp, dialing_mode: e.target.value })}>
              <option value="manual">Manual Dialer</option>
              <option value="preview">Preview Dialer</option>
              <option value="progressive">Progressive Dialer</option>
              <option value="predictive">Predictive Dialer (Conservative)</option>
            </select>
            <input className="input" placeholder="Verified Caller ID (+1555...)" value={newCamp.caller_id} onChange={(e) => setNewCamp({ ...newCamp, caller_id: e.target.value })} />
            <textarea rows={3} className="input" placeholder="Agent Call Script..." value={newCamp.script} onChange={(e) => setNewCamp({ ...newCamp, script: e.target.value })} />
            <button type="submit" className="btn-primary w-full">Create Campaign</button>
          </form>
        </div>
      )}

      {tab === 'crm' && (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex gap-2">
              <label className="btn-secondary cursor-pointer">
                <Upload className="w-4 h-4" /> Import Leads CSV
                <input type="file" accept=".csv" className="hidden" onChange={handleCsvUpload} />
              </label>
              <button onClick={() => downloadFile('/crm/leads/export-csv', 'leads_export.csv')} className="btn-secondary">
                <Download className="w-4 h-4" /> Export Leads CSV
              </button>
            </div>
          </div>

          <div className="grid lg:grid-cols-3 gap-6">
            <div className="lg:col-span-2 card overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-slate-50 dark:bg-slate-800/60 text-left text-xs uppercase text-slate-500">
                  <tr>
                    <th className="p-3">Customer</th>
                    <th className="p-3">Phone</th>
                    <th className="p-3">Status</th>
                    <th className="p-3">Consent / DNC</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                  {leads.map((l) => (
                    <tr key={l.id}>
                      <td className="p-3 font-medium">{l.customer_name}</td>
                      <td className="p-3 font-mono">{l.phone}</td>
                      <td className="p-3">{l.status}</td>
                      <td className="p-3">
                        <button
                          onClick={() => toggleDnc(l.customer_id, l.dnc_flag)}
                          className={`px-2 py-0.5 rounded text-xs font-medium ${
                            l.dnc_flag ? 'bg-red-100 text-red-700' : 'bg-emerald-100 text-emerald-700'
                          }`}
                        >
                          {l.dnc_flag ? 'DNC Active' : `Consent: ${l.consent_status}`}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <form onSubmit={handleCreateLead} className="card p-5 space-y-3">
              <h3 className="font-semibold">Add Lead / Customer</h3>
              <input required className="input" placeholder="First Name" value={newLead.first_name} onChange={(e) => setNewLead({ ...newLead, first_name: e.target.value })} />
              <input className="input" placeholder="Last Name" value={newLead.last_name} onChange={(e) => setNewLead({ ...newLead, last_name: e.target.value })} />
              <input required className="input" placeholder="Phone (+15551234567)" value={newLead.phone} onChange={(e) => setNewLead({ ...newLead, phone: e.target.value })} />
              <input type="email" className="input" placeholder="Email" value={newLead.email} onChange={(e) => setNewLead({ ...newLead, email: e.target.value })} />
              <select className="input" value={newLead.campaign_id} onChange={(e) => setNewLead({ ...newLead, campaign_id: e.target.value })}>
                <option value="">Unassigned Campaign</option>
                {campaigns.map((c) => (
                  <option key={c.id} value={c.id}>{c.name}</option>
                ))}
              </select>
              <button type="submit" className="btn-primary w-full">Save Lead</button>
            </form>
          </div>
        </div>
      )}

      {tab === 'telephony' && (
        <div className="grid lg:grid-cols-2 gap-6">
          <div className="card p-5 space-y-4">
            <h3 className="font-semibold">Authorized SIP Trunks ({sipProviders.length})</h3>
            {sipProviders.map((p) => (
              <div key={p.id} className="p-3 rounded-lg bg-slate-50 dark:bg-slate-800 text-xs flex justify-between">
                <div>
                  <div className="font-bold">{p.name}</div>
                  <div>{p.host}:{p.port} ({p.transport.toUpperCase()}) • CallerID: {p.verified_caller_id}</div>
                </div>
                <span className="text-emerald-600 font-medium">Encrypted</span>
              </div>
            ))}
            <form onSubmit={handleCreateSip} className="space-y-2 pt-3 border-t border-slate-200 dark:border-slate-800">
              <input required className="input" placeholder="Trunk Name" value={newSip.name} onChange={(e) => setNewSip({ ...newSip, name: e.target.value })} />
              <div className="grid grid-cols-2 gap-2">
                <input required className="input" placeholder="SIP Host" value={newSip.host} onChange={(e) => setNewSip({ ...newSip, host: e.target.value })} />
                <input required className="input" placeholder="Verified Caller ID" value={newSip.verified_caller_id} onChange={(e) => setNewSip({ ...newSip, verified_caller_id: e.target.value })} />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <input required className="input" placeholder="SIP Username" value={newSip.username} onChange={(e) => setNewSip({ ...newSip, username: e.target.value })} />
                <input required type="password" className="input" placeholder="SIP Password" value={newSip.password} onChange={(e) => setNewSip({ ...newSip, password: e.target.value })} />
              </div>
              <button type="submit" className="btn-primary w-full">Add SIP Provider</button>
            </form>
          </div>

          <div className="card p-5 space-y-4">
            <h3 className="font-semibold">WebRTC SIP Extensions ({extensions.length})</h3>
            {extensions.map((e) => (
              <div key={e.id} className="p-3 rounded-lg bg-slate-50 dark:bg-slate-800 text-xs flex justify-between">
                <div>
                  <b>Ext {e.extension_number}</b> — {e.sip_username} ({e.transport.toUpperCase()})
                </div>
                <span>{e.status}</span>
              </div>
            ))}
            <form onSubmit={handleCreateExt} className="space-y-2 pt-3 border-t border-slate-200 dark:border-slate-800">
              <div className="grid grid-cols-2 gap-2">
                <input required className="input" placeholder="Ext # (e.g. 1001)" value={newExt.extension_number} onChange={(e) => setNewExt({ ...newExt, extension_number: e.target.value })} />
                <input required type="password" minLength={8} className="input" placeholder="SIP Secret (8+)" value={newExt.sip_secret} onChange={(e) => setNewExt({ ...newExt, sip_secret: e.target.value })} />
              </div>
              <button type="submit" className="btn-primary w-full">Create WebRTC Extension</button>
            </form>
          </div>

          <div className="card p-5 space-y-4">
            <h3 className="font-semibold">Inbound Call Queues ({queues.length})</h3>
            {queues.map((q) => (
              <div key={q.id} className="p-3 rounded-lg bg-slate-50 dark:bg-slate-800 text-xs flex items-center justify-between gap-2">
                <div>
                  <b>{q.name}</b> • Strategy: {q.routing_strategy} • Hours: {q.business_hours_start}-{q.business_hours_end}
                </div>
                <button
                  type="button"
                  onClick={async () => {
                    const caller = window.prompt('Enter incoming caller phone number:', '+14089310889');
                    if (!caller) return;
                    try {
                      const res = await apiRequest('/dialer/inbound/route', {
                        method: 'POST',
                        body: JSON.stringify({ queue_id: q.id, caller_number: caller }),
                      });
                      setMsg(
                        res.routed_agent_id
                          ? `Inbound call from ${caller} routed to READY agent (Status: ${res.status})!`
                          : `Inbound call ${res.status} (${res.routing_reason}). Make sure an agent is set to READY.`
                      );
                      loadData();
                    } catch (e: any) {
                      setMsg(e.message);
                    }
                  }}
                  className="btn-success text-[11px] py-1 px-2.5 shrink-0"
                >
                  Route Inbound Call
                </button>
              </div>
            ))}
            <form onSubmit={handleCreateQueue} className="space-y-2 pt-3 border-t border-slate-200 dark:border-slate-800">
              <input required className="input" placeholder="Queue Name" value={newQueue.name} onChange={(e) => setNewQueue({ ...newQueue, name: e.target.value })} />
              <select className="input" value={newQueue.routing_strategy} onChange={(e) => setNewQueue({ ...newQueue, routing_strategy: e.target.value })}>
                <option value="round_robin">Round Robin</option>
                <option value="least_recent">Least Recently Used</option>
                <option value="skill_based">Skill-Based Routing</option>
                <option value="ring_all">Ring All</option>
              </select>
              <button type="submit" className="btn-primary w-full">Create Queue</button>
            </form>
          </div>

          <div className="card p-5 space-y-4">
            <h3 className="font-semibold">IVR Menus ({ivrs.length})</h3>
            {ivrs.map((i) => (
              <div key={i.id} className="p-3 rounded-lg bg-slate-50 dark:bg-slate-800 text-xs">
                <b>{i.name}</b> ({i.did_number || 'No DID'}) — {i.welcome_message}
              </div>
            ))}
            <form onSubmit={handleCreateIvr} className="space-y-2 pt-3 border-t border-slate-200 dark:border-slate-800">
              <input required className="input" placeholder="IVR Name" value={newIvr.name} onChange={(e) => setNewIvr({ ...newIvr, name: e.target.value })} />
              <input className="input" placeholder="DID Number" value={newIvr.did_number} onChange={(e) => setNewIvr({ ...newIvr, did_number: e.target.value })} />
              <textarea required className="input" rows={2} placeholder="Welcome Message" value={newIvr.welcome_message} onChange={(e) => setNewIvr({ ...newIvr, welcome_message: e.target.value })} />
              <button type="submit" className="btn-primary w-full">Create IVR</button>
            </form>
          </div>
        </div>
      )}

      {tab === 'calls' && (
        <div className="space-y-6">
          <div className="card overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 dark:bg-slate-800/60 text-left text-xs uppercase text-slate-500">
                <tr>
                  <th className="p-3">Time</th>
                  <th className="p-3">Direction</th>
                  <th className="p-3">Caller ID</th>
                  <th className="p-3">Destination</th>
                  <th className="p-3">Status</th>
                  <th className="p-3">Duration</th>
                  <th className="p-3">Disposition</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                {calls.map((c) => (
                  <tr key={c.id}>
                    <td className="p-3 text-xs">{new Date(c.created_at).toLocaleString()}</td>
                    <td className="p-3 uppercase text-xs">{c.direction}</td>
                    <td className="p-3 font-mono text-xs">{c.caller_id}</td>
                    <td className="p-3 font-mono text-xs">{c.destination}</td>
                    <td className="p-3">{c.status}</td>
                    <td className="p-3">{c.duration_seconds}s</td>
                    <td className="p-3">{c.disposition || '-'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="card p-5">
            <h3 className="font-semibold mb-2">Authorized Call Recordings ({recordings.length})</h3>
            {recordings.length === 0 ? (
              <p className="text-xs text-slate-500">No call recordings stored yet.</p>
            ) : (
              <div className="space-y-2">
                {recordings.map((r) => (
                  <div key={r.id} className="p-2.5 rounded bg-slate-50 dark:bg-slate-800 text-xs flex justify-between">
                    <span>{r.file_name} ({r.duration_seconds}s)</span>
                    <span className="text-slate-500">Consent Verified: {r.consent_verified ? 'Yes' : 'No'}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {tab === 'recordings' && (
        <CallRecordingsPanel role="company_admin" agents={agents} campaigns={campaigns} />
      )}

      {tab === 'reports' && report && (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap gap-2">
              {['daily', 'weekly', 'monthly'].map((g) => (
                <button
                  key={g}
                  onClick={() => setGranularity(g)}
                  className={granularity === g ? 'btn-primary capitalize' : 'btn-secondary capitalize'}
                >
                  {g}
                </button>
              ))}
              <select className="input w-auto text-xs" value={reportCampaignId} onChange={(e) => setReportCampaignId(e.target.value)}>
                <option value="">All Campaigns</option>
                {campaigns.map((c) => (
                  <option key={c.id} value={c.id}>{c.name}</option>
                ))}
              </select>
              <select className="input w-auto text-xs" value={reportDirection} onChange={(e) => setReportDirection(e.target.value)}>
                <option value="">Inbound & Outbound</option>
                <option value="inbound">Inbound Only</option>
                <option value="outbound">Outbound Only</option>
              </select>
            </div>
            <div className="flex gap-2">
              <button onClick={() => downloadFile(`/reports/export/csv?granularity=${granularity}`, 'report.csv')} className="btn-secondary">
                <Download className="w-4 h-4" /> Export CSV
              </button>
              <button onClick={() => downloadFile(`/reports/export/pdf?granularity=${granularity}`, 'report.pdf')} className="btn-primary">
                <Download className="w-4 h-4" /> Export PDF
              </button>
            </div>
          </div>

          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="card p-4">
              <div className="text-xs text-slate-500">Total Calls</div>
              <div className="text-2xl font-bold">{report.summary.total_calls}</div>
            </div>
            <div className="card p-4">
              <div className="text-xs text-slate-500">Answer Rate</div>
              <div className="text-2xl font-bold text-emerald-600">{report.summary.answer_rate_percent}%</div>
            </div>
            <div className="card p-4">
              <div className="text-xs text-slate-500">Avg Duration</div>
              <div className="text-2xl font-bold">{report.summary.average_duration_seconds}s</div>
            </div>
            <div className="card p-4">
              <div className="text-xs text-slate-500">Lead Conversion</div>
              <div className="text-2xl font-bold text-blue-600">{report.summary.lead_conversion_rate_percent}%</div>
            </div>
          </div>

          <div className="card p-5 h-80">
            <h3 className="font-semibold mb-4">Call Volume Trend ({granularity})</h3>
            <ResponsiveContainer width="100%" height="85%">
              <BarChart data={report.time_series}>
                <CartesianGrid strokeDasharray="3 3" stroke="#33415533" />
                <XAxis dataKey="period" />
                <YAxis />
                <Tooltip />
                <Legend />
                <Bar dataKey="answered" fill="#2563eb" name="Answered" />
                <Bar dataKey="missed" fill="#f59e0b" name="Missed" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}

      {tab === 'settings' && settings && (
        <form onSubmit={handleSaveSettings} className="card p-6 max-w-2xl space-y-4">
          <h3 className="font-semibold">Company Settings & Custom Branding</h3>
          <div className="grid sm:grid-cols-2 gap-3">
            <div>
              <label className="text-xs font-semibold">Legal Company Name</label>
              <input className="input mt-1" value={settings.legal_name || ''} onChange={(e) => setSettings({ ...settings, legal_name: e.target.value })} />
            </div>
            <div>
              <label className="text-xs font-semibold">Brand Display Name</label>
              <input className="input mt-1" value={settings.brand_display_name || ''} onChange={(e) => setSettings({ ...settings, brand_display_name: e.target.value })} />
            </div>
            <div>
              <label className="text-xs font-semibold">Default Verified Caller ID</label>
              <input className="input mt-1" value={settings.default_caller_id || ''} onChange={(e) => setSettings({ ...settings, default_caller_id: e.target.value })} />
            </div>
            <div>
              <label className="text-xs font-semibold">Recording Retention (Days)</label>
              <input type="number" className="input mt-1" value={settings.recording_retention_days || 90} onChange={(e) => setSettings({ ...settings, recording_retention_days: Number(e.target.value) })} />
            </div>
            <div>
              <label className="text-xs font-semibold">Company Default Theme</label>
              <select
                className="input mt-1"
                value={settings.default_theme || 'system'}
                onChange={(e) => setSettings({ ...settings, default_theme: e.target.value })}
              >
                <option value="light">Light Mode</option>
                <option value="dark">Dark Mode</option>
                <option value="night">Night Mode (Low-Glare)</option>
                <option value="system">System Default</option>
              </select>
            </div>
          </div>
          <button type="submit" className="btn-primary">Save Company Settings</button>
        </form>
      )}

      {tab === 'vicidial_pro' && (
        <VicidialProPanel campaigns={campaigns} calls={calls} recordings={recordings} />
      )}

      {tab === 'support' && (
        <div className="grid lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2 space-y-3">
            {tickets.map((t) => (
              <div key={t.id} className="card p-4 space-y-1">
                <div className="font-semibold">{t.subject}</div>
                <div className="text-xs text-slate-500">Priority: {t.priority} • Status: {t.status}</div>
                <p className="text-sm mt-1">{t.description}</p>
              </div>
            ))}
          </div>
          <form onSubmit={handleCreateTicket} className="card p-5 space-y-3">
            <h3 className="font-semibold">Open Support Ticket</h3>
            <input required className="input" placeholder="Subject" value={newTicket.subject} onChange={(e) => setNewTicket({ ...newTicket, subject: e.target.value })} />
            <select className="input" value={newTicket.priority} onChange={(e) => setNewTicket({ ...newTicket, priority: e.target.value })}>
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
              <option value="urgent">Urgent</option>
            </select>
            <textarea required rows={4} className="input" placeholder="Describe the issue..." value={newTicket.description} onChange={(e) => setNewTicket({ ...newTicket, description: e.target.value })} />
            <button type="submit" className="btn-primary w-full">Submit Ticket</button>
          </form>
        </div>
      )}
    </Layout>
  );
};
