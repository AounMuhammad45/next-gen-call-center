import React, { useEffect, useState } from 'react';
import {
  Bot,
  CloudUpload,
  ExternalLink,
  Layers,
  MessageSquare,
  PauseCircle,
  PhoneForwarded,
  RefreshCw,
  RotateCcw,
  Sparkles,
  Trash2,
  Voicemail,
} from 'lucide-react';
import { apiRequest } from '../lib/api';

interface VicidialProPanelProps {
  campaigns: any[];
  calls?: any[];
  recordings?: any[];
}

export const VicidialProPanel: React.FC<VicidialProPanelProps> = ({
  campaigns,
  calls = [],
  recordings = [],
}) => {
  const [sub, setSub] = useState<'lists' | 'callerids' | 'pause' | 'amd' | 'aiqa' | 'messages'>('lists');
  const [msg, setMsg] = useState('');

  // Lists, Hopper & Recycle
  const [lists, setLists] = useState<any[]>([]);
  const [selectedCampId, setSelectedCampId] = useState<string>('');
  const [hopper, setHopper] = useState<any>(null);
  const [recycleRules, setRecycleRules] = useState<any[]>([]);
  const [newList, setNewList] = useState({ list_code: '', name: '', campaign_id: '' });
  const [newRule, setNewRule] = useState({ campaign_id: '', disposition_code: 'NO_ANSWER', attempt_delay_minutes: 120, max_recycle_attempts: 4 });

  // Caller ID Pool
  const [callerIds, setCallerIds] = useState<any[]>([]);
  const [newCid, setNewCid] = useState({ phone_number: '', label: '', area_code: '', state_region: '', daily_cap: 100 });
  const [testDest, setTestDest] = useState('');
  const [testCidRes, setTestCidRes] = useState<any>(null);

  // Pause Codes
  const [pauseCodes, setPauseCodes] = useState<any[]>([]);
  const [pauseSummary, setPauseSummary] = useState<any>(null);
  const [newPause, setNewPause] = useState({ code: '', name: '', billable: false, max_duration_minutes: 15 });

  // AMD, Wrap-up, Voicemail Drops & Rebuttals
  const [campConfig, setCampConfig] = useState<any>(null);
  const [vmDrops, setVmDrops] = useState<any[]>([]);
  const [newVm, setNewVm] = useState({ name: '', audio_file_name: '', audio_url: '', duration_seconds: 15 });

  // AI QA & S3
  const [qaList, setQaList] = useState<any[]>([]);
  const [s3Status, setS3Status] = useState<any>(null);
  const [qaCallId, setQaCallId] = useState('');
  const [qaNotes, setQaNotes] = useState('');

  // WhatsApp / SMS Templates
  const [templates, setTemplates] = useState<any[]>([]);
  const [msgLogs, setMsgLogs] = useState<any[]>([]);
  const [newTpl, setNewTpl] = useState({ name: '', channel: 'whatsapp', category: 'follow_up', body: '' });

  useEffect(() => {
    if (!selectedCampId && campaigns.length > 0) {
      setSelectedCampId(campaigns[0].id);
      setNewList((prev) => ({ ...prev, campaign_id: prev.campaign_id || campaigns[0].id }));
      setNewRule((prev) => ({ ...prev, campaign_id: prev.campaign_id || campaigns[0].id }));
    }
  }, [campaigns]);

  const loadAll = async () => {
    try {
      const [ls, rr, cids, pcs, ps, vms, qas, s3, tpls, mlogs] = await Promise.all([
        apiRequest('/vicidial/lists').catch(() => []),
        apiRequest('/vicidial/recycle-rules').catch(() => []),
        apiRequest('/vicidial/caller-ids').catch(() => []),
        apiRequest('/vicidial/pause-codes').catch(() => []),
        apiRequest('/vicidial/pause-logs/summary').catch(() => null),
        apiRequest('/vicidial/voicemail-drops').catch(() => []),
        apiRequest('/vicidial/qa').catch(() => []),
        apiRequest('/vicidial/s3/status').catch(() => null),
        apiRequest('/vicidial/message-templates').catch(() => []),
        apiRequest('/vicidial/messages/logs').catch(() => []),
      ]);
      setLists(ls);
      setRecycleRules(rr);
      setCallerIds(cids);
      setPauseCodes(pcs);
      setPauseSummary(ps);
      setVmDrops(vms);
      setQaList(qas);
      setS3Status(s3);
      setTemplates(tpls);
      setMsgLogs(mlogs);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  useEffect(() => {
    if (!selectedCampId) return;
    apiRequest(`/vicidial/hopper/${selectedCampId}`).then(setHopper).catch(() => {});
    apiRequest(`/vicidial/campaigns/${selectedCampId}/config`).then(setCampConfig).catch(() => {});
  }, [selectedCampId]);

  const flash = (text: string) => {
    setMsg(text);
    window.setTimeout(() => setMsg(''), 5000);
  };

  return (
    <div className="space-y-5">
      {/* Header + Wallboard Shortcut */}
      <div className="card p-4 flex flex-wrap items-center justify-between gap-3 border-violet-500/40">
        <div>
          <h2 className="font-bold text-base flex items-center gap-2">
            <Sparkles className="w-5 h-5 text-violet-400" />
            VICIdial+ & Next-Gen Dialer Suite
          </h2>
          <p className="text-xs text-slate-400">
            Lists & Hopper • Auto Recycling • Local Presence Caller IDs • Pause Codes • AMD & VM Drop • AI QA • S3 Cloud • WhatsApp/SMS
          </p>
        </div>
        <div className="flex items-center gap-2">
          <a
            href="/wallboard"
            target="_blank"
            rel="noreferrer"
            className="btn-primary text-xs px-3 py-2 flex items-center gap-1.5"
          >
            <ExternalLink className="w-3.5 h-3.5" /> Open Live TV Wallboard
          </a>
          <button onClick={loadAll} className="btn-secondary text-xs px-3 py-2 flex items-center gap-1">
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </button>
        </div>
      </div>

      {msg && (
        <div className="p-3 rounded-lg bg-emerald-500/15 border border-emerald-500/40 text-emerald-300 text-xs font-medium">
          {msg}
        </div>
      )}

      {/* Sub-navigation */}
      <div className="flex flex-wrap gap-2">
        {[
          { id: 'lists', label: 'Lists, Hopper & Recycle', icon: <Layers className="w-3.5 h-3.5" /> },
          { id: 'callerids', label: 'Caller ID & Local Presence', icon: <PhoneForwarded className="w-3.5 h-3.5" /> },
          { id: 'pause', label: 'Pause Codes & Reports', icon: <PauseCircle className="w-3.5 h-3.5" /> },
          { id: 'amd', label: 'AMD, Wrap-up & VM Drops', icon: <Voicemail className="w-3.5 h-3.5" /> },
          { id: 'aiqa', label: 'AI QA & S3 Cloud Storage', icon: <Bot className="w-3.5 h-3.5" /> },
          { id: 'messages', label: 'WhatsApp & SMS Templates', icon: <MessageSquare className="w-3.5 h-3.5" /> },
        ].map((item) => (
          <button
            key={item.id}
            onClick={() => setSub(item.id as any)}
            className={`px-3 py-2 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition ${
              sub === item.id ? 'bg-violet-600 text-white' : 'bg-slate-800/70 text-slate-300 hover:bg-slate-700'
            }`}
          >
            {item.icon} {item.label}
          </button>
        ))}
      </div>

      {/* 1. LISTS, HOPPER & AUTO RECYCLING */}
      {sub === 'lists' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div className="card p-4 space-y-4">
            <h3 className="font-bold text-sm">Lead Lists (VICIdial List Management)</h3>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              <input
                className="input text-xs"
                placeholder="List Code (e.g. L101)"
                value={newList.list_code}
                onChange={(e) => setNewList({ ...newList, list_code: e.target.value })}
              />
              <input
                className="input text-xs"
                placeholder="List Name"
                value={newList.name}
                onChange={(e) => setNewList({ ...newList, name: e.target.value })}
              />
              <select
                className="input text-xs"
                value={newList.campaign_id}
                onChange={(e) => setNewList({ ...newList, campaign_id: e.target.value })}
              >
                <option value="">-- Campaign --</option>
                {campaigns.map((c) => (
                  <option key={c.id} value={c.id}>{c.name}</option>
                ))}
              </select>
            </div>
            <button
              className="btn-primary text-xs px-3 py-1.5"
              onClick={async () => {
                try {
                  await apiRequest('/vicidial/lists', { method: 'POST', body: JSON.stringify(newList) });
                  setNewList({ list_code: '', name: '', campaign_id: selectedCampId });
                  flash('Lead list created.');
                  loadAll();
                } catch (e: any) {
                  flash(e.message);
                }
              }}
            >
              Create Lead List
            </button>

            <div className="space-y-2 max-h-72 overflow-y-auto">
              {lists.map((ll) => (
                <div key={ll.id} className="p-3 rounded-lg bg-slate-900/60 border border-slate-800 flex flex-wrap items-center justify-between gap-2 text-xs">
                  <div>
                    <div className="font-bold">{ll.list_code} — {ll.name}</div>
                    <div className="text-slate-400">
                      Total: {ll.total_leads} • Dialed: {ll.dialed_leads} • Remaining: {ll.remaining_leads} • Resets: {ll.reset_count}
                    </div>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <button
                      className="px-2 py-1 rounded bg-blue-600/20 text-blue-300 hover:bg-blue-600/30"
                      onClick={async () => {
                        const res = await apiRequest(`/vicidial/lists/${ll.id}/assign-leads`, {
                          method: 'POST',
                          body: JSON.stringify({ include_unassigned_campaign_leads: true }),
                        });
                        flash(`Assigned ${res.added} campaign leads to ${ll.list_code}.`);
                        loadAll();
                      }}
                    >
                      Attach Leads
                    </button>
                    <button
                      className="px-2 py-1 rounded bg-amber-600/20 text-amber-300 hover:bg-amber-600/30 flex items-center gap-1"
                      onClick={async () => {
                        const res = await apiRequest(`/vicidial/lists/${ll.id}/reset`, { method: 'POST' });
                        flash(`List reset: ${res.reset_leads} leads ready to redial.`);
                        loadAll();
                      }}
                    >
                      <RotateCcw className="w-3 h-3" /> Reset
                    </button>
                    <button
                      className={`px-2 py-1 rounded ${ll.is_active ? 'bg-emerald-600/20 text-emerald-300' : 'bg-slate-700 text-slate-300'}`}
                      onClick={async () => {
                        await apiRequest(`/vicidial/lists/${ll.id}`, {
                          method: 'PATCH',
                          body: JSON.stringify({ is_active: !ll.is_active }),
                        });
                        loadAll();
                      }}
                    >
                      {ll.is_active ? 'Active' : 'Paused'}
                    </button>
                  </div>
                </div>
              ))}
              {lists.length === 0 && <div className="text-xs text-slate-400">No lead lists yet. Create one above.</div>}
            </div>
          </div>

          <div className="space-y-5">
            {/* Campaign Hopper */}
            <div className="card p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="font-bold text-sm">Campaign Lead Hopper ({hopper?.count ?? 0} Ready)</h3>
                <select
                  className="input text-xs w-auto py-1"
                  value={selectedCampId}
                  onChange={(e) => setSelectedCampId(e.target.value)}
                >
                  {campaigns.map((c) => (
                    <option key={c.id} value={c.id}>{c.name}</option>
                  ))}
                </select>
              </div>
              <div className="flex gap-2">
                <button
                  className="btn-primary text-xs px-3 py-1.5"
                  onClick={async () => {
                    if (!selectedCampId) return;
                    const res = await apiRequest(`/vicidial/hopper/${selectedCampId}/load`, { method: 'POST' });
                    flash(`Hopper loaded: +${res.loaded} leads (Total Ready: ${res.hopper_ready}).`);
                    apiRequest(`/vicidial/hopper/${selectedCampId}`).then(setHopper);
                  }}
                >
                  Load Hopper Now
                </button>
                <button
                  className="btn-secondary text-xs px-3 py-1.5"
                  onClick={async () => {
                    if (!selectedCampId) return;
                    const res = await apiRequest(`/vicidial/hopper/${selectedCampId}`, { method: 'DELETE' });
                    flash(`Hopper flushed (${res.flushed} cleared).`);
                    apiRequest(`/vicidial/hopper/${selectedCampId}`).then(setHopper);
                  }}
                >
                  Flush Hopper
                </button>
              </div>
              <div className="max-h-40 overflow-y-auto space-y-1 text-xs">
                {(hopper?.entries || []).slice(0, 15).map((e: any) => (
                  <div key={e.id} className="flex justify-between p-2 rounded bg-slate-900/50 border border-slate-800/70">
                    <span>{e.customer_name || 'Lead'} ({e.phone})</span>
                    <span className="text-slate-400">{e.list_name} • P{e.priority}</span>
                  </div>
                ))}
              </div>
            </div>

            {/* Auto Lead Recycling Rules */}
            <div className="card p-4 space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="font-bold text-sm">Auto Lead Recycling Rules</h3>
                <button
                  className="px-2.5 py-1 rounded bg-emerald-600/20 text-emerald-300 text-xs font-semibold"
                  onClick={async () => {
                    const res = await apiRequest('/vicidial/recycle-rules/run', { method: 'POST' });
                    flash(`Recycling complete: ${res.recycled_leads} leads recycled.`);
                  }}
                >
                  Run Recycle Now
                </button>
              </div>
              <div className="grid grid-cols-3 gap-2">
                <input
                  className="input text-xs"
                  placeholder="Disposition (NO_ANSWER)"
                  value={newRule.disposition_code}
                  onChange={(e) => setNewRule({ ...newRule, disposition_code: e.target.value })}
                />
                <input
                  type="number"
                  className="input text-xs"
                  placeholder="Delay mins"
                  value={newRule.attempt_delay_minutes}
                  onChange={(e) => setNewRule({ ...newRule, attempt_delay_minutes: Number(e.target.value) })}
                />
                <input
                  type="number"
                  className="input text-xs"
                  placeholder="Max attempts"
                  value={newRule.max_recycle_attempts}
                  onChange={(e) => setNewRule({ ...newRule, max_recycle_attempts: Number(e.target.value) })}
                />
              </div>
              <button
                className="btn-primary text-xs px-3 py-1.5"
                onClick={async () => {
                  if (!selectedCampId) return;
                  await apiRequest('/vicidial/recycle-rules', {
                    method: 'POST',
                    body: JSON.stringify({ ...newRule, campaign_id: selectedCampId }),
                  });
                  flash('Recycle rule added.');
                  loadAll();
                }}
              >
                Add Recycle Rule
              </button>
              <div className="space-y-1.5 text-xs">
                {recycleRules.map((r) => (
                  <div key={r.id} className="flex items-center justify-between p-2 rounded bg-slate-900/50 border border-slate-800">
                    <span>
                      <strong>{r.disposition_code}</strong> → retry after {r.attempt_delay_minutes}m (max {r.max_recycle_attempts}x)
                    </span>
                    <button
                      onClick={async () => {
                        await apiRequest(`/vicidial/recycle-rules/${r.id}`, { method: 'DELETE' });
                        loadAll();
                      }}
                      className="text-red-400 hover:text-red-300"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* 2. CALLER ID ROTATION & LOCAL PRESENCE */}
      {sub === 'callerids' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          <div className="lg:col-span-2 card p-4 space-y-4">
            <h3 className="font-bold text-sm">Caller ID Pool & Spam Rotation</h3>
            <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
              <input className="input text-xs" placeholder="+14155550100" value={newCid.phone_number} onChange={(e) => setNewCid({ ...newCid, phone_number: e.target.value })} />
              <input className="input text-xs" placeholder="Area Code (415)" value={newCid.area_code} onChange={(e) => setNewCid({ ...newCid, area_code: e.target.value })} />
              <input className="input text-xs" placeholder="State/Region" value={newCid.state_region} onChange={(e) => setNewCid({ ...newCid, state_region: e.target.value })} />
              <input className="input text-xs" placeholder="Label" value={newCid.label} onChange={(e) => setNewCid({ ...newCid, label: e.target.value })} />
              <input type="number" className="input text-xs" placeholder="Daily Cap" value={newCid.daily_cap} onChange={(e) => setNewCid({ ...newCid, daily_cap: Number(e.target.value) })} />
            </div>
            <button
              className="btn-primary text-xs px-3 py-1.5"
              onClick={async () => {
                try {
                  await apiRequest('/vicidial/caller-ids', { method: 'POST', body: JSON.stringify(newCid) });
                  setNewCid({ phone_number: '', label: '', area_code: '', state_region: '', daily_cap: 100 });
                  flash('Caller ID added to rotation pool.');
                  loadAll();
                } catch (e: any) {
                  flash(e.message);
                }
              }}
            >
              Add Caller ID
            </button>
            <div className="space-y-2">
              {callerIds.map((c) => (
                <div key={c.id} className="p-3 rounded-lg bg-slate-900/60 border border-slate-800 flex flex-wrap items-center justify-between gap-2 text-xs">
                  <div>
                    <span className="font-mono font-bold">{c.phone_number}</span>{' '}
                    <span className="px-1.5 py-0.5 rounded bg-slate-800 text-cyan-300">Area {c.area_code}</span>{' '}
                    <span className="text-slate-400">{c.label || c.state_region || ''} • Used: {c.calls_today}/{c.daily_cap}</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      className={`px-2 py-1 rounded ${c.is_spam_flagged ? 'bg-red-500/20 text-red-300' : 'bg-emerald-500/20 text-emerald-300'}`}
                      onClick={async () => {
                        await apiRequest(`/vicidial/caller-ids/${c.id}`, {
                          method: 'PATCH',
                          body: JSON.stringify({ is_spam_flagged: !c.is_spam_flagged }),
                        });
                        loadAll();
                      }}
                    >
                      {c.is_spam_flagged ? 'Spam Flagged (Skipped)' : 'Clean'}
                    </button>
                    <button
                      onClick={async () => {
                        await apiRequest(`/vicidial/caller-ids/${c.id}`, { method: 'DELETE' });
                        loadAll();
                      }}
                      className="text-red-400"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="card p-4 space-y-3">
            <h3 className="font-bold text-sm">Test Local Presence Matcher</h3>
            <p className="text-xs text-slate-400">Enter a customer number to test area-code matching and spam-safe rotation.</p>
            <input className="input text-xs" placeholder="Customer phone e.g. +14159998888" value={testDest} onChange={(e) => setTestDest(e.target.value)} />
            <button
              className="btn-primary text-xs px-3 py-1.5 w-full"
              onClick={async () => {
                const res = await apiRequest('/vicidial/caller-ids/select', {
                  method: 'POST',
                  body: JSON.stringify({ destination: testDest, campaign_id: selectedCampId || null }),
                });
                setTestCidRes(res);
                loadAll();
              }}
            >
              Simulate Caller ID Selection
            </button>
            {testCidRes && (
              <div className="p-3 rounded-lg bg-slate-900/70 border border-slate-700 text-xs space-y-1">
                <div>Selected: <strong className="text-emerald-300 font-mono">{testCidRes.selected || 'None available'}</strong></div>
                <div>Local Match: <strong>{testCidRes.matched_local_presence ? 'YES (Area Code Matched)' : 'Fallback Rotation'}</strong></div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* 3. PAUSE CODES & REPORTS */}
      {sub === 'pause' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div className="card p-4 space-y-3">
            <h3 className="font-bold text-sm">Custom Agent Pause Codes</h3>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              <input className="input text-xs" placeholder="CODE (e.g. LUNCH)" value={newPause.code} onChange={(e) => setNewPause({ ...newPause, code: e.target.value })} />
              <input className="input text-xs" placeholder="Label" value={newPause.name} onChange={(e) => setNewPause({ ...newPause, name: e.target.value })} />
              <input type="number" className="input text-xs" placeholder="Max mins" value={newPause.max_duration_minutes} onChange={(e) => setNewPause({ ...newPause, max_duration_minutes: Number(e.target.value) })} />
              <label className="flex items-center gap-1.5 text-xs">
                <input type="checkbox" checked={newPause.billable} onChange={(e) => setNewPause({ ...newPause, billable: e.target.checked })} />
                Billable
              </label>
            </div>
            <button
              className="btn-primary text-xs px-3 py-1.5"
              onClick={async () => {
                await apiRequest('/vicidial/pause-codes', { method: 'POST', body: JSON.stringify(newPause) });
                setNewPause({ code: '', name: '', billable: false, max_duration_minutes: 15 });
                flash('Pause code saved.');
                loadAll();
              }}
            >
              Save Pause Code
            </button>
            <div className="space-y-1.5 text-xs">
              {pauseCodes.map((p) => (
                <div key={p.id} className="flex items-center justify-between p-2.5 rounded bg-slate-900/60 border border-slate-800">
                  <div>
                    <span className="font-mono font-bold text-amber-300">{p.code}</span> — {p.name}{' '}
                    <span className="text-slate-400">({p.max_duration_minutes}m • {p.billable ? 'Billable' : 'Unpaid'})</span>
                  </div>
                  <button
                    onClick={async () => {
                      await apiRequest(`/vicidial/pause-codes/${p.id}`, { method: 'DELETE' });
                      loadAll();
                    }}
                    className="text-red-400"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))}
            </div>
          </div>

          <div className="card p-4 space-y-3">
            <h3 className="font-bold text-sm">24h Pause Code Breakdown</h3>
            <div className="flex flex-wrap gap-2">
              {Object.entries(pauseSummary?.by_code_seconds || {}).map(([code, sec]: any) => (
                <div key={code} className="px-3 py-2 rounded-lg bg-amber-500/15 border border-amber-500/30 text-xs">
                  <div className="font-bold text-amber-300">{code}</div>
                  <div className="font-mono">{Math.round(sec / 60)}m {sec % 60}s</div>
                </div>
              ))}
            </div>
            <div className="space-y-1.5 max-h-64 overflow-y-auto text-xs">
              {(pauseSummary?.recent_logs || []).map((l: any) => (
                <div key={l.id} className="flex justify-between p-2 rounded bg-slate-900/50 border border-slate-800">
                  <span>{l.agent_name} • <strong className="text-amber-300">{l.code}</strong></span>
                  <span className="font-mono">{l.duration_seconds}s {l.active ? '(LIVE)' : ''}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* 4. AMD, WRAP-UP TIMER & VOICEMAIL DROPS */}
      {sub === 'amd' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div className="card p-4 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="font-bold text-sm">Campaign AMD, Wrap-up & Hopper Settings</h3>
              <select className="input text-xs w-auto py-1" value={selectedCampId} onChange={(e) => setSelectedCampId(e.target.value)}>
                {campaigns.map((c) => (
                  <option key={c.id} value={c.id}>{c.name}</option>
                ))}
              </select>
            </div>
            {campConfig && (
              <div className="space-y-3 text-xs">
                <label className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={campConfig.amd_enabled}
                    onChange={(e) => setCampConfig({ ...campConfig, amd_enabled: e.target.checked })}
                  />
                  Enable Answering Machine Detection (AMD)
                </label>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="text-slate-400">AMD Action</label>
                    <select
                      className="input text-xs mt-1"
                      value={campConfig.amd_action}
                      onChange={(e) => setCampConfig({ ...campConfig, amd_action: e.target.value })}
                    >
                      <option value="hangup">Hangup Automatically</option>
                      <option value="voicemail_drop">Drop Pre-Recorded Voicemail</option>
                      <option value="transfer">Transfer to Agent</option>
                    </select>
                  </div>
                  <div>
                    <label className="text-slate-400">Wrap-up (ACW) Seconds</label>
                    <input
                      type="number"
                      className="input text-xs mt-1"
                      value={campConfig.wrapup_seconds}
                      onChange={(e) => setCampConfig({ ...campConfig, wrapup_seconds: Number(e.target.value) })}
                    />
                  </div>
                  <div>
                    <label className="text-slate-400">Hopper Level</label>
                    <input
                      type="number"
                      className="input text-xs mt-1"
                      value={campConfig.hopper_level}
                      onChange={(e) => setCampConfig({ ...campConfig, hopper_level: Number(e.target.value) })}
                    />
                  </div>
                  <div>
                    <label className="text-slate-400">Daily Sales Target (Wallboard)</label>
                    <input
                      type="number"
                      className="input text-xs mt-1"
                      value={campConfig.daily_sales_target}
                      onChange={(e) => setCampConfig({ ...campConfig, daily_sales_target: Number(e.target.value) })}
                    />
                  </div>
                </div>
                <label className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={campConfig.local_presence_enabled}
                    onChange={(e) => setCampConfig({ ...campConfig, local_presence_enabled: e.target.checked })}
                  />
                  Enable Local Presence Caller ID Matching
                </label>
                <button
                  className="btn-primary text-xs px-3 py-1.5"
                  onClick={async () => {
                    await apiRequest(`/vicidial/campaigns/${selectedCampId}/config`, {
                      method: 'PUT',
                      body: JSON.stringify({
                        amd_enabled: campConfig.amd_enabled,
                        amd_action: campConfig.amd_action,
                        wrapup_seconds: campConfig.wrapup_seconds,
                        hopper_level: campConfig.hopper_level,
                        daily_sales_target: campConfig.daily_sales_target,
                        local_presence_enabled: campConfig.local_presence_enabled,
                      }),
                    });
                    flash('Campaign AMD & Wrap-up settings updated.');
                  }}
                >
                  Save Campaign Settings
                </button>
              </div>
            )}
          </div>

          <div className="card p-4 space-y-3">
            <h3 className="font-bold text-sm">Pre-Recorded Voicemail Drops</h3>
            <div className="grid grid-cols-2 gap-2">
              <input className="input text-xs" placeholder="Drop Name (e.g. Sales Intro)" value={newVm.name} onChange={(e) => setNewVm({ ...newVm, name: e.target.value })} />
              <input className="input text-xs" placeholder="Audio file (vm_sales.wav)" value={newVm.audio_file_name} onChange={(e) => setNewVm({ ...newVm, audio_file_name: e.target.value })} />
            </div>
            <button
              className="btn-primary text-xs px-3 py-1.5"
              onClick={async () => {
                await apiRequest('/vicidial/voicemail-drops', { method: 'POST', body: JSON.stringify(newVm) });
                setNewVm({ name: '', audio_file_name: '', audio_url: '', duration_seconds: 15 });
                flash('Voicemail drop saved.');
                loadAll();
              }}
            >
              Add Voicemail Drop
            </button>
            <div className="space-y-1.5 text-xs">
              {vmDrops.map((v) => (
                <div key={v.id} className="flex items-center justify-between p-2.5 rounded bg-slate-900/60 border border-slate-800">
                  <span><strong>{v.name}</strong> ({v.audio_file_name} • {v.duration_seconds}s)</span>
                  <button
                    onClick={async () => {
                      await apiRequest(`/vicidial/voicemail-drops/${v.id}`, { method: 'DELETE' });
                      loadAll();
                    }}
                    className="text-red-400"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* 5. AI QA SCORING & S3 CLOUD RECORDINGS */}
      {sub === 'aiqa' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div className="card p-4 space-y-3">
            <h3 className="font-bold text-sm flex items-center gap-2"><Bot className="w-4 h-4 text-violet-400" /> AI Call Summary, Sentiment & Auto-QA</h3>
            <select className="input text-xs" value={qaCallId} onChange={(e) => setQaCallId(e.target.value)}>
              <option value="">-- Select a Call to Analyze --</option>
              {calls.slice(0, 40).map((c) => (
                <option key={c.id} value={c.id}>
                  {c.destination} ({c.status}, {c.duration_seconds}s)
                </option>
              ))}
            </select>
            <textarea
              className="input text-xs"
              rows={3}
              placeholder="Optional call transcript or agent notes for AI sentiment & QA scoring..."
              value={qaNotes}
              onChange={(e) => setQaNotes(e.target.value)}
            />
            <button
              className="btn-primary text-xs px-3 py-1.5"
              onClick={async () => {
                if (!qaCallId) return flash('Please select a call first.');
                const res = await apiRequest('/vicidial/qa/analyze', {
                  method: 'POST',
                  body: JSON.stringify({ call_id: qaCallId, transcript_or_notes: qaNotes }),
                });
                flash(`AI QA Complete — Score: ${res.qa_score}/100 (${res.sentiment})`);
                setQaNotes('');
                loadAll();
              }}
            >
              Run AI QA Analysis
            </button>

            <div className="space-y-2 max-h-64 overflow-y-auto text-xs">
              {qaList.map((q) => (
                <div key={q.id} className="p-3 rounded-lg bg-slate-900/60 border border-slate-800 space-y-1">
                  <div className="flex justify-between font-bold">
                    <span>QA Score: <span className="text-emerald-400">{q.qa_score}/100</span></span>
                    <span className="uppercase text-cyan-300">{q.sentiment}</span>
                  </div>
                  <p className="text-slate-300">{q.summary}</p>
                  <div className="text-[11px] text-slate-400">Topics: {(q.key_topics || []).join(', ')}</div>
                </div>
              ))}
            </div>
          </div>

          <div className="card p-4 space-y-3">
            <h3 className="font-bold text-sm flex items-center gap-2"><CloudUpload className="w-4 h-4 text-cyan-400" /> Cloud S3 Recordings Storage</h3>
            <div className="p-3 rounded-lg bg-slate-900/60 border border-slate-800 text-xs space-y-1">
              <div>Status: <strong className={s3Status?.configured ? 'text-emerald-400' : 'text-amber-400'}>{s3Status?.configured ? 'S3 Connected' : 'Local Fallback (Configure AWS_ENDPOINT_URL_S3)'}</strong></div>
              <div>Bucket: <span className="font-mono">{s3Status?.bucket || 'nextgen-recordings'}</span></div>
              <div>Synced Recordings: <strong>{s3Status?.synced_recordings ?? 0}</strong> ({s3Status?.synced_mb ?? 0} MB)</div>
            </div>
            <div className="space-y-1.5 max-h-56 overflow-y-auto text-xs">
              {recordings.slice(0, 15).map((r) => (
                <div key={r.id} className="flex items-center justify-between p-2 rounded bg-slate-900/50 border border-slate-800">
                  <span className="truncate max-w-[200px]">{r.file_name}</span>
                  <button
                    className="px-2 py-1 rounded bg-cyan-600/20 text-cyan-300 hover:bg-cyan-600/30"
                    onClick={async () => {
                      try {
                        await apiRequest(`/vicidial/recordings/${r.id}/sync-s3`, { method: 'POST' });
                        flash('Recording synced to Cloud S3.');
                        loadAll();
                      } catch (e: any) {
                        flash(e.message);
                      }
                    }}
                  >
                    Sync to S3
                  </button>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* 6. WHATSAPP & SMS TEMPLATES */}
      {sub === 'messages' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div className="card p-4 space-y-3">
            <h3 className="font-bold text-sm">WhatsApp & SMS Follow-Up Templates</h3>
            <div className="grid grid-cols-2 gap-2">
              <input className="input text-xs" placeholder="Template Name" value={newTpl.name} onChange={(e) => setNewTpl({ ...newTpl, name: e.target.value })} />
              <select className="input text-xs" value={newTpl.channel} onChange={(e) => setNewTpl({ ...newTpl, channel: e.target.value })}>
                <option value="whatsapp">WhatsApp</option>
                <option value="sms">SMS</option>
              </select>
            </div>
            <textarea
              className="input text-xs"
              rows={3}
              placeholder="Hi {{first_name}}, following up from {{company}}..."
              value={newTpl.body}
              onChange={(e) => setNewTpl({ ...newTpl, body: e.target.value })}
            />
            <button
              className="btn-primary text-xs px-3 py-1.5"
              onClick={async () => {
                await apiRequest('/vicidial/message-templates', { method: 'POST', body: JSON.stringify(newTpl) });
                setNewTpl({ name: '', channel: 'whatsapp', category: 'follow_up', body: '' });
                flash('Message template saved.');
                loadAll();
              }}
            >
              Save Template
            </button>
            <div className="space-y-1.5 text-xs">
              {templates.map((t) => (
                <div key={t.id} className="p-2.5 rounded bg-slate-900/60 border border-slate-800 flex justify-between gap-2">
                  <div>
                    <div className="font-bold">{t.name} <span className="uppercase text-emerald-400 text-[10px]">[{t.channel}]</span></div>
                    <div className="text-slate-400">{t.body}</div>
                  </div>
                  <button
                    onClick={async () => {
                      await apiRequest(`/vicidial/message-templates/${t.id}`, { method: 'DELETE' });
                      loadAll();
                    }}
                    className="text-red-400"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))}
            </div>
          </div>

          <div className="card p-4 space-y-3">
            <h3 className="font-bold text-sm">Recent Sent WhatsApp / SMS Logs</h3>
            <div className="space-y-1.5 max-h-72 overflow-y-auto text-xs">
              {msgLogs.map((m) => (
                <div key={m.id} className="p-2.5 rounded bg-slate-900/50 border border-slate-800">
                  <div className="flex justify-between font-semibold">
                    <span className="uppercase text-emerald-400">{m.channel} → {m.recipient_phone}</span>
                    <span className="text-slate-400">{m.status}</span>
                  </div>
                  <div className="text-slate-300 mt-1">{m.rendered_body}</div>
                </div>
              ))}
              {msgLogs.length === 0 && <div className="text-slate-400">No follow-up messages logged yet.</div>}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
