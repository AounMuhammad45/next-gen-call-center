import React, { useEffect, useRef, useState } from 'react';
import {
  Download,
  FastForward,
  FileAudio,
  HardDrive,
  Pause,
  Play,
  RefreshCw,
  Rewind,
  Search,
  ShieldCheck,
  Square,
  Trash2,
  Volume2,
  VolumeX,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { apiRequest, downloadFile, getAccessToken } from '../lib/api';
import { formatUserDateTime } from '../lib/i18n';

interface CallRecordingsPanelProps {
  role: 'super_admin' | 'company_admin' | 'supervisor' | 'agent';
  agents?: any[];
  campaigns?: any[];
}

function fmtSec(sec: number): string {
  const s = Math.max(0, Math.floor(sec || 0));
  const m = Math.floor(s / 60);
  const rem = s % 60;
  return `${String(m).padStart(2, '0')}:${String(rem).padStart(2, '0')}`;
}

export const CallRecordingsPanel: React.FC<CallRecordingsPanelProps> = ({
  role,
  agents = [],
  campaigns = [],
}) => {
  const { preferences } = useAuth();
  const [recordings, setRecordings] = useState<any[]>([]);
  const [storage, setStorage] = useState<any>(null);
  const [auditLogs, setAuditLogs] = useState<any[]>([]);
  const [recSettings, setRecSettings] = useState<any>(null);
  const [subTab, setSubTab] = useState<'list' | 'audit' | 'settings'>('list');
  const [msg, setMsg] = useState('');

  // Search & Filters
  const [filters, setFilters] = useState({
    phone: '',
    agent_id: '',
    campaign_id: '',
    call_id: '',
    call_status: '',
    date_from: '',
    date_to: '',
  });

  // Custom Audio Player state (authenticated blob URL — never public!)
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [activeRec, setActiveRec] = useState<any>(null);
  const [blobUrl, setBlobUrl] = useState<string | null>(null);
  const [isPlaying, setIsPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [volume, setVolume] = useState(1);
  const [muted, setMuted] = useState(false);
  const [speed, setSpeed] = useState(1);
  const [playerError, setPlayerError] = useState('');

  const loadRecordings = async () => {
    try {
      const qs = new URLSearchParams();
      if (filters.phone) qs.set('phone', filters.phone);
      if (filters.agent_id) qs.set('agent_id', filters.agent_id);
      if (filters.campaign_id) qs.set('campaign_id', filters.campaign_id);
      if (filters.call_id) qs.set('call_id', filters.call_id);
      if (filters.call_status) qs.set('call_status', filters.call_status);
      if (filters.date_from) qs.set('date_from', new Date(filters.date_from).toISOString());
      if (filters.date_to) qs.set('date_to', new Date(filters.date_to).toISOString());

      const list = await apiRequest(`/recordings?${qs.toString()}`);
      setRecordings(list);

      if (role !== 'agent') {
        const [st, logs] = await Promise.all([
          apiRequest('/recordings/storage/stats').catch(() => null),
          apiRequest('/recordings/audit-logs?limit=50').catch(() => []),
        ]);
        setStorage(st);
        setAuditLogs(logs);
      }
      if (role === 'company_admin') {
        const rs = await apiRequest('/recordings/settings').catch(() => null);
        setRecSettings(rs);
      }
    } catch (e: any) {
      setMsg(e.message);
    }
  };

  useEffect(() => {
    loadRecordings();
    return () => {
      if (blobUrl) URL.revokeObjectURL(blobUrl);
    };
  }, []);

  const openRecordingInPlayer = async (rec: any) => {
    setActiveRec(rec);
    setPlayerError('');
    setIsPlaying(false);
    setCurrentTime(0);
    setDuration(rec.duration_seconds || 0);
    if (blobUrl) {
      URL.revokeObjectURL(blobUrl);
      setBlobUrl(null);
    }

    try {
      const token = getAccessToken();
      const base = import.meta.env.VITE_API_BASE_URL || '/api/v1';
      const resp = await fetch(`${base}/recordings/${rec.id}/stream`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!resp.ok) {
        const err = await resp.json().catch(() => ({ detail: `Stream unavailable (${resp.status})` }));
        setPlayerError(err.detail || 'Audio file unavailable on storage volume');
        return;
      }
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      setBlobUrl(url);
      window.setTimeout(() => {
        if (audioRef.current) {
          audioRef.current.playbackRate = speed;
          audioRef.current.volume = muted ? 0 : volume;
          audioRef.current.play().then(() => setIsPlaying(true)).catch(() => {});
        }
      }, 60);
    } catch (e: any) {
      setPlayerError(e.message || 'Failed to load secure audio stream');
    }
  };

  const togglePlayPause = () => {
    const el = audioRef.current;
    if (!el || !blobUrl) return;
    if (el.paused) {
      el.play().then(() => setIsPlaying(true)).catch(() => {});
    } else {
      el.pause();
      setIsPlaying(false);
    }
  };

  const stopPlayback = () => {
    const el = audioRef.current;
    if (!el) return;
    el.pause();
    el.currentTime = 0;
    setCurrentTime(0);
    setIsPlaying(false);
  };

  const seekBy = (delta: number) => {
    const el = audioRef.current;
    if (!el) return;
    const target = Math.max(0, Math.min(el.duration || duration, el.currentTime + delta));
    el.currentTime = target;
    setCurrentTime(target);
  };

  const handleSpeedChange = (nextSpeed: number) => {
    setSpeed(nextSpeed);
    if (audioRef.current) audioRef.current.playbackRate = nextSpeed;
  };

  const handleVolumeChange = (v: number) => {
    setVolume(v);
    setMuted(v === 0);
    if (audioRef.current) audioRef.current.volume = v;
  };

  const handleDelete = async (recId: string) => {
    if (!window.confirm('Delete this recording permanently according to retention/privacy policy?')) return;
    await apiRequest(`/recordings/${recId}`, { method: 'DELETE' });
    setMsg('Recording securely deleted and audited.');
    if (activeRec?.id === recId) {
      stopPlayback();
      setActiveRec(null);
    }
    loadRecordings();
  };

  const handleRetentionCleanup = async () => {
    const res = await apiRequest('/recordings/retention/cleanup', { method: 'POST' });
    setMsg(`Retention cleanup complete: ${res.purged_count} expired recordings purged (${res.reclaimed_bytes} bytes reclaimed).`);
    loadRecordings();
  };

  const handleSaveRecSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiRequest('/recordings/settings', { method: 'PATCH', body: JSON.stringify(recSettings) });
    setMsg('Recording retention & consent settings saved.');
    loadRecordings();
  };

  return (
    <div className="space-y-6">
      {msg && (
        <div className="p-3 rounded-lg bg-blue-50 dark:bg-blue-950/40 border border-blue-200 dark:border-blue-900 text-blue-800 dark:text-blue-300 text-sm flex justify-between">
          <span>{msg}</span>
          <button onClick={() => setMsg('')} className="font-bold">×</button>
        </div>
      )}

      {/* Storage Monitoring Bar */}
      {storage && (
        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="card p-4">
            <div className="text-xs text-slate-500 flex items-center gap-1.5">
              <FileAudio className="w-3.5 h-3.5 text-blue-600" /> Stored Recordings
            </div>
            <div className="text-2xl font-bold mt-1">{storage.total_recordings}</div>
            <div className="text-xs text-emerald-600 mt-1">Active Now: {storage.active_recordings}</div>
          </div>
          <div className="card p-4">
            <div className="text-xs text-slate-500 flex items-center gap-1.5">
              <HardDrive className="w-3.5 h-3.5 text-blue-600" /> Storage Usage
            </div>
            <div className="text-2xl font-bold mt-1">{storage.total_storage_mb} MB</div>
            <div className="text-xs text-slate-500 mt-1">Volume Free: {storage.volume_free_gb} GB</div>
          </div>
          <div className="card p-4">
            <div className="text-xs text-slate-500">Retention Policy</div>
            <div className="text-2xl font-bold mt-1">{storage.retention_days} Days</div>
            <div className="text-xs text-amber-600 mt-1">Expired Pending: {storage.expired_pending_cleanup}</div>
          </div>
          <div className="card p-4 flex flex-col justify-between">
            <div className="text-xs text-slate-500">Retention Enforcement</div>
            {(role === 'super_admin' || role === 'company_admin') ? (
              <button onClick={handleRetentionCleanup} className="btn-secondary text-xs mt-2">
                <Trash2 className="w-3.5 h-3.5" /> Purge Expired Recordings
              </button>
            ) : (
              <div className="text-xs text-slate-400 mt-2">Managed by Company Admin</div>
            )}
          </div>
        </div>
      )}

      {/* Sub-tabs */}
      <div className="flex flex-wrap gap-2">
        <button onClick={() => setSubTab('list')} className={subTab === 'list' ? 'btn-primary text-xs' : 'btn-secondary text-xs'}>
          Recordings & Player
        </button>
        {role !== 'agent' && (
          <button onClick={() => setSubTab('audit')} className={subTab === 'audit' ? 'btn-primary text-xs' : 'btn-secondary text-xs'}>
            <ShieldCheck className="w-3.5 h-3.5" /> Access Audit Logs ({auditLogs.length})
          </button>
        )}
        {role === 'company_admin' && (
          <button onClick={() => setSubTab('settings')} className={subTab === 'settings' ? 'btn-primary text-xs' : 'btn-secondary text-xs'}>
            Retention & Privacy Settings
          </button>
        )}
      </div>

      {subTab === 'list' && (
        <>
          {/* Custom Call Recording Player */}
          {activeRec && (
            <div className="card p-5 space-y-4 border-blue-500/40">
              <audio
                ref={audioRef}
                src={blobUrl || undefined}
                onTimeUpdate={(e) => setCurrentTime((e.target as HTMLAudioElement).currentTime)}
                onLoadedMetadata={(e) => setDuration((e.target as HTMLAudioElement).duration || activeRec.duration_seconds)}
                onEnded={() => setIsPlaying(false)}
              />
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="text-xs uppercase font-bold text-blue-600">Secure Authenticated Audio Player</div>
                  <div className="font-semibold text-base mt-0.5">
                    {activeRec.customer_name || activeRec.customer_phone || activeRec.destination} — {activeRec.file_name}
                  </div>
                  <div className="text-xs text-slate-500 mt-1 flex flex-wrap gap-3">
                    <span>Call ID: <code className="font-mono">{activeRec.call_id.slice(0, 8)}</code></span>
                    <span>Agent: <b>{activeRec.agent_name || '-'}</b></span>
                    <span>Campaign: <b>{activeRec.campaign_name || '-'}</b></span>
                    <span>Status: <b>{activeRec.call_status || activeRec.status}</b></span>
                    <span>Consent: <b>{activeRec.consent_verified ? 'Verified' : 'Unverified'}</b></span>
                  </div>
                </div>
                {activeRec.can_download && (
                  <button
                    onClick={() => downloadFile(`/recordings/${activeRec.id}/download`, activeRec.file_name)}
                    className="btn-primary text-xs"
                  >
                    <Download className="w-4 h-4" /> Download
                  </button>
                )}
              </div>

              {playerError && (
                <div className="p-2.5 rounded-lg bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800 text-amber-800 dark:text-amber-300 text-xs">
                  {playerError}
                </div>
              )}

              {/* Seek Bar */}
              <div className="flex items-center gap-3 text-xs font-mono">
                <span>{fmtSec(currentTime)}</span>
                <input
                  type="range"
                  min={0}
                  max={Math.max(1, duration)}
                  step={0.1}
                  value={currentTime}
                  onChange={(e) => {
                    const val = Number(e.target.value);
                    setCurrentTime(val);
                    if (audioRef.current) audioRef.current.currentTime = val;
                  }}
                  className="flex-1 accent-blue-600"
                  aria-label="Seek recording position"
                />
                <span>{fmtSec(duration)}</span>
              </div>

              {/* Player Controls */}
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2">
                  <button onClick={() => seekBy(-10)} className="btn-secondary text-xs py-1.5 px-2.5" title="Seek Back 10s">
                    <Rewind className="w-4 h-4" /> -10s
                  </button>
                  <button onClick={togglePlayPause} className="btn-primary text-xs py-1.5 px-4">
                    {isPlaying ? <Pause className="w-4 h-4" /> : <Play className="w-4 h-4" />}
                    {isPlaying ? 'Pause' : currentTime > 0 ? 'Resume' : 'Play'}
                  </button>
                  <button onClick={stopPlayback} className="btn-secondary text-xs py-1.5 px-2.5" title="Stop">
                    <Square className="w-4 h-4" /> Stop
                  </button>
                  <button onClick={() => seekBy(10)} className="btn-secondary text-xs py-1.5 px-2.5" title="Seek Forward 10s">
                    +10s <FastForward className="w-4 h-4" />
                  </button>
                </div>

                <div className="flex flex-wrap items-center gap-3">
                  {/* Volume */}
                  <div className="flex items-center gap-1.5">
                    <button
                      onClick={() => handleVolumeChange(muted ? 1 : 0)}
                      className="p-1.5 rounded hover:bg-slate-100 dark:hover:bg-slate-800"
                      aria-label="Toggle mute"
                    >
                      {muted || volume === 0 ? <VolumeX className="w-4 h-4" /> : <Volume2 className="w-4 h-4" />}
                    </button>
                    <input
                      type="range"
                      min={0}
                      max={1}
                      step={0.05}
                      value={muted ? 0 : volume}
                      onChange={(e) => handleVolumeChange(Number(e.target.value))}
                      className="w-20 accent-blue-600"
                      aria-label="Volume control"
                    />
                  </div>

                  {/* Playback Speed */}
                  <div className="flex items-center gap-1 text-xs">
                    <span className="text-slate-500">Speed:</span>
                    {[0.75, 1, 1.25, 1.5, 2].map((sp) => (
                      <button
                        key={sp}
                        onClick={() => handleSpeedChange(sp)}
                        className={`px-2 py-1 rounded text-xs font-medium ${
                          speed === sp ? 'bg-blue-600 text-white' : 'bg-slate-100 dark:bg-slate-800'
                        }`}
                      >
                        {sp}x
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* Search & Filters */}
          <div className="card p-4 grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <input
              className="input"
              placeholder="Search customer phone..."
              value={filters.phone}
              onChange={(e) => setFilters({ ...filters, phone: e.target.value })}
            />
            <input
              className="input"
              placeholder="Search Call ID..."
              value={filters.call_id}
              onChange={(e) => setFilters({ ...filters, call_id: e.target.value })}
            />
            {agents.length > 0 && (
              <select className="input" value={filters.agent_id} onChange={(e) => setFilters({ ...filters, agent_id: e.target.value })}>
                <option value="">All Agents</option>
                {agents.map((a) => (
                  <option key={a.id} value={a.id}>{a.full_name}</option>
                ))}
              </select>
            )}
            {campaigns.length > 0 && (
              <select className="input" value={filters.campaign_id} onChange={(e) => setFilters({ ...filters, campaign_id: e.target.value })}>
                <option value="">All Campaigns</option>
                {campaigns.map((c) => (
                  <option key={c.id} value={c.id}>{c.name}</option>
                ))}
              </select>
            )}
            <select className="input" value={filters.call_status} onChange={(e) => setFilters({ ...filters, call_status: e.target.value })}>
              <option value="">All Call Statuses</option>
              <option value="completed">Completed</option>
              <option value="answered">Answered</option>
              <option value="missed">Missed</option>
              <option value="busy">Busy</option>
              <option value="failed">Failed</option>
            </select>
            <input
              type="date"
              className="input"
              value={filters.date_from}
              onChange={(e) => setFilters({ ...filters, date_from: e.target.value })}
            />
            <input
              type="date"
              className="input"
              value={filters.date_to}
              onChange={(e) => setFilters({ ...filters, date_to: e.target.value })}
            />
            <div className="flex gap-2">
              <button onClick={loadRecordings} className="btn-primary flex-1 text-xs">
                <Search className="w-3.5 h-3.5" /> Filter
              </button>
              <button
                onClick={() => {
                  setFilters({ phone: '', agent_id: '', campaign_id: '', call_id: '', call_status: '', date_from: '', date_to: '' });
                  window.setTimeout(loadRecordings, 50);
                }}
                className="btn-secondary text-xs px-3"
                title="Reset filters"
              >
                <RefreshCw className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>

          {/* Recordings Table */}
          <div className="card overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 dark:bg-slate-800/60 text-left text-xs uppercase text-slate-500">
                <tr>
                  <th className="p-3">Date / Time</th>
                  <th className="p-3">Customer / Phone</th>
                  <th className="p-3">Agent</th>
                  <th className="p-3">Campaign</th>
                  <th className="p-3">Mode / Status</th>
                  <th className="p-3">Duration</th>
                  <th className="p-3">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                {recordings.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="p-6 text-center text-xs text-slate-500">
                      No permitted call recordings match your current filters.
                    </td>
                  </tr>
                ) : (
                  recordings.map((r) => (
                    <tr key={r.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40">
                      <td className="p-3 text-xs">
                        {formatUserDateTime(r.created_at, {
                          timezone: preferences.timezone,
                          dateFormat: preferences.date_format,
                          timeFormat: preferences.time_format,
                        })}
                      </td>
                      <td className="p-3">
                        <div className="font-medium text-xs">{r.customer_name || 'Unknown'}</div>
                        <div className="font-mono text-xs text-slate-500">{r.customer_phone || r.destination}</div>
                      </td>
                      <td className="p-3 text-xs">{r.agent_name || '-'}</td>
                      <td className="p-3 text-xs">{r.campaign_name || '-'}</td>
                      <td className="p-3 text-xs">
                        <span className="px-2 py-0.5 rounded-full bg-blue-100 dark:bg-blue-950 text-blue-700 dark:text-blue-300 uppercase text-[10px] font-semibold">
                          {r.recording_mode} • {r.status}
                        </span>
                      </td>
                      <td className="p-3 font-mono text-xs">{fmtSec(r.duration_seconds)}</td>
                      <td className="p-3 flex flex-wrap gap-1.5">
                        <button onClick={() => openRecordingInPlayer(r)} className="btn-primary text-xs py-1 px-2.5">
                          <Play className="w-3 h-3" /> Play
                        </button>
                        {r.can_download && (
                          <button
                            onClick={() => downloadFile(`/recordings/${r.id}/download`, r.file_name)}
                            className="btn-secondary text-xs py-1 px-2.5"
                            title="Download Recording"
                          >
                            <Download className="w-3 h-3" />
                          </button>
                        )}
                        {(role === 'super_admin' || role === 'company_admin') && (
                          <button onClick={() => handleDelete(r.id)} className="btn-danger text-xs py-1 px-2" title="Delete Recording">
                            <Trash2 className="w-3 h-3" />
                          </button>
                        )}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </>
      )}

      {subTab === 'audit' && (
        <div className="card overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-slate-50 dark:bg-slate-800/60 text-left uppercase text-slate-500">
              <tr>
                <th className="p-3">Timestamp</th>
                <th className="p-3">Actor</th>
                <th className="p-3">Action</th>
                <th className="p-3">Recording ID</th>
                <th className="p-3">IP</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {auditLogs.map((l) => (
                <tr key={l.id}>
                  <td className="p-3">{formatUserDateTime(l.created_at, { timezone: preferences.timezone, dateFormat: preferences.date_format, timeFormat: preferences.time_format })}</td>
                  <td className="p-3">{l.actor_email} ({l.actor_role})</td>
                  <td className="p-3 font-mono font-semibold">{l.action}</td>
                  <td className="p-3 font-mono">{l.recording_id?.slice(0, 8) || '-'}</td>
                  <td className="p-3">{l.ip_address || '-'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {subTab === 'settings' && recSettings && (
        <form onSubmit={handleSaveRecSettings} className="card p-6 max-w-2xl space-y-4">
          <h3 className="font-semibold">Call Recording Retention & Compliance Policy</h3>
          <div className="grid sm:grid-cols-2 gap-3 text-sm">
            <label className="flex items-center gap-2 p-3 rounded-lg bg-slate-50 dark:bg-slate-800/60 cursor-pointer">
              <input
                type="checkbox"
                checked={recSettings.auto_record_calls}
                onChange={(e) => setRecSettings({ ...recSettings, auto_record_calls: e.target.checked })}
              />
              <span>Automatic Call Recording (when legally permitted)</span>
            </label>
            <label className="flex items-center gap-2 p-3 rounded-lg bg-slate-50 dark:bg-slate-800/60 cursor-pointer">
              <input
                type="checkbox"
                checked={recSettings.allow_manual_recording}
                onChange={(e) => setRecSettings({ ...recSettings, allow_manual_recording: e.target.checked })}
              />
              <span>Allow Manual Start / Stop Recording</span>
            </label>
            <label className="flex items-center gap-2 p-3 rounded-lg bg-slate-50 dark:bg-slate-800/60 cursor-pointer">
              <input
                type="checkbox"
                checked={recSettings.require_recording_consent}
                onChange={(e) => setRecSettings({ ...recSettings, require_recording_consent: e.target.checked })}
              />
              <span>Require Verified Recording Consent</span>
            </label>
            <label className="flex items-center gap-2 p-3 rounded-lg bg-slate-50 dark:bg-slate-800/60 cursor-pointer">
              <input
                type="checkbox"
                checked={recSettings.allow_agent_recording_download}
                onChange={(e) => setRecSettings({ ...recSettings, allow_agent_recording_download: e.target.checked })}
              />
              <span>Allow Agents to Download Own Permitted Recordings</span>
            </label>
          </div>
          <div>
            <label className="text-xs font-semibold block mb-1">Retention Period (Days)</label>
            <input
              type="number"
              min={7}
              max={3650}
              className="input max-w-xs"
              value={recSettings.recording_retention_days}
              onChange={(e) => setRecSettings({ ...recSettings, recording_retention_days: Number(e.target.value) })}
            />
          </div>
          <div>
            <label className="text-xs font-semibold block mb-1">Recording Consent Notice</label>
            <textarea
              rows={2}
              className="input"
              value={recSettings.recording_consent_notice || ''}
              onChange={(e) => setRecSettings({ ...recSettings, recording_consent_notice: e.target.value })}
            />
          </div>
          <button type="submit" className="btn-primary">Save Recording Policy</button>
        </form>
      )}
    </div>
  );
};
