import React, { useEffect, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  BarChart3,
  FileAudio,
  LayoutDashboard,
  Megaphone,
  PhoneCall,
  Radio,
  ShieldAlert,
  TrendingUp,
  Users,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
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

const STATUS_STYLE: Record<string, string> = {
  ready: 'bg-[#22C55E] text-white',
  on_call: 'bg-[#8B5CF6] text-white',
  pause: 'bg-[#F59E0B] text-white',
  break: 'bg-[#F59E0B] text-white',
  offline: 'bg-slate-600 text-slate-100',
};

export const SupervisorDashboard: React.FC = () => {
  const { tenant, lastWsEvent } = useAuth();
  const [tab, setTab] = useState('wallboard');
  const [overview, setOverview] = useState<any>(null);
  const [agents, setAgents] = useState<any[]>([]);
  const [campaigns, setCampaigns] = useState<any[]>([]);
  const [queues, setQueues] = useState<any[]>([]);
  const [calls, setCalls] = useState<any[]>([]);
  const [report, setReport] = useState<any>(null);
  const [msg, setMsg] = useState('');

  const navItems: NavItem[] = [
    { id: 'wallboard', label: 'Live Wallboard', icon: <LayoutDashboard className="w-4 h-4" /> },
    { id: 'realtime', label: 'Real-Time Monitor', icon: <Activity className="w-4 h-4" /> },
    { id: 'vicidial_pro', label: 'VICIdial+ & AI Suite', icon: <ShieldAlert className="w-4 h-4" /> },
    { id: 'agents', label: 'Agent Monitoring', icon: <Users className="w-4 h-4" /> },
    { id: 'campaigns', label: 'Campaigns', icon: <Megaphone className="w-4 h-4" /> },
    { id: 'calls', label: 'Active & Call History', icon: <PhoneCall className="w-4 h-4" /> },
    { id: 'queues', label: 'Call Queues', icon: <Radio className="w-4 h-4" /> },
    { id: 'recordings', label: 'Call Recordings', icon: <FileAudio className="w-4 h-4" /> },
    { id: 'sla', label: 'SLA & Performance', icon: <TrendingUp className="w-4 h-4" /> },
    { id: 'reports', label: 'Team Reports', icon: <BarChart3 className="w-4 h-4" /> },
  ];

  const loadData = async () => {
    try {
      const [ov, ag, ca, qu, cl, rp] = await Promise.all([
        apiRequest('/company/overview'),
        apiRequest('/company/agents'),
        apiRequest('/campaigns'),
        apiRequest('/telephony/queues'),
        apiRequest('/dialer/calls'),
        apiRequest('/reports/analytics'),
      ]);
      setOverview(ov);
      setAgents(ag);
      setCampaigns(ca);
      setQueues(qu);
      setCalls(cl);
      setReport(rp);
    } catch (e: any) {
      setMsg(e.message);
    }
  };

  useEffect(() => {
    loadData();
  }, [tab]);

  useEffect(() => {
    if (
      lastWsEvent?.event === 'agent.status' ||
      lastWsEvent?.event === 'campaign.status' ||
      lastWsEvent?.event === 'call.started' ||
      lastWsEvent?.event === 'call.event'
    ) {
      loadData();
    }
  }, [lastWsEvent]);

  const setAgentStatus = async (agentId: string, status: string) => {
    await apiRequest(`/company/agents/${agentId}/status`, {
      method: 'POST',
      body: JSON.stringify({ status }),
    });
    setMsg(`Agent status updated to ${status.toUpperCase()}`);
    loadData();
  };

  const campaignAction = async (id: string, action: string) => {
    await apiRequest(`/campaigns/${id}/${action}`, { method: 'POST' });
    setMsg(`Campaign ${action} executed`);
    loadData();
  };

  const donutData = overview
    ? [
        { name: 'Ready', value: overview.agents.ready, color: '#22C55E' },
        { name: 'On Call', value: overview.agents.on_call, color: '#8B5CF6' },
        { name: 'Break/Pause', value: overview.agents.paused, color: '#F59E0B' },
        { name: 'Offline', value: overview.agents.offline, color: '#475569' },
      ].filter((d) => d.value > 0)
    : [];

  const wallboardAgents = overview?.wallboard || [];

  return (
    <Layout navItems={navItems} activeTab={tab} onSelectTab={setTab} title="Supervisor — Real-Time Operations Wallboard">
      {msg && (
        <div className="mb-4 p-3 rounded-xl bg-[#8B5CF6]/15 border border-[#8B5CF6]/40 text-sm flex justify-between">
          <span>{msg}</span>
          <button onClick={() => setMsg('')} className="font-bold">×</button>
        </div>
      )}

      {tab === 'realtime' && <RealTimeMonitorPanel />}

      {tab === 'wallboard' && overview && (
        <div className="space-y-6">
          {/* Reference Dashboard 2: Live Wallboard + Supervisor View + Agent Performance */}
          <div className="grid lg:grid-cols-12 gap-5">
            {/* Left 8 cols: Live Agent Wallboard Grid */}
            <div className="lg:col-span-8 card p-5 space-y-4">
              <div className="flex items-center justify-between">
                <h3 className="font-semibold flex items-center gap-2">
                  <Activity className="w-4 h-4 text-[#22C55E]" /> Live Agent Wallboard ({wallboardAgents.length})
                </h3>
                <div className="flex gap-2 text-xs">
                  <span className="px-2 py-0.5 rounded-full bg-[#22C55E]/15 text-[#22C55E] font-medium">
                    Ready: {overview.agents.ready}
                  </span>
                  <span className="px-2 py-0.5 rounded-full bg-[#8B5CF6]/15 text-[#A78BFA] font-medium">
                    Busy: {overview.agents.on_call}
                  </span>
                  <span className="px-2 py-0.5 rounded-full bg-[#F59E0B]/15 text-[#F59E0B] font-medium">
                    Break: {overview.agents.paused}
                  </span>
                </div>
              </div>

              {wallboardAgents.length === 0 ? (
                <div className="text-xs text-slate-400 py-8 text-center">No agents configured in this company yet.</div>
              ) : (
                <div className="grid sm:grid-cols-2 md:grid-cols-3 gap-3">
                  {wallboardAgents.map((a: any) => (
                    <div
                      key={a.id}
                      className="p-3.5 rounded-xl bg-slate-50 dark:bg-[#111827] border border-slate-200 dark:border-[#24304B] flex flex-col items-center text-center space-y-2"
                    >
                      <span className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase ${STATUS_STYLE[a.status] || 'bg-slate-600 text-white'}`}>
                        {a.status.replace('_', ' ')}
                      </span>
                      <div className="w-12 h-12 rounded-full bg-gradient-to-br from-[#8B5CF6] to-[#3B82F6] text-white font-bold flex items-center justify-center text-sm shadow">
                        {a.full_name.split(' ').map((n: string) => n[0]).join('').slice(0, 2).toUpperCase()}
                      </div>
                      <div>
                        <div className="font-semibold text-sm">{a.full_name}</div>
                        <div className="text-[11px] text-slate-400 truncate max-w-[150px]">{a.current_campaign}</div>
                      </div>
                      <div className="text-[11px] text-slate-400 flex gap-3">
                        <span>Calls: <b className="text-slate-200 dark:text-white">{a.calls_handled}</b></span>
                        <span>AHT: <b className="text-slate-200 dark:text-white">{a.avg_handle_seconds}s</b></span>
                      </div>
                      <div className="flex gap-1 pt-1">
                        <button onClick={() => setAgentStatus(a.id, 'ready')} className="px-2 py-0.5 rounded bg-[#22C55E]/20 hover:bg-[#22C55E] text-[#22C55E] hover:text-white text-[10px] font-medium transition">Ready</button>
                        <button onClick={() => setAgentStatus(a.id, 'break')} className="px-2 py-0.5 rounded bg-[#F59E0B]/20 hover:bg-[#F59E0B] text-[#F59E0B] hover:text-white text-[10px] font-medium transition">Break</button>
                        <button onClick={() => setAgentStatus(a.id, 'offline')} className="px-2 py-0.5 rounded bg-slate-700/40 hover:bg-slate-600 text-slate-300 text-[10px] font-medium transition">Off</button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Right 4 cols: Team Overview Donut + Top Agent Cards */}
            <div className="lg:col-span-4 space-y-4">
              <div className="card p-5">
                <h3 className="font-semibold text-sm mb-2">Team Overview</h3>
                <div className="flex items-center gap-4">
                  <div className="w-28 h-28 shrink-0">
                    <ResponsiveContainer width="100%" height="100%">
                      <PieChart>
                        <Pie data={donutData.length ? donutData : [{ name: 'None', value: 1, color: '#334155' }]} dataKey="value" innerRadius={28} outerRadius={46} stroke="none">
                          {(donutData.length ? donutData : [{ color: '#334155' }]).map((entry, idx) => (
                            <Cell key={idx} fill={entry.color} />
                          ))}
                        </Pie>
                      </PieChart>
                    </ResponsiveContainer>
                  </div>
                  <div className="space-y-1 text-xs flex-1">
                    <div>Total Agents: <b>{overview.agents.total}</b></div>
                    <div className="text-[#22C55E]">Available: <b>{overview.agents.ready}</b></div>
                    <div className="text-[#A78BFA]">Active Calls: <b>{overview.calls_today.active}</b></div>
                    <div className="text-[#F59E0B]">Waiting Calls: <b>{overview.calls_today.waiting}</b></div>
                    <div className="text-[#EF4444]">Missed Today: <b>{overview.calls_today.missed}</b></div>
                  </div>
                </div>
              </div>

              <div className="card p-5 space-y-3">
                <h3 className="font-semibold text-sm">Individual Agent Performance</h3>
                <div className="space-y-2.5 max-h-56 overflow-y-auto">
                  {wallboardAgents.slice(0, 4).map((a: any) => (
                    <div key={a.id} className="p-2.5 rounded-lg bg-slate-50 dark:bg-[#111827] flex items-center justify-between text-xs">
                      <div className="flex items-center gap-2.5">
                        <div className="w-8 h-8 rounded-full bg-[#8B5CF6]/20 text-[#A78BFA] font-bold flex items-center justify-center">
                          {a.full_name.slice(0, 2).toUpperCase()}
                        </div>
                        <div>
                          <div className="font-semibold">{a.full_name}</div>
                          <div className="text-[11px] text-slate-400">Answered: {a.answered_calls} • Missed: {a.missed_calls}</div>
                        </div>
                      </div>
                      <div className="text-right font-mono">
                        <div className="font-bold">{a.calls_handled}</div>
                        <div className="text-[10px] text-slate-400">{a.avg_handle_seconds}s AHT</div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>

          {/* Bottom 3-Column Analytics Row (SLA Tracking, Campaign Comparison, Call Trend) */}
          <div className="grid lg:grid-cols-3 gap-5">
            <div className="card p-5 flex flex-col justify-between">
              <div>
                <h3 className="font-semibold text-sm">SLA Tracking</h3>
                <div className="text-4xl font-bold text-[#22C55E] mt-3">
                  {overview.calls_month?.sla_percent ?? 100}%
                </div>
                <div className="text-xs text-slate-400 mt-1">30-Day Call Answer Compliance</div>
              </div>
              <div className="mt-4 pt-3 border-t border-slate-200 dark:border-[#24304B] flex items-center justify-between text-xs">
                <span className="flex items-center gap-1.5 text-[#F59E0B]">
                  <AlertTriangle className="w-4 h-4" /> Missed Calls (30d): <b>{overview.calls_month?.missed ?? 0}</b>
                </span>
                <span className="text-slate-400">Waiting: {overview.calls_today.waiting}</span>
              </div>
            </div>

            <div className="card p-5">
              <h3 className="font-semibold text-sm mb-3">Campaign Performance Comparison</h3>
              <div className="h-44">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={report?.campaign_performance || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#24304B" />
                    <XAxis dataKey="campaign_name" stroke="#94A3B8" fontSize={10} />
                    <YAxis stroke="#94A3B8" fontSize={10} allowDecimals={false} />
                    <Tooltip contentStyle={{ backgroundColor: '#111827', borderColor: '#24304B', borderRadius: 8 }} />
                    <Bar dataKey="total_calls" fill="#3B82F6" name="Total Calls" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="answered_calls" fill="#8B5CF6" name="Answered" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="card p-5">
              <h3 className="font-semibold text-sm mb-3">Daily Call Volume Trend</h3>
              <div className="h-44">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={report?.time_series || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#24304B" />
                    <XAxis dataKey="period" stroke="#94A3B8" fontSize={10} />
                    <YAxis stroke="#94A3B8" fontSize={10} allowDecimals={false} />
                    <Tooltip contentStyle={{ backgroundColor: '#111827', borderColor: '#24304B', borderRadius: 8 }} />
                    <Line type="monotone" dataKey="answered" stroke="#3B82F6" strokeWidth={2.5} dot={{ r: 3 }} name="Answered" />
                    <Line type="monotone" dataKey="total" stroke="#8B5CF6" strokeWidth={2} dot={{ r: 2 }} name="Total" />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>
        </div>
      )}

      {tab === 'agents' && (
        <div className="space-y-4">
          <div className="card p-4 border-[#8B5CF6]/40 flex flex-wrap items-center justify-between gap-3">
            <div className="min-w-0">
              <div className="text-xs font-bold uppercase text-[#A78BFA]">Single Unified Login Link</div>
              <div className="text-xs font-mono text-slate-300 truncate mt-0.5">
                {`${window.location.origin}/${tenant?.slug ? `?company=${tenant.slug}` : ''}`}
              </div>
            </div>
            <button
              type="button"
              onClick={async () => {
                const url = `${window.location.origin}/${tenant?.slug ? `?company=${tenant.slug}` : ''}`;
                const ok = await copyToClipboard(url);
                if (ok) setMsg(`Login link copied: ${url}`);
                else window.prompt('Copy this login link (Ctrl+C):', url);
              }}
              className="btn-primary text-xs py-1.5"
            >
              Copy Agent Login Link
            </button>
          </div>
          <div className="card overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 dark:bg-[#111827] text-left text-xs uppercase text-slate-400">
              <tr>
                <th className="p-3">Agent</th>
                <th className="p-3">Status</th>
                <th className="p-3">Extension</th>
                <th className="p-3">Skills</th>
                <th className="p-3">Manage Availability</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-[#24304B]">
              {agents.map((a) => (
                <tr key={a.id}>
                  <td className="p-3">
                    <div className="font-semibold">{a.full_name}</div>
                    <div className="text-xs text-slate-400">{a.email}</div>
                  </td>
                  <td className="p-3">
                    <span className={`px-2.5 py-0.5 rounded-full text-xs font-medium uppercase ${STATUS_STYLE[a.status] || 'bg-slate-600 text-white'}`}>
                      {a.status}
                    </span>
                  </td>
                  <td className="p-3 font-mono">{a.sip_extension || '-'}</td>
                  <td className="p-3 text-xs">{(a.skills || []).join(', ') || '-'}</td>
                  <td className="p-3 flex gap-1.5">
                    <button onClick={() => setAgentStatus(a.id, 'ready')} className="btn-success text-xs py-1 px-2">Ready</button>
                    <button onClick={() => setAgentStatus(a.id, 'break')} className="btn-secondary text-xs py-1 px-2">Break</button>
                    <button onClick={() => setAgentStatus(a.id, 'offline')} className="btn-danger text-xs py-1 px-2">Offline</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        </div>
      )}

      {tab === 'campaigns' && (
        <div className="space-y-3">
          {campaigns.map((c) => (
            <div key={c.id} className="card p-5 flex flex-wrap items-center justify-between gap-4">
              <div>
                <div className="flex items-center gap-2">
                  <h4 className="font-bold">{c.name}</h4>
                  <span className="px-2 py-0.5 rounded-full text-xs bg-[#8B5CF6]/20 text-[#A78BFA] uppercase">{c.dialing_mode}</span>
                  <span className="text-xs uppercase font-semibold text-[#22C55E]">{c.status}</span>
                </div>
                <div className="text-xs text-slate-400 mt-1">
                  Leads: {c.total_leads} • Calls: {c.total_calls}
                </div>
              </div>
              <div className="flex gap-2">
                <button onClick={() => campaignAction(c.id, 'activate')} className="btn-primary text-xs py-1.5">Resume</button>
                <button onClick={() => campaignAction(c.id, 'pause')} className="btn-secondary text-xs py-1.5">Pause</button>
                <button onClick={() => campaignAction(c.id, 'emergency-stop')} className="btn-danger text-xs py-1.5">
                  <ShieldAlert className="w-3.5 h-3.5" /> Emergency Stop
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {tab === 'calls' && (
        <div className="card overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 dark:bg-[#111827] text-left text-xs uppercase text-slate-400">
              <tr>
                <th className="p-3">Time</th>
                <th className="p-3">Direction</th>
                <th className="p-3">Destination</th>
                <th className="p-3">Status</th>
                <th className="p-3">Duration</th>
                <th className="p-3">Disposition</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-[#24304B]">
              {calls.map((c) => (
                <tr key={c.id}>
                  <td className="p-3 text-xs">{new Date(c.created_at).toLocaleString()}</td>
                  <td className="p-3 uppercase text-xs">{c.direction}</td>
                  <td className="p-3 font-mono text-xs">{c.destination}</td>
                  <td className="p-3">{c.status}</td>
                  <td className="p-3">{c.duration_seconds}s</td>
                  <td className="p-3">{c.disposition || '-'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'queues' && (
        <div className="grid md:grid-cols-2 gap-4">
          {queues.map((q) => (
            <div key={q.id} className="card p-5">
              <h4 className="font-bold">{q.name}</h4>
              <div className="text-xs text-slate-400 mt-1">
                Strategy: {q.routing_strategy} • Max Wait: {q.max_wait_seconds}s • Hours: {q.business_hours_start}-{q.business_hours_end}
              </div>
            </div>
          ))}
        </div>
      )}

      {tab === 'vicidial_pro' && (
        <VicidialProPanel campaigns={campaigns} calls={calls} />
      )}

      {tab === 'recordings' && (
        <CallRecordingsPanel role="supervisor" agents={agents} campaigns={campaigns} />
      )}

      {(tab === 'sla' || tab === 'reports') && report && (
        <div className="space-y-5">
          <div className="flex justify-end gap-2">
            <button onClick={() => downloadFile('/reports/export/csv', 'team_report.csv')} className="btn-secondary text-xs">Export CSV</button>
            <button onClick={() => downloadFile('/reports/export/pdf', 'team_report.pdf')} className="btn-primary text-xs">Export PDF</button>
          </div>
          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="card p-4">
              <div className="text-xs text-slate-400">Team Total Calls</div>
              <div className="text-2xl font-bold">{report.summary.total_calls}</div>
            </div>
            <div className="card p-4">
              <div className="text-xs text-slate-400">Answer Rate / SLA</div>
              <div className="text-2xl font-bold text-[#22C55E]">{report.summary.answer_rate_percent}%</div>
            </div>
            <div className="card p-4">
              <div className="text-xs text-slate-400">Avg Duration</div>
              <div className="text-2xl font-bold">{report.summary.average_duration_seconds}s</div>
            </div>
            <div className="card p-4">
              <div className="text-xs text-slate-400">Lead Conversion</div>
              <div className="text-2xl font-bold text-[#8B5CF6]">{report.summary.lead_conversion_rate_percent}%</div>
            </div>
          </div>
        </div>
      )}
    </Layout>
  );
};
