import React, { useEffect, useState } from 'react';
import {
  BellRing,
  CalendarClock,
  FileText,
  MessageSquare,
  PauseCircle,
  PhoneForwarded,
  Play,
  Timer,
  Voicemail,
} from 'lucide-react';
import { apiRequest } from '../lib/api';

interface AgentProDrawerProps {
  activeCallId?: string | null;
  campaignId?: string | null;
  customer: {
    id?: string;
    first_name?: string;
    last_name?: string;
    phone?: string;
    city?: string;
  };
  callStatus: string;
  onDialNumber: (phone: string) => void;
  onStatusChange?: (status: string) => void;
}

export const AgentProDrawer: React.FC<AgentProDrawerProps> = ({
  activeCallId,
  campaignId,
  customer,
  callStatus,
  onDialNumber,
  onStatusChange,
}) => {
  const [tab, setTab] = useState<'script' | 'callbacks' | 'transfer' | 'pause' | 'messages'>('script');
  const [notice, setNotice] = useState('');

  // Pause codes & Wrap-up timer
  const [pauseCodes, setPauseCodes] = useState<any[]>([]);
  const [activePauseCode, setActivePauseCode] = useState<string | null>(null);
  const [wrapupRemaining, setWrapupRemaining] = useState<number>(0);

  // Script & Rebuttals
  const [renderedScript, setRenderedScript] = useState('');
  const [rebuttals, setRebuttals] = useState<any[]>([]);
  const [activeRebuttal, setActiveRebuttal] = useState<any>(null);

  // Callbacks & Due Popups
  const [callbacks, setCallbacks] = useState<any[]>([]);
  const [dueCallbacks, setDueCallbacks] = useState<any[]>([]);
  const [cbForm, setCbForm] = useState({
    callback_type: 'agent_only',
    scheduled_at: new Date(Date.now() + 3600_000).toISOString().slice(0, 16),
    notes: '',
  });

  // Transfer & VM Drop
  const [vmDrops, setVmDrops] = useState<any[]>([]);
  const [selectedVmId, setSelectedVmId] = useState('');
  const [transferTarget, setTransferTarget] = useState('');
  const [transferType, setTransferType] = useState<'warm' | 'cold' | 'conference_3way'>('warm');

  // WhatsApp / SMS
  const [templates, setTemplates] = useState<any[]>([]);
  const [selectedTplId, setSelectedTplId] = useState('');

  const flash = (t: string) => {
    setNotice(t);
    window.setTimeout(() => setNotice(''), 4500);
  };

  const loadCore = async () => {
    const [pcs, vms, tpls, cbs] = await Promise.all([
      apiRequest('/vicidial/pause-codes').catch(() => []),
      apiRequest('/vicidial/voicemail-drops').catch(() => []),
      apiRequest('/vicidial/message-templates').catch(() => []),
      apiRequest('/vicidial/callbacks').catch(() => []),
    ]);
    setPauseCodes(pcs);
    setVmDrops(vms);
    setTemplates(tpls);
    setCallbacks(cbs);
    setDueCallbacks(cbs.filter((c: any) => c.is_due));
    if (vms.length > 0 && !selectedVmId) setSelectedVmId(vms[0].id);
    if (tpls.length > 0 && !selectedTplId) setSelectedTplId(tpls[0].id);
  };

  useEffect(() => {
    loadCore();
    const poll = window.setInterval(() => {
      apiRequest('/vicidial/callbacks')
        .then((cbs) => {
          setCallbacks(cbs);
          setDueCallbacks(cbs.filter((c: any) => c.is_due));
        })
        .catch(() => {});
    }, 20000);
    return () => window.clearInterval(poll);
  }, []);

  // Load dynamic script & wrap-up seconds whenever campaign or customer changes
  useEffect(() => {
    if (!campaignId) return;
    apiRequest('/vicidial/scripts/render', {
      method: 'POST',
      body: JSON.stringify({
        campaign_id: campaignId,
        customer_id: customer.id || null,
        variables: {
          first_name: customer.first_name || 'Customer',
          last_name: customer.last_name || '',
          phone: customer.phone || '',
          city: customer.city || '',
        },
      }),
    })
      .then((res) => {
        setRenderedScript(res.rendered_script || '');
        setRebuttals(res.rebuttals || []);
      })
      .catch(() => {});
  }, [campaignId, customer.id, customer.first_name, customer.phone]);

  // Trigger Wrap-up countdown when call enters WRAP-UP
  useEffect(() => {
    if (callStatus === 'WRAP-UP') {
      if (campaignId) {
        apiRequest(`/vicidial/campaigns/${campaignId}/config`)
          .then((cfg) => setWrapupRemaining(cfg.wrapup_seconds || 20))
          .catch(() => setWrapupRemaining(20));
      } else {
        setWrapupRemaining(20);
      }
    } else {
      setWrapupRemaining(0);
    }
  }, [callStatus, campaignId]);

  useEffect(() => {
    if (wrapupRemaining <= 0) return;
    const t = window.setInterval(() => {
      setWrapupRemaining((prev) => {
        if (prev <= 1) {
          onStatusChange?.('ready');
          return 0;
        }
        return prev - 1;
      });
    }, 1000);
    return () => window.clearInterval(t);
  }, [wrapupRemaining]);

  return (
    <div className="space-y-3">
      {/* Real-time Due Callback Popup Alert */}
      {dueCallbacks.length > 0 && (
        <div className="p-3 rounded-xl bg-amber-500/20 border-2 border-amber-400 text-amber-100 flex flex-wrap items-center justify-between gap-2 animate-pulse">
          <div className="flex items-center gap-2 text-xs font-bold">
            <BellRing className="w-4 h-4 text-amber-300" />
            CALLBACK DUE NOW: {dueCallbacks[0].customer_name} ({dueCallbacks[0].phone})
            {dueCallbacks[0].notes ? ` — ${dueCallbacks[0].notes}` : ''}
          </div>
          <div className="flex items-center gap-1.5">
            <button
              className="px-2.5 py-1 rounded bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold"
              onClick={async () => {
                onDialNumber(dueCallbacks[0].phone);
                await apiRequest(`/vicidial/callbacks/${dueCallbacks[0].id}/complete`, { method: 'POST' });
                loadCore();
              }}
            >
              1-Click Dial
            </button>
            <button
              className="px-2 py-1 rounded bg-slate-800 text-amber-200 text-xs"
              onClick={async () => {
                await apiRequest(`/vicidial/callbacks/${dueCallbacks[0].id}/snooze`, {
                  method: 'POST',
                  body: JSON.stringify({ minutes: 10 }),
                });
                loadCore();
              }}
            >
              Snooze 10m
            </button>
          </div>
        </div>
      )}

      {/* Live Wrap-Up (ACW) Countdown Bar */}
      {wrapupRemaining > 0 && (
        <div className="p-2.5 rounded-lg bg-violet-600/20 border border-violet-400/50 flex items-center justify-between text-xs">
          <span className="font-bold text-violet-200 flex items-center gap-1.5">
            <Timer className="w-4 h-4" /> After-Call Wrap-Up (ACW): Select disposition — Auto-Ready in {wrapupRemaining}s
          </span>
          <button
            className="px-2.5 py-1 rounded bg-emerald-600 text-white font-semibold"
            onClick={() => {
              setWrapupRemaining(0);
              onStatusChange?.('ready');
            }}
          >
            Ready Now
          </button>
        </div>
      )}

      {/* Pro Toolbar Panel */}
      <div className="rounded-xl bg-[#11192E] border border-slate-700/70 p-3 space-y-3 text-slate-100">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap gap-1.5">
            {[
              { id: 'script', label: 'Script & Rebuttals', icon: <FileText className="w-3.5 h-3.5" /> },
              { id: 'callbacks', label: `Callbacks (${callbacks.length})`, icon: <CalendarClock className="w-3.5 h-3.5" /> },
              { id: 'transfer', label: 'Transfer & VM Drop', icon: <PhoneForwarded className="w-3.5 h-3.5" /> },
              { id: 'pause', label: activePauseCode ? `Paused: ${activePauseCode}` : 'Pause Codes', icon: <PauseCircle className="w-3.5 h-3.5" /> },
              { id: 'messages', label: 'WhatsApp / SMS', icon: <MessageSquare className="w-3.5 h-3.5" /> },
            ].map((t) => (
              <button
                key={t.id}
                onClick={() => setTab(t.id as any)}
                className={`px-2.5 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1 ${
                  tab === t.id ? 'bg-violet-600 text-white' : 'bg-slate-800 text-slate-300 hover:bg-slate-700'
                }`}
              >
                {t.icon} {t.label}
              </button>
            ))}
          </div>
          {notice && <span className="text-[11px] text-emerald-300 font-semibold">{notice}</span>}
        </div>

        {/* Dynamic Script & Rebuttals */}
        {tab === 'script' && (
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
            <div className="md:col-span-2 p-3 rounded-lg bg-slate-900/70 border border-slate-800 whitespace-pre-wrap">
              {renderedScript || `Hello ${customer.first_name || '[Customer]'}, thank you for taking my call today!`}
            </div>
            <div className="space-y-1.5">
              <div className="font-bold text-slate-300">Objection Rebuttals</div>
              <div className="flex flex-wrap gap-1">
                {rebuttals.map((r, i) => (
                  <button
                    key={i}
                    onClick={() => setActiveRebuttal(r)}
                    className="px-2 py-1 rounded bg-amber-500/20 text-amber-200 hover:bg-amber-500/30 text-[11px] font-semibold"
                  >
                    {r.title}
                  </button>
                ))}
              </div>
              {activeRebuttal && (
                <div className="p-2 rounded bg-emerald-500/15 border border-emerald-500/30 text-emerald-100 text-[11px]">
                  <div className="font-bold">{activeRebuttal.title}:</div>
                  {activeRebuttal.response}
                </div>
              )}
            </div>
          </div>
        )}

        {/* Scheduled Callbacks */}
        {tab === 'callbacks' && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
            <div className="space-y-2">
              <div className="font-bold">Schedule Callback for {customer.phone || 'Current Lead'}</div>
              <div className="grid grid-cols-2 gap-2">
                <select
                  className="input text-xs"
                  value={cbForm.callback_type}
                  onChange={(e) => setCbForm({ ...cbForm, callback_type: e.target.value })}
                >
                  <option value="agent_only">Agent-Only Callback</option>
                  <option value="anyone">Anyone Callback</option>
                </select>
                <input
                  type="datetime-local"
                  className="input text-xs"
                  value={cbForm.scheduled_at}
                  onChange={(e) => setCbForm({ ...cbForm, scheduled_at: e.target.value })}
                />
              </div>
              <input
                className="input text-xs"
                placeholder="Callback notes..."
                value={cbForm.notes}
                onChange={(e) => setCbForm({ ...cbForm, notes: e.target.value })}
              />
              <button
                className="btn-primary text-xs px-3 py-1.5"
                onClick={async () => {
                  if (!customer.phone) return flash('Load or enter a customer phone first.');
                  await apiRequest('/vicidial/callbacks', {
                    method: 'POST',
                    body: JSON.stringify({
                      customer_id: customer.id || null,
                      campaign_id: campaignId || null,
                      callback_type: cbForm.callback_type,
                      phone: customer.phone,
                      customer_name: `${customer.first_name || ''} ${customer.last_name || ''}`.trim() || 'Customer',
                      scheduled_at: new Date(cbForm.scheduled_at).toISOString(),
                      notes: cbForm.notes,
                    }),
                  });
                  setCbForm({ ...cbForm, notes: '' });
                  flash('Callback scheduled.');
                  loadCore();
                }}
              >
                Save Callback
              </button>
            </div>
            <div className="space-y-1.5 max-h-36 overflow-y-auto">
              {callbacks.map((cb) => (
                <div key={cb.id} className="p-2 rounded bg-slate-900/70 border border-slate-800 flex items-center justify-between gap-2">
                  <div>
                    <div className="font-bold">{cb.customer_name} ({cb.phone})</div>
                    <div className="text-[10px] text-slate-400">
                      {new Date(cb.scheduled_at).toLocaleString()} • {cb.callback_type}
                    </div>
                  </div>
                  <button
                    className="px-2 py-1 rounded bg-emerald-600 text-white text-[11px] font-bold"
                    onClick={() => onDialNumber(cb.phone)}
                  >
                    Dial
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Warm/Cold/3-Way Transfer & 1-Click VM Drop */}
        {tab === 'transfer' && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
            <div className="space-y-2 p-2.5 rounded-lg bg-slate-900/60 border border-slate-800">
              <div className="font-bold flex items-center gap-1.5"><PhoneForwarded className="w-3.5 h-3.5 text-cyan-400" /> Fronter → Closer Transfer / 3-Way</div>
              <div className="flex gap-2">
                <select
                  className="input text-xs w-auto"
                  value={transferType}
                  onChange={(e) => setTransferType(e.target.value as any)}
                >
                  <option value="warm">Warm Transfer (Consult)</option>
                  <option value="conference_3way">3-Way Conference</option>
                  <option value="cold">Cold Transfer</option>
                </select>
                <input
                  className="input text-xs"
                  placeholder="Closer ext or phone (e.g. 1005)"
                  value={transferTarget}
                  onChange={(e) => setTransferTarget(e.target.value)}
                />
              </div>
              <button
                className="btn-primary text-xs px-3 py-1.5"
                onClick={async () => {
                  if (!activeCallId) return flash('No active call to transfer.');
                  if (!transferTarget) return flash('Enter closer extension or number.');
                  const res = await apiRequest(`/vicidial/calls/${activeCallId}/transfer`, {
                    method: 'POST',
                    body: JSON.stringify({ target: transferTarget, transfer_type: transferType }),
                  });
                  flash(res.asterisk?.message || `Transfer (${transferType}) initiated to ${transferTarget}.`);
                }}
              >
                Execute Transfer
              </button>
            </div>

            <div className="space-y-2 p-2.5 rounded-lg bg-slate-900/60 border border-slate-800">
              <div className="font-bold flex items-center gap-1.5"><Voicemail className="w-3.5 h-3.5 text-violet-400" /> 1-Click Voicemail Drop (AMD)</div>
              <select
                className="input text-xs"
                value={selectedVmId}
                onChange={(e) => setSelectedVmId(e.target.value)}
              >
                <option value="">Default Campaign Voicemail</option>
                {vmDrops.map((v) => (
                  <option key={v.id} value={v.id}>{v.name} ({v.duration_seconds}s)</option>
                ))}
              </select>
              <button
                className="px-3 py-1.5 rounded-lg bg-violet-600 hover:bg-violet-500 text-white font-semibold"
                onClick={async () => {
                  if (!activeCallId) return flash('Start a call to drop voicemail.');
                  const res = await apiRequest(`/vicidial/calls/${activeCallId}/voicemail-drop`, {
                    method: 'POST',
                    body: JSON.stringify({ voicemail_drop_id: selectedVmId || null }),
                  });
                  flash(`Voicemail dropped: ${res.drop_name}`);
                }}
              >
                Drop Voicemail Now
              </button>
            </div>
          </div>
        )}

        {/* Custom Pause Codes */}
        {tab === 'pause' && (
          <div className="space-y-2 text-xs">
            <div className="flex flex-wrap gap-2">
              {pauseCodes.map((pc) => (
                <button
                  key={pc.id}
                  onClick={async () => {
                    await apiRequest('/vicidial/agents/pause', {
                      method: 'POST',
                      body: JSON.stringify({ code: pc.code }),
                    });
                    setActivePauseCode(pc.code);
                    onStatusChange?.('pause');
                    flash(`Paused with code: ${pc.code} (${pc.name})`);
                  }}
                  className={`px-3 py-1.5 rounded-lg font-semibold ${
                    activePauseCode === pc.code
                      ? 'bg-amber-500 text-slate-950'
                      : 'bg-amber-500/15 text-amber-200 hover:bg-amber-500/25'
                  }`}
                >
                  {pc.code} — {pc.name}
                </button>
              ))}
              {activePauseCode && (
                <button
                  onClick={async () => {
                    const res = await apiRequest('/vicidial/agents/resume', { method: 'POST' });
                    setActivePauseCode(null);
                    onStatusChange?.('ready');
                    flash(`Resumed READY (paused ${res.closed_pause_seconds}s).`);
                  }}
                  className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white font-bold flex items-center gap-1"
                >
                  <Play className="w-3.5 h-3.5" /> Resume READY
                </button>
              )}
            </div>
          </div>
        )}

        {/* 1-Click WhatsApp & SMS Follow-Up */}
        {tab === 'messages' && (
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <select
              className="input text-xs w-auto"
              value={selectedTplId}
              onChange={(e) => setSelectedTplId(e.target.value)}
            >
              {templates.map((t) => (
                <option key={t.id} value={t.id}>[{t.channel.toUpperCase()}] {t.name}</option>
              ))}
            </select>
            <button
              className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white font-semibold"
              onClick={async () => {
                if (!customer.phone) return flash('No customer phone loaded.');
                const res = await apiRequest('/vicidial/messages/send', {
                  method: 'POST',
                  body: JSON.stringify({
                    channel: 'whatsapp',
                    recipient_phone: customer.phone,
                    template_id: selectedTplId || null,
                    customer_id: customer.id || null,
                    call_id: activeCallId || null,
                    variables: { first_name: customer.first_name || 'there' },
                  }),
                });
                if (res.wa_me_url) window.open(res.wa_me_url, '_blank', 'noopener,noreferrer');
                flash('WhatsApp follow-up logged & opened.');
              }}
            >
              1-Click WhatsApp
            </button>
            <button
              className="px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-white font-semibold"
              onClick={async () => {
                if (!customer.phone) return flash('No customer phone loaded.');
                const res = await apiRequest('/vicidial/messages/send', {
                  method: 'POST',
                  body: JSON.stringify({
                    channel: 'sms',
                    recipient_phone: customer.phone,
                    template_id: selectedTplId || null,
                    customer_id: customer.id || null,
                    call_id: activeCallId || null,
                    variables: { first_name: customer.first_name || 'there' },
                  }),
                });
                if (res.sms_uri) window.location.href = res.sms_uri;
                flash('SMS follow-up logged.');
              }}
            >
              1-Click SMS
            </button>
          </div>
        )}
      </div>
    </div>
  );
};
