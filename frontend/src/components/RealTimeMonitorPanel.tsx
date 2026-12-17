import React, { useEffect, useState } from 'react';
import {
  Activity,
  CheckCircle2,
  Database,
  HardDrive,
  PhoneCall,
  Radio,
  RefreshCw,
  Server,
  Wifi,
  XCircle,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { apiRequest } from '../lib/api';

export const RealTimeMonitorPanel: React.FC = () => {
  const { lastWsEvent } = useAuth();
  const [data, setData] = useState<any>(null);
  const [intervalSec, setIntervalSec] = useState<number>(5);
  const [checking, setChecking] = useState(false);
  const [error, setError] = useState('');
  const [spyMsg, setSpyMsg] = useState('');

  const startSpy = async (callId: string, mode: 'listen' | 'whisper' | 'barge') => {
    try {
      const res = await apiRequest('/vicidial/spy/start', {
        method: 'POST',
        body: JSON.stringify({ call_id: callId, mode }),
      });
      setSpyMsg(`Live ${mode.toUpperCase()} active on call ${callId.slice(0, 8)} — ${res.asterisk?.message || 'Connected'}`);
    } catch (e: any) {
      setSpyMsg(e.message || 'Spy request failed');
    }
  };

  const runLiveCheck = async () => {
    setChecking(true);
    setError('');
    try {
      const res = await apiRequest('/monitoring/live');
      setData(res);
    } catch (e: any) {
      setError(e.message || 'Live monitoring check failed');
    } finally {
      setChecking(false);
    }
  };

  useEffect(() => {
    runLiveCheck();
  }, []);

  useEffect(() => {
    if (intervalSec <= 0) return;
    const timer = window.setInterval(runLiveCheck, intervalSec * 1000);
    return () => clearInterval(timer);
  }, [intervalSec]);

  useEffect(() => {
    if (lastWsEvent) {
      runLiveCheck();
    }
  }, [lastWsEvent?.timestamp]);

  const badge = (ok: boolean, label: string) => (
    <span
      className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold ${
        ok ? 'bg-[#22C55E]/15 text-[#22C55E]' : 'bg-[#F59E0B]/15 text-[#F59E0B]'
      }`}
    >
      {ok ? <CheckCircle2 className="w-3.5 h-3.5" /> : <XCircle className="w-3.5 h-3.5" />}
      {label}
    </span>
  );

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <div className="card p-5 flex flex-wrap items-center justify-between gap-4 border-[#8B5CF6]/40">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-[#8B5CF6] to-[#3B82F6] flex items-center justify-center text-white shadow">
            <Activity className="w-5 h-5" />
          </div>
          <div>
            <h2 className="font-bold text-base flex items-center gap-2">
              Monitor Everything in Real-Time
              <span className="inline-flex items-center gap-1 text-[11px] font-semibold px-2 py-0.5 rounded-full bg-[#22C55E]/15 text-[#22C55E]">
                <span className="w-2 h-2 rounded-full bg-[#22C55E] animate-pulse" /> LIVE
              </span>
            </h2>
            <p className="text-xs text-slate-400">
              Last live check: {data?.checked_at ? new Date(data.checked_at).toLocaleTimeString() : 'Running...'}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            className="input w-auto text-xs py-1.5"
            value={intervalSec}
            onChange={(e) => setIntervalSec(Number(e.target.value))}
            aria-label="Auto-refresh interval"
          >
            <option value={2}>Auto-check: Every 2s</option>
            <option value={5}>Auto-check: Every 5s</option>
            <option value={10}>Auto-check: Every 10s</option>
            <option value={0}>Auto-check: Paused</option>
          </select>
          <button onClick={runLiveCheck} disabled={checking} className="btn-primary text-xs py-1.5">
            <RefreshCw className={`w-3.5 h-3.5 ${checking ? 'animate-spin' : ''}`} />
            {checking ? 'Checking...' : 'Run Live Check'}
          </button>
        </div>
      </div>

      {error && (
        <div className="p-3 rounded-xl bg-red-500/15 border border-red-500/40 text-red-400 text-sm">{error}</div>
      )}

      {data && (
        <>
          {/* Live Infrastructure & Service Checks */}
          <div className="grid sm:grid-cols-2 lg:grid-cols-5 gap-4">
            <div className="card p-4 space-y-2">
              <div className="flex items-center justify-between text-xs text-slate-400">
                <span className="flex items-center gap-1.5"><Database className="w-4 h-4 text-[#3B82F6]" /> Database</span>
                {badge(data.checks.database.status === 'healthy', 'Healthy')}
              </div>
              <div className="text-xl font-bold font-mono">{data.checks.database.latency_ms} ms</div>
              <div className="text-[11px] text-slate-400">Live SQL query latency</div>
            </div>

            <div className="card p-4 space-y-2">
              <div className="flex items-center justify-between text-xs text-slate-400">
                <span className="flex items-center gap-1.5"><Wifi className="w-4 h-4 text-[#8B5CF6]" /> WebSockets</span>
                {badge(true, 'Online')}
              </div>
              <div className="text-xl font-bold font-mono">{data.checks.websockets.total_connections}</div>
              <div className="text-[11px] text-slate-400">Active live connections</div>
            </div>

            <div className="card p-4 space-y-2">
              <div className="flex items-center justify-between text-xs text-slate-400">
                <span className="flex items-center gap-1.5"><Radio className="w-4 h-4 text-[#F59E0B]" /> Asterisk PBX</span>
                {badge(data.checks.asterisk.status === 'connected', data.checks.asterisk.status)}
              </div>
              <div className="text-xl font-bold font-mono">{data.checks.asterisk.active_channels} ch</div>
              <div className="text-[11px] text-slate-400 truncate">
                ARI: {data.checks.asterisk.ari_reachable ? 'OK' : 'Off'} • AMI: {data.checks.asterisk.ami_reachable ? 'OK' : 'Off'}
              </div>
            </div>

            <div className="card p-4 space-y-2">
              <div className="flex items-center justify-between text-xs text-slate-400">
                <span className="flex items-center gap-1.5"><Server className="w-4 h-4 text-[#22C55E]" /> Redis Cache</span>
                {badge(data.checks.redis.status === 'connected', data.checks.redis.status === 'connected' ? 'Connected' : 'Fallback')}
              </div>
              <div className="text-sm font-semibold mt-1">{data.checks.redis.status}</div>
              <div className="text-[11px] text-slate-400">Rate-limit & queue store</div>
            </div>

            <div className="card p-4 space-y-2">
              <div className="flex items-center justify-between text-xs text-slate-400">
                <span className="flex items-center gap-1.5"><HardDrive className="w-4 h-4 text-[#3B82F6]" /> Storage</span>
                {badge(data.checks.storage.status === 'healthy', data.checks.storage.status)}
              </div>
              <div className="text-xl font-bold font-mono">{data.checks.storage.free_gb} GB</div>
              <div className="text-[11px] text-slate-400">Free of {data.checks.storage.total_gb} GB</div>
            </div>
          </div>

          {/* Live Call Center Metrics */}
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
            {[
              ['Ready Agents', data.live_metrics.agents_ready, 'text-[#22C55E]'],
              ['On Call', data.live_metrics.agents_on_call, 'text-[#8B5CF6]'],
              ['Break / Pause', data.live_metrics.agents_paused, 'text-[#F59E0B]'],
              ['Active Calls', data.live_metrics.active_calls, 'text-[#3B82F6]'],
              ['Waiting Queue', data.live_metrics.waiting_calls, 'text-[#EF4444]'],
              ['Live Recordings', data.live_metrics.active_recordings, 'text-red-400'],
            ].map(([label, val, cls]: any) => (
              <div key={label} className="card p-4 text-center">
                <div className="text-xs text-slate-400">{label}</div>
                <div className={`text-2xl font-bold mt-1 ${cls}`}>{val}</div>
              </div>
            ))}
          </div>

          {/* Live Active Calls + Live Event Feed */}
          <div className="grid lg:grid-cols-2 gap-5">
            <div className="card p-5 space-y-3">
              <h3 className="font-semibold text-sm flex items-center gap-2">
                <PhoneCall className="w-4 h-4 text-[#8B5CF6]" /> Active & Queued Calls ({data.active_calls_list.length})
              </h3>
              {spyMsg && (
                <div className="p-2 rounded bg-violet-500/15 border border-violet-500/40 text-violet-300 text-xs flex justify-between items-center">
                  <span>{spyMsg}</span>
                  <button onClick={() => setSpyMsg('')} className="ml-2 font-bold">×</button>
                </div>
              )}
              {data.active_calls_list.length === 0 ? (
                <p className="text-xs text-slate-400 py-4">No active or queued calls at this moment.</p>
              ) : (
                <div className="space-y-2 max-h-64 overflow-y-auto text-xs">
                  {data.active_calls_list.map((c: any) => (
                    <div key={c.id} className="p-2.5 rounded-lg bg-slate-50 dark:bg-[#111827] flex flex-wrap justify-between items-center gap-2">
                      <div>
                        <span className="font-mono font-semibold">{c.caller_id} → {c.destination}</span>
                        <div className="text-slate-400">{c.direction} • {c.dial_mode}</div>
                      </div>
                      <div className="flex items-center gap-1.5">
                        <button
                          onClick={() => startSpy(c.id, 'listen')}
                          className="px-2 py-0.5 rounded bg-cyan-500/20 text-cyan-300 hover:bg-cyan-500/30 font-semibold"
                          title="Listen silently (ChanSpy)"
                        >
                          Listen
                        </button>
                        <button
                          onClick={() => startSpy(c.id, 'whisper')}
                          className="px-2 py-0.5 rounded bg-amber-500/20 text-amber-300 hover:bg-amber-500/30 font-semibold"
                          title="Whisper to Agent only"
                        >
                          Whisper
                        </button>
                        <button
                          onClick={() => startSpy(c.id, 'barge')}
                          className="px-2 py-0.5 rounded bg-red-500/20 text-red-300 hover:bg-red-500/30 font-semibold"
                          title="Barge-in to 3-way call"
                        >
                          Barge
                        </button>
                        <span className="px-2 py-0.5 rounded-full bg-[#8B5CF6]/20 text-[#A78BFA] font-semibold uppercase">
                          {c.status}
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="card p-5 space-y-3">
              <h3 className="font-semibold text-sm">Real-Time Activity & Call Event Stream</h3>
              <div className="space-y-2 max-h-64 overflow-y-auto text-xs">
                {data.recent_audit_stream.map((ev: any) => (
                  <div key={ev.id} className="p-2.5 rounded-lg bg-slate-50 dark:bg-[#111827] flex justify-between items-center gap-2">
                    <div className="truncate">
                      <span className="font-mono font-semibold text-[#A78BFA]">{ev.action}</span>
                      <span className="text-slate-400 ml-2">{ev.actor_email}</span>
                    </div>
                    <span className="text-slate-400 shrink-0">{new Date(ev.created_at).toLocaleTimeString()}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
};
