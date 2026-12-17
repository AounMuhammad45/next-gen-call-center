import React, { useEffect, useState } from 'react';
import {
  Activity,
  Award,
  Clock,
  Maximize2,
  PhoneCall,
  PhoneIncoming,
  RefreshCw,
  Target,
  TrendingUp,
  Users,
} from 'lucide-react';
import { apiRequest } from '../lib/api';

function fmtDur(sec: number): string {
  const s = Math.max(0, Math.floor(sec || 0));
  const m = Math.floor(s / 60);
  const r = s % 60;
  return `${m}m ${String(r).padStart(2, '0')}s`;
}

export const WallboardPage: React.FC = () => {
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState('');
  const [nowStr, setNowStr] = useState(new Date().toLocaleTimeString());

  const load = async () => {
    try {
      const res = await apiRequest('/vicidial/wallboard');
      setData(res);
      setError('');
    } catch (e: any) {
      setError(e.message || 'Unable to load wallboard');
    }
  };

  useEffect(() => {
    load();
    const poll = window.setInterval(load, 5000);
    const clock = window.setInterval(() => setNowStr(new Date().toLocaleTimeString()), 1000);
    return () => {
      window.clearInterval(poll);
      window.clearInterval(clock);
    };
  }, []);

  const k = data?.kpis || {};
  const leaderboard: any[] = data?.leaderboard || [];

  const toggleFullscreen = () => {
    if (!document.fullscreenElement) {
      document.documentElement.requestFullscreen?.().catch(() => {});
    } else {
      document.exitFullscreen?.().catch(() => {});
    }
  };

  return (
    <div className="min-h-screen bg-[#070B16] text-white p-6 space-y-6">
      {/* Top Bar */}
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-4">
        <div className="flex items-center gap-3">
          <div className="w-11 h-11 rounded-xl bg-gradient-to-br from-violet-500 to-blue-500 flex items-center justify-center shadow-lg">
            <Activity className="w-6 h-6 text-white" />
          </div>
          <div>
            <h1 className="text-2xl font-extrabold tracking-tight flex items-center gap-3">
              NEXTGEN LIVE TV WALLBOARD
              <span className="inline-flex items-center gap-1.5 text-xs font-bold px-2.5 py-1 rounded-full bg-emerald-500/20 text-emerald-400">
                <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" /> LIVE
              </span>
            </h1>
            <p className="text-xs text-slate-400">Auto-refreshes every 5s • Real-Time Call Center Floor Telemetry</p>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <div className="text-right mr-2">
            <div className="text-2xl font-mono font-bold text-cyan-300">{nowStr}</div>
            <div className="text-[11px] text-slate-400">{new Date().toLocaleDateString()}</div>
          </div>
          <button
            onClick={load}
            className="px-3 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-semibold flex items-center gap-1.5"
          >
            <RefreshCw className="w-4 h-4" /> Refresh
          </button>
          <button
            onClick={toggleFullscreen}
            className="px-3 py-2 rounded-lg bg-violet-600 hover:bg-violet-500 text-xs font-semibold flex items-center gap-1.5"
          >
            <Maximize2 className="w-4 h-4" /> Fullscreen TV
          </button>
        </div>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-red-500/20 border border-red-500/40 text-red-200 text-sm">{error}</div>
      )}

      {/* Daily Sales Target Progress */}
      <div className="bg-[#11192E] border border-slate-800 rounded-2xl p-6">
        <div className="flex flex-wrap items-center justify-between gap-4 mb-3">
          <div className="flex items-center gap-2 text-lg font-bold">
            <Target className="w-5 h-5 text-emerald-400" />
            Daily Sales Target Progress
          </div>
          <div className="text-2xl font-extrabold text-emerald-400">
            {k.sales_today ?? 0} <span className="text-slate-400 text-base font-normal">/ {k.daily_sales_target ?? 25} Sales ({k.target_progress_pct ?? 0}%)</span>
          </div>
        </div>
        <div className="w-full h-5 rounded-full bg-slate-800 overflow-hidden">
          <div
            className="h-full bg-gradient-to-r from-emerald-500 via-cyan-400 to-violet-500 transition-all duration-700"
            style={{ width: `${Math.min(100, k.target_progress_pct || 0)}%` }}
          />
        </div>
      </div>

      {/* Big KPI Tiles */}
      <div className="grid grid-cols-2 md:grid-cols-4 xl:grid-cols-6 gap-4">
        <div className="bg-[#11192E] border border-slate-800 rounded-2xl p-5">
          <div className="text-xs text-slate-400 flex items-center gap-1.5"><PhoneCall className="w-4 h-4 text-violet-400" /> Active Calls</div>
          <div className="text-4xl font-extrabold mt-2 text-violet-300">{k.active_calls ?? 0}</div>
        </div>
        <div className="bg-[#11192E] border border-slate-800 rounded-2xl p-5">
          <div className="text-xs text-slate-400 flex items-center gap-1.5"><PhoneIncoming className="w-4 h-4 text-amber-400" /> Queue Waiting</div>
          <div className="text-4xl font-extrabold mt-2 text-amber-300">{k.waiting_queue ?? 0}</div>
        </div>
        <div className="bg-[#11192E] border border-slate-800 rounded-2xl p-5">
          <div className="text-xs text-slate-400 flex items-center gap-1.5"><TrendingUp className="w-4 h-4 text-cyan-400" /> Calls Today</div>
          <div className="text-4xl font-extrabold mt-2 text-cyan-300">{k.total_calls_today ?? 0}</div>
        </div>
        <div className="bg-[#11192E] border border-slate-800 rounded-2xl p-5">
          <div className="text-xs text-slate-400 flex items-center gap-1.5"><Activity className="w-4 h-4 text-emerald-400" /> Answer Rate</div>
          <div className="text-4xl font-extrabold mt-2 text-emerald-300">{k.answer_rate_pct ?? 0}%</div>
        </div>
        <div className="bg-[#11192E] border border-slate-800 rounded-2xl p-5">
          <div className="text-xs text-slate-400 flex items-center gap-1.5"><Clock className="w-4 h-4 text-blue-400" /> Avg Talk Time</div>
          <div className="text-3xl font-extrabold mt-2 text-blue-300">{fmtDur(k.avg_talk_seconds)}</div>
        </div>
        <div className="bg-[#11192E] border border-slate-800 rounded-2xl p-5">
          <div className="text-xs text-slate-400 flex items-center gap-1.5"><Users className="w-4 h-4 text-pink-400" /> Pending Callbacks</div>
          <div className="text-4xl font-extrabold mt-2 text-pink-300">{k.pending_callbacks ?? 0}</div>
        </div>
      </div>

      {/* Agent Floor Status + Top Agents Sales Leaderboard */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="bg-[#11192E] border border-slate-800 rounded-2xl p-6 space-y-4">
          <h2 className="text-lg font-bold flex items-center gap-2">
            <Users className="w-5 h-5 text-cyan-400" /> Live Agent Floor Status
          </h2>
          <div className="grid grid-cols-2 gap-4">
            <div className="rounded-xl bg-emerald-500/15 border border-emerald-500/30 p-4 text-center">
              <div className="text-xs text-emerald-300 font-semibold uppercase">Ready</div>
              <div className="text-4xl font-extrabold text-emerald-400 mt-1">{k.agents_ready ?? 0}</div>
            </div>
            <div className="rounded-xl bg-violet-500/15 border border-violet-500/30 p-4 text-center">
              <div className="text-xs text-violet-300 font-semibold uppercase">On Call</div>
              <div className="text-4xl font-extrabold text-violet-400 mt-1">{k.agents_on_call ?? 0}</div>
            </div>
            <div className="rounded-xl bg-amber-500/15 border border-amber-500/30 p-4 text-center">
              <div className="text-xs text-amber-300 font-semibold uppercase">Paused / Break</div>
              <div className="text-4xl font-extrabold text-amber-400 mt-1">{k.agents_paused ?? 0}</div>
            </div>
            <div className="rounded-xl bg-slate-700/30 border border-slate-700 p-4 text-center">
              <div className="text-xs text-slate-300 font-semibold uppercase">Offline</div>
              <div className="text-4xl font-extrabold text-slate-400 mt-1">{k.agents_offline ?? 0}</div>
            </div>
          </div>
        </div>

        <div className="lg:col-span-2 bg-[#11192E] border border-slate-800 rounded-2xl p-6">
          <h2 className="text-lg font-bold flex items-center gap-2 mb-4">
            <Award className="w-5 h-5 text-amber-400" /> Top Agents Sales Leaderboard (Today)
          </h2>
          {leaderboard.length === 0 ? (
            <div className="text-slate-400 text-sm py-8 text-center">No agent activity recorded yet today.</div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-slate-800 text-slate-400 text-xs uppercase">
                    <th className="py-2 px-3">Rank</th>
                    <th className="py-2 px-3">Agent</th>
                    <th className="py-2 px-3">Status</th>
                    <th className="py-2 px-3 text-right">Calls</th>
                    <th className="py-2 px-3 text-right">Talk Time</th>
                    <th className="py-2 px-3 text-right">Sales</th>
                  </tr>
                </thead>
                <tbody>
                  {leaderboard.map((row, idx) => (
                    <tr key={row.agent_id} className="border-b border-slate-800/60 hover:bg-slate-800/30">
                      <td className="py-3 px-3 font-extrabold text-amber-300">#{idx + 1}</td>
                      <td className="py-3 px-3 font-semibold">{row.name}</td>
                      <td className="py-3 px-3">
                        <span className="px-2 py-0.5 rounded-full text-[11px] font-bold uppercase bg-slate-800 text-slate-200">
                          {row.status}
                        </span>
                      </td>
                      <td className="py-3 px-3 text-right font-mono">{row.calls}</td>
                      <td className="py-3 px-3 text-right font-mono text-cyan-300">{fmtDur(row.talk_seconds)}</td>
                      <td className="py-3 px-3 text-right font-extrabold text-emerald-400 text-base">{row.sales}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
