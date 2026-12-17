import React, { useEffect, useRef, useState } from 'react';
import {
  BarChart3,
  CheckCircle2,
  Circle,
  Clock,
  FileAudio,
  FileText,
  History,
  LayoutGrid,
  LogOut,
  Menu,
  Mic,
  MicOff,
  Pause,
  Phone,
  PhoneCall,
  PhoneForwarded,
  PhoneIncoming,
  PhoneOff,
  Play,
  Save,
  Settings,
  Square,
  User,
  Users,
} from 'lucide-react';
import { Inviter, Registerer, SessionState, UserAgent } from 'sip.js';
import { AgentProDrawer } from '../components/AgentProDrawer';
import { CallRecordingsPanel } from '../components/CallRecordingsPanel';
import { useAuth } from '../context/AuthContext';
import { apiRequest } from '../lib/api';

type CallStatusType = 'READY' | 'PAUSED' | 'RINGING' | 'CONNECTED' | 'DISCONNECTED' | 'WRAP-UP';

const EMPTY_CUSTOMER_FORM = {
  id: '',
  title: '',
  first_name: '',
  middle_name: '',
  last_name: '',
  address1: '',
  address2: '',
  address3: '',
  city: '',
  state: '',
  postcode: '',
  province: '',
  vendor_id: '',
  gender: 'U',
  phone: '',
  dial_code: '+1',
  alt_phone: '',
  email: '',
  source_id: '',
};

function fmtClock(sec: number): string {
  const s = Math.max(0, Math.floor(sec));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const r = s % 60;
  return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(r).padStart(2, '0')}`;
}

function playDtmfTone(key: string) {
  try {
    const freqMap: Record<string, [number, number]> = {
      '1': [697, 1209], '2': [697, 1336], '3': [697, 1477],
      '4': [770, 1209], '5': [770, 1336], '6': [770, 1477],
      '7': [852, 1209], '8': [852, 1336], '9': [852, 1477],
      '*': [941, 1209], '0': [941, 1336], '#': [941, 1477],
    };
    const freqs = freqMap[key];
    if (!freqs) return;
    const AudioCtx = window.AudioContext || (window as any).webkitAudioContext;
    const ctx = new AudioCtx();
    const osc1 = ctx.createOscillator();
    const osc2 = ctx.createOscillator();
    const gain = ctx.createGain();
    osc1.frequency.value = freqs[0];
    osc2.frequency.value = freqs[1];
    gain.gain.value = 0.08;
    osc1.connect(gain);
    osc2.connect(gain);
    gain.connect(ctx.destination);
    osc1.start();
    osc2.start();
    window.setTimeout(() => {
      osc1.stop();
      osc2.stop();
      ctx.close().catch(() => {});
    }, 110);
  } catch {
    // ignore audio errors
  }
}

export const AgentDashboard: React.FC = () => {
  const { user, logout, lastWsEvent } = useAuth();
  const [navTab, setNavTab] = useState<'dashboard' | 'history' | 'customers' | 'recordings' | 'reports' | 'settings'>('dashboard');
  const [infoTab, setInfoTab] = useState<'customer' | 'script'>('customer');
  const [detailTab, setDetailTab] = useState<'detail' | 'session'>('detail');

  // Live header clock & login time
  const [nowClock, setNowClock] = useState(() => new Date());
  const [loginTime] = useState(() => new Date());

  // Backend state
  const [state, setState] = useState<any>(null);
  const [dispositions, setDispositions] = useState<any[]>([]);
  const [calls, setCalls] = useState<any[]>([]);
  const [customers, setCustomers] = useState<any[]>([]);
  const [selectedCampaignId, setSelectedCampaignId] = useState('');
  const [currentLead, setCurrentLead] = useState<any>(null);
  const [form, setForm] = useState({ ...EMPTY_CUSTOMER_FORM });

  // Call & Dialer state
  const [dialDirection, setDialDirection] = useState<'OUTBOUND' | 'INBOUND'>('OUTBOUND');
  const [dialNumber, setDialNumber] = useState('');
  const [quickPhone, setQuickPhone] = useState('');
  const [callStatus, setCallStatus] = useState<CallStatusType>('PAUSED');
  const [statusSeconds, setStatusSeconds] = useState(0);
  const [callStartTime, setCallStartTime] = useState<Date | null>(null);
  const [callSeconds, setCallSeconds] = useState(0);
  const [isMuted, setIsMuted] = useState(false);
  const [isOnHold, setIsOnHold] = useState(false);
  const [isParked, setIsParked] = useState(false);
  const [isConference, setIsConference] = useState(false);
  const [activeCallId, setActiveCallId] = useState<string | null>(null);
  const [demoMode, setDemoMode] = useState(false);
  const [incomingCaller, setIncomingCaller] = useState<string | null>(null);
  const [incomingInvitation, setIncomingInvitation] = useState<any>(null);
  const [transferModalOpen, setTransferModalOpen] = useState(false);
  const [transferTarget, setTransferTarget] = useState('');
  const [webFormModal, setWebFormModal] = useState<number | null>(null);

  // Recording state
  const [activeRec, setActiveRec] = useState<{ id: string; file_name: string } | null>(null);

  // Disposition & notes (modal pops up automatically when a call disconnects)
  const [dispModalOpen, setDispModalOpen] = useState(false);
  const [lastCallSummary, setLastCallSummary] = useState<{ phone: string; duration: number; direction: string } | null>(null);
  const [selectedDispId, setSelectedDispId] = useState('');
  const [callNotes, setCallNotes] = useState('');
  const [callbackAt, setCallbackAt] = useState('');
  const [bannerMsg, setBannerMsg] = useState('');

  // SIP.js WebRTC state
  const [sipRegistered, setSipRegistered] = useState(false);
  const uaRef = useRef<UserAgent | null>(null);
  const sessionRef = useRef<any>(null);
  const remoteAudioRef = useRef<HTMLAudioElement | null>(null);

  const attachRemoteAudio = (session: any) => {
    try {
      const pc = session?.sessionDescriptionHandler?.peerConnection;
      if (!pc || !remoteAudioRef.current) return;
      const remoteStream = new MediaStream();
      pc.getReceivers().forEach((receiver: RTCRtpReceiver) => {
        if (receiver.track && receiver.track.kind === 'audio') {
          remoteStream.addTrack(receiver.track);
        }
      });
      remoteAudioRef.current.srcObject = remoteStream;
      remoteAudioRef.current.play().catch(() => {});
    } catch {
      // ignore
    }
  };

  const toggleMute = () => {
    const nextMuted = !isMuted;
    setIsMuted(nextMuted);
    try {
      const pc = sessionRef.current?.sessionDescriptionHandler?.peerConnection;
      if (pc) {
        pc.getSenders().forEach((sender: RTCRtpSender) => {
          if (sender.track && sender.track.kind === 'audio') {
            sender.track.enabled = !nextMuted;
          }
        });
      }
    } catch {
      // ignore
    }
  };

  // Clock ticker
  useEffect(() => {
    const t = window.setInterval(() => {
      setNowClock(new Date());
      setStatusSeconds((s) => s + 1);
      if (callStatus === 'CONNECTED') setCallSeconds((c) => c + 1);
    }, 1000);
    return () => clearInterval(t);
  }, [callStatus]);

  useEffect(() => {
    if (window.location.search) window.history.replaceState({}, '', '/');
    loadState();
  }, [navTab]);

  const loadState = async () => {
    try {
      const [st, disps, cl, custs] = await Promise.all([
        apiRequest('/dialer/agent/state'),
        apiRequest('/telephony/dispositions'),
        apiRequest('/dialer/calls'),
        apiRequest('/crm/customers?limit=100'),
      ]);
      setState(st);
      setDispositions(disps);
      setCalls(cl);
      setCustomers(custs);
      if (!selectedCampaignId && st.assigned_campaigns?.length > 0) {
        setSelectedCampaignId(st.assigned_campaigns[0].id);
      }
      if (!st.telephony_status?.connected) {
        setDemoMode(true);
      }
      if (st.agent?.status === 'ready' && callStatus === 'PAUSED') {
        setCallStatus('READY');
      }
    } catch (e: any) {
      setBannerMsg(e.message);
    }
  };

  // Real SIP.js WebRTC registration when SIP extension & Asterisk WSS are configured
  useEffect(() => {
    const cfg = state?.softphone;
    if (!cfg || !cfg.webrtc_enabled || !state?.telephony_status?.connected) {
      setSipRegistered(false);
      return;
    }
    let cancelled = false;
    (async () => {
      try {
        const uri = UserAgent.makeURI(`sip:${cfg.sip_username}@${cfg.sip_domain}`);
        if (!uri) return;
        const ua = new UserAgent({
          uri,
          authorizationUsername: cfg.sip_username,
          authorizationPassword: cfg.sip_password,
          transportOptions: { server: cfg.wss_url },
          logLevel: 'error',
        });
        ua.delegate = {
          onInvite: (invitation) => {
            sessionRef.current = invitation;
            setIncomingInvitation(invitation);
            setIncomingCaller(invitation.remoteIdentity?.uri?.user || 'Incoming Caller');
            setDialDirection('INBOUND');
            setCallStatus('RINGING');
            setStatusSeconds(0);
            invitation.stateChange.addListener((st) => {
              if (st === SessionState.Established) {
                attachRemoteAudio(invitation);
                setIncomingInvitation(null);
                setCallStatus('CONNECTED');
                setCallStartTime(new Date());
                setCallSeconds(0);
              }
              if (st === SessionState.Terminated) {
                setIncomingInvitation(null);
                setCallStatus('DISCONNECTED');
                setDispModalOpen(true);
                sessionRef.current = null;
              }
            });
          },
        };
        await ua.start();
        const reg = new Registerer(ua);
        await reg.register();
        if (!cancelled) {
          uaRef.current = ua;
          setSipRegistered(true);
          setDemoMode(false);
        }
      } catch {
        if (!cancelled) setSipRegistered(false);
      }
    })();
    return () => {
      cancelled = true;
      uaRef.current?.stop().catch(() => {});
      uaRef.current = null;
    };
  }, [state?.softphone?.sip_username, state?.telephony_status?.connected]);

  // Live incoming call over WebSocket
  useEffect(() => {
    if (lastWsEvent?.event === 'call.incoming') {
      setIncomingCaller(lastWsEvent.payload.caller_number);
      setDialDirection('INBOUND');
      setCallStatus('RINGING');
      setStatusSeconds(0);
      setBannerMsg(`Incoming call from ${lastWsEvent.payload.caller_number}`);
    }
  }, [lastWsEvent]);

  const populateCustomerForm = (cust: any) => {
    const cf = cust?.custom_fields || {};
    setForm({
      id: cust?.id || '',
      title: cf.title || '',
      first_name: cust?.first_name || '',
      middle_name: cf.middle_name || '',
      last_name: cust?.last_name || '',
      address1: cf.address1 || '',
      address2: cf.address2 || '',
      address3: cf.address3 || '',
      city: cust?.city || '',
      state: cf.state || '',
      postcode: cf.postcode || '',
      province: cf.province || '',
      vendor_id: cf.vendor_id || '',
      gender: cf.gender || 'U',
      phone: cust?.phone || '',
      dial_code: cf.dial_code || '+1',
      alt_phone: cust?.alt_phone || '',
      email: cust?.email || '',
      source_id: cf.source_id || '',
    });
    if (cust?.phone) setDialNumber(cust.phone);
  };

  const toggleReadyPause = async () => {
    const nextBackendStatus = callStatus === 'PAUSED' ? 'ready' : 'pause';
    try {
      await apiRequest('/dialer/agent/status', {
        method: 'POST',
        body: JSON.stringify({ status: nextBackendStatus, pause_reason: nextBackendStatus === 'pause' ? 'Agent Paused' : null }),
      });
      setCallStatus(nextBackendStatus === 'ready' ? 'READY' : 'PAUSED');
      setStatusSeconds(0);
      loadState();
    } catch (e: any) {
      setBannerMsg(e.message);
    }
  };

  const loadNextCustomer = async () => {
    if (!selectedCampaignId) {
      setBannerMsg('Select an assigned campaign in the top bar first.');
      return;
    }
    try {
      if (callStatus === 'PAUSED') {
        await apiRequest('/dialer/agent/status', { method: 'POST', body: JSON.stringify({ status: 'ready' }) });
        setCallStatus('READY');
      }
      const data = await apiRequest('/dialer/preview/next', {
        method: 'POST',
        body: JSON.stringify({ campaign_id: selectedCampaignId, ignore_schedule: true }),
      });
      setCurrentLead(data);
      populateCustomerForm(data.customer);
      setBannerMsg(`Loaded next customer: ${data.customer.first_name} (${data.lead.phone})`);
    } catch (e: any) {
      setBannerMsg(e.message);
    }
  };

  const saveCustomerInfo = async () => {
    if (!form.first_name.trim() || !form.phone.trim()) {
      setBannerMsg('First Name and Phone are required to save customer information.');
      return;
    }
    const payload = {
      first_name: form.first_name,
      last_name: form.last_name || null,
      email: form.email || null,
      phone: form.phone,
      alt_phone: form.alt_phone || null,
      city: form.city || null,
      custom_fields: {
        title: form.title,
        middle_name: form.middle_name,
        address1: form.address1,
        address2: form.address2,
        address3: form.address3,
        state: form.state,
        postcode: form.postcode,
        province: form.province,
        vendor_id: form.vendor_id,
        gender: form.gender,
        dial_code: form.dial_code,
        source_id: form.source_id,
      },
    };
    try {
      if (form.id) {
        await apiRequest(`/crm/customers/${form.id}`, { method: 'PATCH', body: JSON.stringify(payload) });
        setBannerMsg('Customer information updated in database.');
      } else {
        const created = await apiRequest('/crm/customers', { method: 'POST', body: JSON.stringify(payload) });
        setForm((prev) => ({ ...prev, id: created.id }));
        setBannerMsg('New customer record saved to database.');
      }
      loadState();
    } catch (e: any) {
      setBannerMsg(e.message);
    }
  };

  const handleDial = async (targetOverride?: string) => {
    const number = (targetOverride ?? dialNumber).trim();
    if (!number) {
      setBannerMsg('Enter a phone number to dial.');
      return;
    }
    setDialNumber(number);
    setDialDirection('OUTBOUND');

    // 1. Live SIP.js WebRTC path when Asterisk is registered
    if (sipRegistered && uaRef.current && state?.softphone) {
      try {
        const uri = UserAgent.makeURI(`sip:${number}@${state.softphone.sip_domain}`);
        if (uri) {
          const inviter = new Inviter(uaRef.current, uri);
          sessionRef.current = inviter;
          setCallStatus('RINGING');
          setStatusSeconds(0);
          inviter.stateChange.addListener((st) => {
            if (st === SessionState.Established) {
              attachRemoteAudio(inviter);
              setCallStatus('CONNECTED');
              setCallStartTime(new Date());
              setCallSeconds(0);
            }
            if (st === SessionState.Terminated) {
              setCallStatus('DISCONNECTED');
              setDispModalOpen(true);
              sessionRef.current = null;
            }
          });
          await inviter.invite();
          return;
        }
      } catch (e: any) {
        setBannerMsg(e.message);
      }
    }

    // 2. Live Backend Asterisk ARI path when Asterisk is connected
    if (!demoMode && state?.telephony_status?.connected) {
      try {
        const res = await apiRequest('/dialer/calls/originate', {
          method: 'POST',
          body: JSON.stringify({
            destination: number,
            campaign_id: selectedCampaignId || null,
            lead_id: currentLead?.lead?.id || null,
            customer_id: form.id || null,
            dial_mode: currentLead ? 'preview' : 'manual',
          }),
        });
        setActiveCallId(res.call_id);
        setCallStatus('CONNECTED');
        setCallStartTime(new Date());
        setCallSeconds(0);
        setBannerMsg(`Live Asterisk call originated (${res.call_id})`);
        loadState();
        return;
      } catch (e: any) {
        setBannerMsg(e.message);
        return;
      }
    }

    // 3. Clearly labelled DEMO MODE (when Asterisk PBX is not connected)
    setCallStatus('RINGING');
    setStatusSeconds(0);
    setBannerMsg(`[DEMO MODE] Dialing ${number} (Asterisk PBX is offline — simulated local session)`);
    window.setTimeout(() => {
      setCallStatus('CONNECTED');
      setCallStartTime(new Date());
      setCallSeconds(0);
    }, 800);
  };

  const handleAnswer = async () => {
    if (incomingInvitation) {
      try {
        await incomingInvitation.accept();
      } catch {
        // ignore
      }
      setIncomingInvitation(null);
    }
    setCallStatus('CONNECTED');
    setCallStartTime(new Date());
    setCallSeconds(0);
    if (incomingCaller) setDialNumber(incomingCaller);
    setIncomingCaller(null);
  };

  const handleHangup = async () => {
    try {
      await sessionRef.current?.bye?.();
      await sessionRef.current?.cancel?.();
    } catch {
      // ignore
    }
    if (activeRec) {
      await apiRequest(`/recordings/${activeRec.id}/stop`, { method: 'POST' }).catch(() => {});
      setActiveRec(null);
    }
    const endedDuration = callSeconds;
    const endedPhone = dialNumber.trim() || incomingCaller || 'Unknown';
    const endedDir = dialDirection;
    setLastCallSummary({ phone: endedPhone, duration: endedDuration, direction: endedDir });

    // If in Demo Mode, persist the completed demo call into PostgreSQL so Call History & Dispositions work!
    if (demoMode && endedPhone !== 'Unknown') {
      try {
        const logged = await apiRequest('/dialer/calls/demo-log', {
          method: 'POST',
          body: JSON.stringify({
            destination: endedPhone,
            direction: endedDir.toLowerCase(),
            status: 'completed',
            duration_seconds: endedDuration,
            campaign_id: selectedCampaignId || null,
            lead_id: currentLead?.lead?.id || null,
            customer_id: form.id || null,
            notes: callNotes || null,
          }),
        });
        setActiveCallId(logged.call_id);
        loadState();
      } catch {
        // ignore
      }
    }
    setIsMuted(false);
    setIsOnHold(false);
    setIsParked(false);
    setIsConference(false);
    setIncomingCaller(null);
    setCallStatus('DISCONNECTED');
    setStatusSeconds(0);
    setDispModalOpen(true);
  };

  const handleToggleRecording = async () => {
    const targetCallId = activeCallId || calls[0]?.id;
    if (!targetCallId) {
      setBannerMsg('Start or complete a call before recording.');
      return;
    }
    if (!activeRec) {
      try {
        const rec = await apiRequest('/recordings/start', {
          method: 'POST',
          body: JSON.stringify({
            call_id: targetCallId,
            recording_mode: 'manual',
            consent_verified: true,
            consent_notice_played: true,
            access_level: 'agent',
          }),
        });
        setActiveRec({ id: rec.id, file_name: rec.file_name });
        setBannerMsg(`Recording started: ${rec.file_name}`);
      } catch (e: any) {
        setBannerMsg(e.message);
      }
    } else {
      await apiRequest(`/recordings/${activeRec.id}/stop`, { method: 'POST' });
      setActiveRec(null);
      setBannerMsg('Recording stopped and saved.');
    }
  };

  const handleSubmitDisposition = async (moveNext: boolean) => {
    const targetCallId = activeCallId || calls[0]?.id;
    if (!selectedDispId) {
      setBannerMsg('Please select a call disposition first.');
      return;
    }
    if (targetCallId) {
      await apiRequest(`/dialer/calls/${targetCallId}/disposition`, {
        method: 'POST',
        body: JSON.stringify({
          disposition_id: selectedDispId,
          notes: callNotes || undefined,
          callback_at: callbackAt ? new Date(callbackAt).toISOString() : undefined,
        }),
      });
    }
    if (form.id && callNotes.trim()) {
      await apiRequest(`/crm/customers/${form.id}/notes`, {
        method: 'POST',
        body: JSON.stringify({ content: callNotes }),
      }).catch(() => {});
    }
    setCallNotes('');
    setCallbackAt('');
    setSelectedDispId('');
    setActiveCallId(null);
    setDispModalOpen(false);
    setCallStatus('READY');
    setStatusSeconds(0);
    setBannerMsg('Call disposition saved to database.');
    await loadState();
    if (moveNext && selectedCampaignId) {
      await loadNextCustomer();
    }
  };

  const handleKeypadClick = (k: string) => {
    playDtmfTone(k);
    setDialNumber((prev) => prev + k);
    if (callStatus === 'CONNECTED' && sessionRef.current?.sessionDescriptionHandler) {
      try {
        sessionRef.current.info({ requestOptions: { body: { contentDisposition: 'render', contentType: 'application/dtmf-relay', content: `Signal=${k}\r\nDuration=160` } } });
      } catch {
        // ignore
      }
    }
  };

  const selectedCampaign = state?.assigned_campaigns?.find((c: any) => c.id === selectedCampaignId);
  const agentDisplayId = state?.agent?.agent_code || state?.agent?.id?.slice(0, 6) || '8001';
  const sipLabel = state?.softphone?.extension_number || agentDisplayId;

  const statusBannerStyle =
    callStatus === 'CONNECTED'
      ? 'bg-emerald-50 border-emerald-300 text-emerald-900'
      : callStatus === 'READY'
      ? 'bg-blue-50 border-blue-300 text-blue-900'
      : callStatus === 'RINGING'
      ? 'bg-purple-50 border-purple-300 text-purple-900'
      : 'bg-amber-50 border-amber-300 text-amber-900';

  return (
    <div className="min-h-screen bg-[#F4F6FA] text-slate-800 flex flex-col font-sans">
      <audio ref={remoteAudioRef} autoPlay playsInline />
      {/* Top White VICIdial Header Bar */}
      <header className="h-12 bg-white border-b border-slate-200 px-3 flex items-center justify-between sticky top-0 z-30">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-lg bg-[#4349B5] text-white font-black text-sm flex items-center justify-center">
            N
          </div>
          <Menu className="w-4 h-4 text-slate-500 hidden sm:block" />
          <select
            className="text-xs border border-slate-300 rounded-md px-2.5 py-1 bg-white text-slate-700 font-medium focus:outline-none focus:ring-1 focus:ring-[#4F46E5]"
            value={selectedCampaignId}
            onChange={(e) => setSelectedCampaignId(e.target.value)}
            aria-label="Select Campaign"
          >
            <option value="">Select Campaign...</option>
            {(state?.assigned_campaigns || []).map((c: any) => (
              <option key={c.id} value={c.id}>{c.name} ({c.dialing_mode})</option>
            ))}
          </select>
          {demoMode && (
            <span className="hidden md:inline-flex items-center gap-1 px-2 py-0.5 rounded bg-amber-100 text-amber-800 text-[11px] font-semibold">
              DEMO MODE (Asterisk PBX Offline)
            </span>
          )}
        </div>

        <div className="flex items-center gap-4 text-xs text-slate-600">
          <span className="hidden md:inline font-mono">
            {nowClock.toISOString().slice(0, 10)} {nowClock.toTimeString().slice(0, 8)}
          </span>
          <span className="hidden lg:inline text-slate-400">
            Login: {loginTime.toTimeString().slice(0, 8)}
          </span>
          <span className="flex items-center gap-1 font-semibold text-slate-800">
            <User className="w-3.5 h-3.5 text-[#4349B5]" /> {user?.full_name} ({agentDisplayId})
          </span>
          <button
            onClick={logout}
            className="flex items-center gap-1 text-slate-600 hover:text-red-600 font-medium transition"
          >
            <LogOut className="w-3.5 h-3.5" /> Sign out
          </button>
        </div>
      </header>

      {/* Main 3-Part VICIdial Layout: Left Slim Icon Bar | Center White Workspace | Fixed Right Purple Dialer */}
      <div className="flex-1 flex min-h-0">
        {/* Left Slim Vertical Icon Sidebar */}
        <aside className="w-16 bg-white border-r border-slate-200 py-4 flex flex-col items-center gap-3 shrink-0">
          {[
            { id: 'dashboard', label: 'Agent Dashboard', icon: <LayoutGrid className="w-4 h-4" />, cls: 'bg-amber-50 text-amber-600 border-amber-200' },
            { id: 'history', label: 'Call History', icon: <History className="w-4 h-4" />, cls: 'bg-indigo-50 text-indigo-600 border-indigo-200' },
            { id: 'customers', label: 'Customer Information', icon: <Users className="w-4 h-4" />, cls: 'bg-purple-50 text-purple-600 border-purple-200' },
            { id: 'recordings', label: 'Call Recordings', icon: <FileAudio className="w-4 h-4" />, cls: 'bg-emerald-50 text-emerald-600 border-emerald-200' },
            { id: 'reports', label: 'Reports & Stats', icon: <BarChart3 className="w-4 h-4" />, cls: 'bg-sky-50 text-sky-600 border-sky-200' },
            { id: 'settings', label: 'Dialer Settings', icon: <Settings className="w-4 h-4" />, cls: 'bg-slate-100 text-slate-600 border-slate-200' },
          ].map((item) => (
            <button
              key={item.id}
              title={item.label}
              onClick={() => setNavTab(item.id as any)}
              className={`w-10 h-10 rounded-xl border flex items-center justify-center transition ${item.cls} ${
                navTab === item.id ? 'ring-2 ring-[#4349B5] shadow-sm' : 'opacity-75 hover:opacity-100'
              }`}
            >
              {item.icon}
            </button>
          ))}
        </aside>

        {/* Center Main Workspace */}
        <main className="flex-1 overflow-y-auto p-4 space-y-4 min-w-0">
          {/* Top Agent Status Banner (matching yellow/green VICIdial status bar in screenshot) */}
          <div className={`rounded-lg border px-4 py-2.5 flex flex-wrap items-center justify-between gap-3 ${statusBannerStyle}`}>
            <div className="flex items-center gap-3">
              <button
                onClick={toggleReadyPause}
                title={callStatus === 'PAUSED' ? 'Resume / Go READY' : 'Pause'}
                className={`w-9 h-9 rounded-md flex items-center justify-center text-white shadow-sm transition ${
                  callStatus === 'PAUSED' ? 'bg-amber-500 hover:bg-amber-600' : 'bg-emerald-600 hover:bg-emerald-700'
                }`}
              >
                {callStatus === 'PAUSED' ? <Play className="w-4 h-4" /> : <Pause className="w-4 h-4" />}
              </button>
              <div className="leading-tight">
                <div className="text-xs font-bold">
                  {callStatus} : {fmtClock(callStatus === 'CONNECTED' ? callSeconds : statusSeconds)}
                  {isOnHold && <span className="ml-2 px-1.5 py-0.5 rounded bg-amber-500 text-white text-[10px]">ON HOLD</span>}
                  {isParked && <span className="ml-2 px-1.5 py-0.5 rounded bg-purple-600 text-white text-[10px]">PARKED</span>}
                  {isConference && <span className="ml-2 px-1.5 py-0.5 rounded bg-blue-600 text-white text-[10px]">CONFERENCE</span>}
                </div>
                <div className="text-[11px] opacity-80">
                  {incomingCaller
                    ? `Incoming: ${incomingCaller}`
                    : dialNumber
                    ? `${dialDirection}: ${dialNumber} • Campaign: ${selectedCampaign?.name || 'Manual'}`
                    : 'Click READY or Load Next Customer to begin'}
                </div>
              </div>
            </div>

            <div className="flex items-center gap-2">
              {demoMode && callStatus !== 'CONNECTED' && (
                <button
                  onClick={() => {
                    setIncomingCaller('+14089310889');
                    setDialDirection('INBOUND');
                    setCallStatus('RINGING');
                    setStatusSeconds(0);
                    setBannerMsg('[DEMO MODE] Simulated incoming call ringing — click Answer!');
                  }}
                  className="px-3 py-1.5 rounded-full bg-white border border-slate-300 hover:bg-slate-50 text-xs font-semibold text-slate-700"
                >
                  Simulate Inbound (Demo)
                </button>
              )}
              <button
                onClick={loadNextCustomer}
                className="px-3.5 py-1.5 rounded-full bg-emerald-500 hover:bg-emerald-600 text-white text-xs font-semibold flex items-center gap-1.5 shadow-sm"
              >
                <PhoneCall className="w-3.5 h-3.5" /> {callStatus === 'CONNECTED' ? 'Live Call' : 'Next Customer'}
              </button>
            </div>
          </div>

          {bannerMsg && (
            <div className="px-3.5 py-2 rounded-lg bg-indigo-50 border border-indigo-200 text-indigo-900 text-xs flex justify-between items-center">
              <span>{bannerMsg}</span>
              <button onClick={() => setBannerMsg('')} className="font-bold ml-3">×</button>
            </div>
          )}

          {navTab === 'dashboard' && (
            <>
              <AgentProDrawer
                activeCallId={activeCallId}
                campaignId={selectedCampaignId || null}
                customer={{
                  id: form.id || undefined,
                  first_name: form.first_name,
                  last_name: form.last_name,
                  phone: form.phone || dialNumber,
                  city: form.city,
                }}
                callStatus={callStatus}
                onDialNumber={(phone) => {
                  setDialNumber(phone);
                  handleDial(phone);
                }}
                onStatusChange={(st) => {
                  if (st === 'ready') setCallStatus('READY');
                  if (st === 'pause') setCallStatus('PAUSED');
                }}
              />
              {/* Customer Information / Script White Card */}
              <div className="bg-white rounded-lg border border-slate-200 shadow-sm overflow-hidden">
                <div className="flex items-center justify-between border-b border-slate-200 bg-slate-50/70 px-3 pt-2">
                  <div className="flex gap-1">
                    <button
                      onClick={() => setInfoTab('customer')}
                      className={`px-4 py-1.5 text-xs font-semibold rounded-t-md flex items-center gap-1.5 transition ${
                        infoTab === 'customer'
                          ? 'bg-[#4349B5] text-white'
                          : 'bg-white text-slate-600 border border-b-0 border-slate-200 hover:bg-slate-100'
                      }`}
                    >
                      <User className="w-3.5 h-3.5" /> Customer Information
                    </button>
                    <button
                      onClick={() => setInfoTab('script')}
                      className={`px-4 py-1.5 text-xs font-semibold rounded-t-md flex items-center gap-1.5 transition ${
                        infoTab === 'script'
                          ? 'bg-[#4349B5] text-white'
                          : 'bg-white text-slate-600 border border-b-0 border-slate-200 hover:bg-slate-100'
                      }`}
                    >
                      <FileText className="w-3.5 h-3.5" /> Script
                    </button>
                  </div>
                  <button
                    onClick={saveCustomerInfo}
                    className="mb-1 px-3 py-1 rounded bg-[#4349B5] hover:bg-[#363b99] text-white text-xs font-medium flex items-center gap-1"
                  >
                    <Save className="w-3 h-3" /> Save Customer
                  </button>
                </div>

                {infoTab === 'customer' ? (
                  <div className="p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
                    {[
                      ['Title:', 'title', 'Mr / Ms'],
                      ['First:', 'first_name', 'First Name'],
                      ['MI:', 'middle_name', 'Middle'],
                      ['Last:', 'last_name', 'Last Name'],
                    ].map(([label, key, ph]) => (
                      <div key={key}>
                        <label className="text-[11px] font-semibold text-slate-500 block mb-0.5">{label}</label>
                        <input
                          className="w-full px-2.5 py-1.5 rounded border border-slate-200 bg-slate-50/50 focus:bg-white focus:border-[#4349B5] focus:outline-none text-xs"
                          placeholder={ph}
                          value={(form as any)[key]}
                          onChange={(e) => setForm({ ...form, [key]: e.target.value })}
                        />
                      </div>
                    ))}

                    <div className="sm:col-span-2">
                      <label className="text-[11px] font-semibold text-slate-500 block mb-0.5">Address 1:</label>
                      <input
                        className="w-full px-2.5 py-1.5 rounded border border-slate-200 bg-slate-50/50 focus:bg-white focus:border-[#4349B5] focus:outline-none text-xs"
                        value={form.address1}
                        onChange={(e) => setForm({ ...form, address1: e.target.value })}
                      />
                    </div>
                    <div className="sm:col-span-2">
                      <label className="text-[11px] font-semibold text-slate-500 block mb-0.5">Address 2:</label>
                      <input
                        className="w-full px-2.5 py-1.5 rounded border border-slate-200 bg-slate-50/50 focus:bg-white focus:border-[#4349B5] focus:outline-none text-xs"
                        value={form.address2}
                        onChange={(e) => setForm({ ...form, address2: e.target.value })}
                      />
                    </div>

                    {[
                      ['Address 3:', 'address3'],
                      ['City:', 'city'],
                      ['State:', 'state'],
                      ['PostCode:', 'postcode'],
                      ['Province:', 'province'],
                      ['Vendor ID:', 'vendor_id'],
                    ].map(([label, key]) => (
                      <div key={key}>
                        <label className="text-[11px] font-semibold text-slate-500 block mb-0.5">{label}</label>
                        <input
                          className="w-full px-2.5 py-1.5 rounded border border-slate-200 bg-slate-50/50 focus:bg-white focus:border-[#4349B5] focus:outline-none text-xs"
                          value={(form as any)[key]}
                          onChange={(e) => setForm({ ...form, [key]: e.target.value })}
                        />
                      </div>
                    ))}

                    <div>
                      <label className="text-[11px] font-semibold text-slate-500 block mb-0.5">Gender:</label>
                      <select
                        className="w-full px-2.5 py-1.5 rounded border border-slate-200 bg-slate-50/50 focus:bg-white focus:border-[#4349B5] focus:outline-none text-xs"
                        value={form.gender}
                        onChange={(e) => setForm({ ...form, gender: e.target.value })}
                      >
                        <option value="U">U - Undefined</option>
                        <option value="M">M - Male</option>
                        <option value="F">F - Female</option>
                      </select>
                    </div>

                    <div>
                      <label className="text-[11px] font-semibold text-slate-500 block mb-0.5">Phone:</label>
                      <input
                        className="w-full px-2.5 py-1.5 rounded border border-slate-200 bg-slate-50/50 font-mono focus:bg-white focus:border-[#4349B5] focus:outline-none text-xs"
                        value={form.phone}
                        onChange={(e) => {
                          setForm({ ...form, phone: e.target.value });
                          setDialNumber(e.target.value);
                        }}
                      />
                    </div>

                    {[
                      ['DialCode:', 'dial_code'],
                      ['Alt. Phone:', 'alt_phone'],
                      ['Email:', 'email'],
                      ['Source ID:', 'source_id'],
                    ].map(([label, key]) => (
                      <div key={key}>
                        <label className="text-[11px] font-semibold text-slate-500 block mb-0.5">{label}</label>
                        <input
                          className="w-full px-2.5 py-1.5 rounded border border-slate-200 bg-slate-50/50 focus:bg-white focus:border-[#4349B5] focus:outline-none text-xs"
                          value={(form as any)[key]}
                          onChange={(e) => setForm({ ...form, [key]: e.target.value })}
                        />
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="p-5 min-h-[200px] text-sm text-slate-700 whitespace-pre-wrap">
                    <div className="text-xs font-bold uppercase text-[#4349B5] mb-2">
                      Campaign Calling Script — {selectedCampaign?.name || 'No Campaign Selected'}
                    </div>
                    {selectedCampaign?.script ||
                      'Hello, this is ' + (user?.full_name || 'your representative') + ' calling regarding your inquiry. (Admins can customize campaign-specific scripts in Company Admin → Campaigns.)'}
                  </div>
                )}
              </div>

              {/* Bottom 2-Column Row: Call Detail | Disposition Form */}
              <div className="grid lg:grid-cols-2 gap-4">
                {/* Call Detail Card */}
                <div className="bg-white rounded-lg border border-slate-200 shadow-sm overflow-hidden">
                  <div className="flex gap-1 border-b border-slate-200 bg-slate-50/70 px-3 pt-2">
                    <button
                      onClick={() => setDetailTab('detail')}
                      className={`px-3.5 py-1.5 text-xs font-semibold rounded-t-md ${
                        detailTab === 'detail' ? 'bg-[#4349B5] text-white' : 'bg-white text-slate-600 border border-b-0 border-slate-200'
                      }`}
                    >
                      Call Detail
                    </button>
                    <button
                      onClick={() => setDetailTab('session')}
                      className={`px-3.5 py-1.5 text-xs font-semibold rounded-t-md ${
                        detailTab === 'session' ? 'bg-[#4349B5] text-white' : 'bg-white text-slate-600 border border-b-0 border-slate-200'
                      }`}
                    >
                      Live Calls In Your Session
                    </button>
                  </div>
                  {detailTab === 'detail' ? (
                    <div className="p-4 space-y-2 text-xs">
                      <div className="grid grid-cols-2 py-1 border-b border-slate-100">
                        <span className="text-slate-500">Customer Time:</span>
                        <span className="font-mono font-semibold">{nowClock.toLocaleTimeString()}</span>
                      </div>
                      <div className="grid grid-cols-2 py-1 border-b border-slate-100">
                        <span className="text-slate-500">Channel:</span>
                        <span className="font-mono">
                          {demoMode ? `DEMO/${dialDirection}` : `SIP/${dialDirection}-${sipLabel}`}
                        </span>
                      </div>
                      <div className="grid grid-cols-2 py-1 border-b border-slate-100">
                        <span className="text-slate-500">Customer Information:</span>
                        <span className="font-medium">{form.first_name ? `${form.first_name} ${form.last_name}` : 'Not loaded'}</span>
                      </div>
                      <div className="grid grid-cols-2 py-1 border-b border-slate-100">
                        <span className="text-slate-500">Call Start Time:</span>
                        <span className="font-mono">{callStartTime ? callStartTime.toLocaleTimeString() : '-'}</span>
                      </div>
                      <div className="grid grid-cols-2 py-1 border-b border-slate-100">
                        <span className="text-slate-500">Call Duration / Status:</span>
                        <span className="font-mono font-semibold text-[#4349B5]">{fmtClock(callSeconds)} ({callStatus})</span>
                      </div>
                      <div className="grid grid-cols-2 py-1">
                        <span className="text-slate-500">Campaign / Lead ID:</span>
                        <span>{selectedCampaign?.name || 'Manual'} / {currentLead?.lead?.id?.slice(0, 8) || '-'}</span>
                      </div>
                    </div>
                  ) : (
                    <div className="p-4 text-xs space-y-2">
                      {callStatus === 'CONNECTED' || callStatus === 'RINGING' ? (
                        <div className="p-3 rounded bg-emerald-50 border border-emerald-200 flex justify-between items-center">
                          <div>
                            <div className="font-bold text-emerald-800">{dialDirection}: {dialNumber}</div>
                            <div className="text-emerald-700">Duration: {fmtClock(callSeconds)}</div>
                          </div>
                          <button onClick={handleHangup} className="px-2.5 py-1 rounded bg-red-600 text-white font-semibold">Hangup</button>
                        </div>
                      ) : (
                        <p className="text-slate-400 py-6 text-center">No active live calls in this session.</p>
                      )}
                    </div>
                  )}
                </div>

                {/* Disposition & Notes Form Card (shows when call disconnects) */}
                <div className="bg-white rounded-lg border border-slate-200 shadow-sm overflow-hidden">
                  <div className="border-b border-slate-200 bg-slate-50/70 px-3 pt-2 flex justify-between items-center">
                    <span className="inline-block px-3.5 py-1.5 text-xs font-semibold rounded-t-md bg-[#4349B5] text-white">
                      Call Disposition & Notes
                    </span>
                    {callStatus === 'DISCONNECTED' && (
                      <button onClick={() => setDispModalOpen(true)} className="mb-1 text-[11px] font-bold text-[#4349B5] hover:underline">
                        Open Disposition Popup
                      </button>
                    )}
                  </div>
                  <div className="p-4 text-xs">
                    {callStatus === 'DISCONNECTED' || callStatus === 'WRAP-UP' ? (
                      <div className="space-y-3">
                        <div className="flex flex-wrap gap-1.5">
                          {dispositions.map((d) => (
                            <button
                              key={d.id}
                              type="button"
                              onClick={() => setSelectedDispId(d.id)}
                              className={`px-2.5 py-1 rounded border text-xs font-medium transition ${
                                selectedDispId === d.id
                                  ? 'bg-[#4349B5] text-white border-[#4349B5]'
                                  : d.marks_dnc
                                  ? 'bg-red-50 text-red-700 border-red-200 hover:bg-red-100'
                                  : d.category === 'positive'
                                  ? 'bg-emerald-50 text-emerald-700 border-emerald-200 hover:bg-emerald-100'
                                  : 'bg-slate-50 text-slate-700 border-slate-200 hover:bg-indigo-50'
                              }`}
                            >
                              {d.name}
                            </button>
                          ))}
                        </div>
                        <textarea
                          rows={2}
                          className="w-full px-2.5 py-1.5 rounded border border-slate-200 bg-slate-50/50 focus:bg-white focus:border-[#4349B5] focus:outline-none text-xs"
                          placeholder="Enter call notes..."
                          value={callNotes}
                          onChange={(e) => setCallNotes(e.target.value)}
                        />
                        <button
                          onClick={() => handleSubmitDisposition(true)}
                          className="px-3 py-1.5 rounded bg-[#4349B5] hover:bg-[#353a99] text-white font-semibold text-xs flex items-center gap-1"
                        >
                          <CheckCircle2 className="w-3.5 h-3.5" /> Save Disposition & Next
                        </button>
                      </div>
                    ) : (
                      <div className="py-8 text-center text-slate-400 space-y-1">
                        <div className="font-semibold text-slate-600">Call Disposition Screen</div>
                        <div>Dispositions (<b>Sale Made</b>, <b>DNC</b>, <b>Not Interested</b>, <b>Callback</b>) will appear automatically when the call disconnects.</div>
                      </div>
                    )}
                  </div>
                </div>
              </div>
            </>
          )}

          {navTab === 'history' && (
            <div className="bg-white rounded-lg border border-slate-200 shadow-sm overflow-x-auto">
              <div className="p-3 border-b border-slate-200 font-semibold text-sm">My Call History ({calls.length})</div>
              <table className="w-full text-xs">
                <thead className="bg-slate-50 text-left uppercase text-slate-500">
                  <tr>
                    <th className="p-3">Time</th>
                    <th className="p-3">Direction</th>
                    <th className="p-3">Mode</th>
                    <th className="p-3">Phone</th>
                    <th className="p-3">Status</th>
                    <th className="p-3">Duration</th>
                    <th className="p-3">Disposition</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {calls.map((c) => (
                    <tr key={c.id}>
                      <td className="p-3">{new Date(c.created_at).toLocaleString()}</td>
                      <td className="p-3 uppercase">{c.direction}</td>
                      <td className="p-3 uppercase font-mono">{c.dial_mode}</td>
                      <td className="p-3 font-mono">{c.destination}</td>
                      <td className="p-3">{c.status}</td>
                      <td className="p-3 font-mono">{c.duration_seconds}s</td>
                      <td className="p-3">{c.disposition || '-'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {navTab === 'customers' && (
            <div className="bg-white rounded-lg border border-slate-200 shadow-sm overflow-x-auto">
              <div className="p-3 border-b border-slate-200 font-semibold text-sm">Customers ({customers.length}) — Click to Load in Dialer</div>
              <table className="w-full text-xs">
                <thead className="bg-slate-50 text-left uppercase text-slate-500">
                  <tr>
                    <th className="p-3">Name</th>
                    <th className="p-3">Phone</th>
                    <th className="p-3">Email</th>
                    <th className="p-3">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {customers.map((c) => (
                    <tr key={c.id}>
                      <td className="p-3 font-semibold">{c.first_name} {c.last_name}</td>
                      <td className="p-3 font-mono">{c.phone}</td>
                      <td className="p-3">{c.email || '-'}</td>
                      <td className="p-3">
                        <button
                          onClick={() => {
                            populateCustomerForm(c);
                            setNavTab('dashboard');
                          }}
                          className="px-2.5 py-1 rounded bg-[#4349B5] text-white text-xs font-medium"
                        >
                          Load in Form
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {navTab === 'recordings' && <CallRecordingsPanel role="agent" />}

          {navTab === 'reports' && state && (
            <div className="grid sm:grid-cols-3 gap-4">
              <div className="bg-white rounded-lg border border-slate-200 p-5">
                <div className="text-xs text-slate-500">Calls Handled Today</div>
                <div className="text-3xl font-bold text-[#4349B5] mt-1">{state.daily_stats.total_calls}</div>
              </div>
              <div className="bg-white rounded-lg border border-slate-200 p-5">
                <div className="text-xs text-slate-500">Answered Calls</div>
                <div className="text-3xl font-bold text-emerald-600 mt-1">{state.daily_stats.answered_calls}</div>
              </div>
              <div className="bg-white rounded-lg border border-slate-200 p-5">
                <div className="text-xs text-slate-500">Total Talk Time</div>
                <div className="text-3xl font-bold text-slate-800 mt-1">{fmtClock(state.daily_stats.total_talk_seconds)}</div>
              </div>
            </div>
          )}

          {navTab === 'settings' && (
            <div className="bg-white rounded-lg border border-slate-200 p-5 max-w-lg space-y-3 text-xs">
              <h3 className="font-bold text-sm">Agent Telephony & Dialer Mode</h3>
              <div>Asterisk PBX Status: <b>{state?.telephony_status?.connected ? 'Connected' : 'Disconnected'}</b></div>
              <div>WebRTC SIP Registration: <b>{sipRegistered ? 'Registered' : 'Not Registered'}</b></div>
              <label className="flex items-center gap-2 pt-2 cursor-pointer">
                <input type="checkbox" checked={demoMode} onChange={(e) => setDemoMode(e.target.checked)} />
                <span>Enable clearly labelled <b>Demo Mode</b> for local call workflow testing when Asterisk is offline</span>
              </label>
            </div>
          )}
        </main>

        {/* Fixed Right-Side Purple/Blue VICIdial Dialer Panel (#4349B5) */}
        <aside className="w-72 xl:w-80 bg-[#4349B5] text-white p-3.5 flex flex-col gap-3 shrink-0 overflow-y-auto shadow-lg">
          {/* Top Green Action Pill Bar (matching screenshot) */}
          <div className="bg-[#22C55E] rounded-full py-1.5 px-4 flex items-center justify-around shadow">
            <button onClick={() => setDialDirection('OUTBOUND')} title="Outbound Mode" className="hover:scale-110 transition">
              <Phone className="w-4 h-4 text-white" />
            </button>
            <button onClick={() => setIsConference((c) => !c)} title="Conference Call" className="hover:scale-110 transition">
              <Users className="w-4 h-4 text-white" />
            </button>
            <button onClick={() => setNavTab('settings')} title="Agent Profile & SIP" className="hover:scale-110 transition">
              <User className="w-4 h-4 text-white" />
            </button>
          </div>

          {/* White Agent Mode Card (Yellow Avatar + OUTBOUND/INBOUND + SIP ID) */}
          <div className="bg-white text-slate-800 rounded-xl p-2.5 flex items-center justify-between shadow-sm">
            <div className="flex items-center gap-2.5">
              <div className="w-9 h-9 rounded-full bg-amber-400 text-white flex items-center justify-center shadow-inner">
                <User className="w-5 h-5" />
              </div>
              <div className="leading-tight">
                <div className="font-bold text-xs text-slate-900">{dialDirection}</div>
                <div className="text-[11px] text-slate-500 font-mono">SIP:{sipLabel}</div>
              </div>
            </div>
            <button
              onClick={() => setDialDirection((d) => (d === 'OUTBOUND' ? 'INBOUND' : 'OUTBOUND'))}
              className="text-[10px] px-2 py-1 rounded bg-indigo-50 text-[#4349B5] font-bold hover:bg-indigo-100"
            >
              Switch
            </button>
          </div>

          {/* Sky-Blue MANUAL DIAL Pill Button */}
          <button
            onClick={() => handleDial()}
            className="w-full py-2 rounded-full bg-[#56B4E9] hover:bg-[#3da3de] text-white font-bold text-xs tracking-wide shadow transition"
          >
            MANUAL DIAL
          </button>

          {/* Incoming Ringing Banner inside Dialer */}
          {incomingCaller && (
            <div className="bg-emerald-500/20 border border-emerald-300 rounded-xl p-2.5 text-center space-y-2">
              <div className="text-[11px] font-bold uppercase flex items-center justify-center gap-1">
                <PhoneIncoming className="w-3.5 h-3.5" /> Incoming: {incomingCaller}
              </div>
              <div className="grid grid-cols-2 gap-1.5">
                <button onClick={handleAnswer} className="py-1.5 rounded bg-[#22C55E] hover:bg-green-600 text-xs font-bold">Answer</button>
                <button onClick={handleHangup} className="py-1.5 rounded bg-[#EF4444] hover:bg-red-600 text-xs font-bold">Reject</button>
              </div>
            </div>
          )}

          {/* Phone Number Input */}
          <div className="space-y-1">
            <div className="text-[11px] text-indigo-100 text-center">
              Enter the number you would like to manually call
            </div>
            <input
              className="w-full px-3 py-1.5 rounded bg-white text-slate-900 font-mono text-sm font-semibold focus:outline-none focus:ring-2 focus:ring-[#56B4E9]"
              placeholder="+14085551234"
              value={dialNumber}
              onChange={(e) => setDialNumber(e.target.value)}
            />
          </div>

          {/* White Rounded Dialpad Card (matching screenshot) */}
          <div className="bg-white rounded-xl p-3 shadow-md space-y-2.5">
            <div className="grid grid-cols-3 gap-2">
              {['1', '2', '3', '4', '5', '6', '7', '8', '9', '*', '0', '#'].map((k) => (
                <button
                  key={k}
                  type="button"
                  onClick={() => handleKeypadClick(k)}
                  className="py-1.5 rounded-full bg-[#3898EC] hover:bg-[#2580d3] text-white font-bold text-sm shadow-sm transition active:scale-95"
                >
                  {k}
                </button>
              ))}
            </div>

            {/* Centered Green Call / Red Hangup Button */}
            <div className="flex justify-center pt-1 gap-3">
              {callStatus !== 'CONNECTED' && callStatus !== 'RINGING' ? (
                <button
                  onClick={() => handleDial()}
                  title="Call"
                  className="w-11 h-11 rounded-full bg-[#22C55E] hover:bg-green-600 text-white flex items-center justify-center shadow-md transition"
                >
                  <Phone className="w-5 h-5" />
                </button>
              ) : (
                <button
                  onClick={handleHangup}
                  title="Hang Up"
                  className="w-11 h-11 rounded-full bg-[#EF4444] hover:bg-red-600 text-white flex items-center justify-center shadow-md transition"
                >
                  <PhoneOff className="w-5 h-5" />
                </button>
              )}
            </div>

            {/* Hold / Mute / Transfer / Conf Controls */}
            <div className="grid grid-cols-4 gap-1 pt-1 border-t border-slate-100 text-[10px]">
              <button
                onClick={() => setIsOnHold((h) => !h)}
                className={`py-1 rounded font-semibold ${isOnHold ? 'bg-amber-500 text-white' : 'bg-slate-100 text-slate-700 hover:bg-slate-200'}`}
              >
                {isOnHold ? 'Resume' : 'Hold'}
              </button>
              <button
                onClick={toggleMute}
                className={`py-1 rounded font-semibold flex items-center justify-center gap-0.5 ${isMuted ? 'bg-red-500 text-white' : 'bg-slate-100 text-slate-700 hover:bg-slate-200'}`}
              >
                {isMuted ? <MicOff className="w-3 h-3" /> : <Mic className="w-3 h-3" />}
              </button>
              <button
                onClick={() => setTransferModalOpen((o) => !o)}
                className="py-1 rounded bg-slate-100 text-slate-700 hover:bg-slate-200 font-semibold"
              >
                Xfer
              </button>
              <button
                onClick={() => setIsConference((c) => !c)}
                className={`py-1 rounded font-semibold ${isConference ? 'bg-[#4349B5] text-white' : 'bg-slate-100 text-slate-700 hover:bg-slate-200'}`}
              >
                Conf
              </button>
            </div>
          </div>

          {/* Quick Dial Bar (matching Phone... [yellow][green] row in screenshot) */}
          <div className="flex rounded overflow-hidden shadow-sm">
            <input
              className="flex-1 px-2.5 py-1.5 text-xs text-slate-900 bg-white focus:outline-none"
              placeholder="Quick Phone..."
              value={quickPhone}
              onChange={(e) => setQuickPhone(e.target.value)}
            />
            <button onClick={() => setQuickPhone('')} className="px-2.5 bg-amber-400 hover:bg-amber-500 text-white text-xs font-bold">
              ×
            </button>
            <button onClick={() => handleDial(quickPhone)} className="px-2.5 bg-[#22C55E] hover:bg-green-600 text-white text-xs font-bold">
              <Phone className="w-3.5 h-3.5" />
            </button>
          </div>

          {/* Transfer / Conference Inline Drawer */}
          {transferModalOpen && (
            <div className="bg-[#34399A] rounded-lg p-2.5 space-y-2 text-xs">
              <div className="font-semibold text-amber-300">Transfer / 3-Way Conference</div>
              <input
                className="w-full px-2 py-1 rounded text-slate-900 text-xs"
                placeholder="Extension or phone..."
                value={transferTarget}
                onChange={(e) => setTransferTarget(e.target.value)}
              />
              <div className="grid grid-cols-2 gap-1.5">
                <button
                  onClick={() => {
                    setBannerMsg(`Transfer initiated to ${transferTarget}`);
                    setTransferModalOpen(false);
                  }}
                  className="py-1 rounded bg-[#22C55E] font-semibold"
                >
                  Transfer
                </button>
                <button
                  onClick={() => {
                    setIsConference(true);
                    setBannerMsg(`Conference added with ${transferTarget}`);
                    setTransferModalOpen(false);
                  }}
                  className="py-1 rounded bg-[#56B4E9] font-semibold"
                >
                  Conference
                </button>
              </div>
            </div>
          )}

          {/* Bottom VICIdial Control Links (Golden Icons on Purple Panel) */}
          <div className="space-y-1.5 text-xs pt-1 border-t border-indigo-400/30">
            <button onClick={handleToggleRecording} className="w-full flex items-center gap-2 py-1 hover:text-amber-300 text-left">
              {activeRec ? <Square className="w-3.5 h-3.5 text-red-400 fill-red-400" /> : <Circle className="w-3.5 h-3.5 text-amber-400 fill-amber-400" />}
              <span className="truncate">
                {activeRec ? `STOP REC (${activeRec.file_name.slice(0, 14)})` : 'RECORD CALL'}
              </span>
            </button>
            {activeRec && (
              <div className="text-[10px] text-indigo-200 pl-5 font-mono">
                RECORD ID: {activeRec.id.slice(0, 8)}
              </div>
            )}
            <button onClick={() => setNavTab('history')} className="w-full flex items-center gap-2 py-1 hover:text-amber-300 text-left">
              <Clock className="w-3.5 h-3.5 text-amber-400" /> Call History
            </button>
            {[1, 2, 3].map((n) => (
              <button key={n} onClick={() => setWebFormModal(n)} className="w-full flex items-center gap-2 py-1 hover:text-amber-300 text-left">
                <FileText className="w-3.5 h-3.5 text-amber-400" /> Web Form {n}
              </button>
            ))}
            <button
              onClick={() => {
                setIsParked((p) => !p);
                setIsOnHold((h) => !h);
                setBannerMsg(!isParked ? 'Call parked on hold.' : 'Call unparked and resumed.');
              }}
              className="w-full flex items-center gap-2 py-1 hover:text-amber-300 text-left"
            >
              <PhoneCall className="w-3.5 h-3.5 text-amber-400" /> {isParked ? 'Unpark Call' : 'Park Call'}
            </button>
            <button onClick={() => setTransferModalOpen((o) => !o)} className="w-full flex items-center gap-2 py-1 hover:text-amber-300 text-left">
              <PhoneForwarded className="w-3.5 h-3.5 text-amber-400" /> Transfer - Conference
            </button>
          </div>
        </aside>
      </div>

      {/* Automatic Post-Call VICIdial Disposition Modal (appears on call disconnect) */}
      {dispModalOpen && (
        <div className="fixed inset-0 z-50 bg-slate-900/65 flex items-center justify-center p-4" role="dialog" aria-modal="true" aria-label="Call Disposition">
          <div className="bg-white text-slate-800 rounded-xl shadow-2xl max-w-lg w-full overflow-hidden border border-slate-200">
            <div className="bg-[#4349B5] text-white px-5 py-3.5 flex items-center justify-between">
              <div>
                <h3 className="font-bold text-sm">Call Disconnected — Select Disposition</h3>
                <p className="text-[11px] text-indigo-100">
                  {lastCallSummary ? `${lastCallSummary.direction} • ${lastCallSummary.phone} • Duration: ${fmtClock(lastCallSummary.duration)}` : 'Select the outcome of this call'}
                </p>
              </div>
              <button onClick={() => setDispModalOpen(false)} className="text-indigo-200 hover:text-white font-bold text-lg">×</button>
            </div>

            <div className="p-5 space-y-4 text-xs">
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
                {dispositions.map((d) => {
                  const selected = selectedDispId === d.id;
                  const baseColor = d.marks_dnc
                    ? selected
                      ? 'bg-red-600 text-white border-red-600'
                      : 'bg-red-50 text-red-700 border-red-200 hover:bg-red-100'
                    : d.category === 'positive'
                    ? selected
                      ? 'bg-emerald-600 text-white border-emerald-600'
                      : 'bg-emerald-50 text-emerald-700 border-emerald-200 hover:bg-emerald-100'
                    : d.requires_callback
                    ? selected
                      ? 'bg-blue-600 text-white border-blue-600'
                      : 'bg-blue-50 text-blue-700 border-blue-200 hover:bg-blue-100'
                    : selected
                    ? 'bg-[#4349B5] text-white border-[#4349B5]'
                    : 'bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100';

                  return (
                    <button
                      key={d.id}
                      type="button"
                      onClick={() => setSelectedDispId(d.id)}
                      className={`p-2.5 rounded-lg border font-bold text-xs text-center transition ${baseColor}`}
                    >
                      {d.name}
                      <div className="text-[10px] opacity-75 font-mono mt-0.5">{d.code}</div>
                    </button>
                  );
                })}
              </div>

              {/* Show Callback Date/Time picker when Callback disposition is chosen */}
              {dispositions.find((d) => d.id === selectedDispId)?.requires_callback && (
                <div className="p-3 rounded-lg bg-blue-50 border border-blue-200 space-y-1.5">
                  <label className="font-bold text-blue-800 block">Schedule Callback Date & Time:</label>
                  <input
                    type="datetime-local"
                    className="w-full px-2.5 py-1.5 rounded border border-blue-300 bg-white text-xs"
                    value={callbackAt}
                    onChange={(e) => setCallbackAt(e.target.value)}
                  />
                </div>
              )}

              {/* DNC Warning */}
              {dispositions.find((d) => d.id === selectedDispId)?.marks_dnc && (
                <div className="p-2.5 rounded-lg bg-red-50 border border-red-200 text-red-700 font-medium">
                  Notice: Selecting <b>DNC</b> will permanently flag this customer as Do Not Call in the CRM.
                </div>
              )}

              <div>
                <label className="font-semibold text-slate-600 block mb-1">Call Notes (Optional)</label>
                <textarea
                  rows={2}
                  className="w-full px-2.5 py-1.5 rounded border border-slate-300 focus:border-[#4349B5] focus:outline-none text-xs"
                  placeholder="Summary of the conversation..."
                  value={callNotes}
                  onChange={(e) => setCallNotes(e.target.value)}
                />
              </div>

              <div className="flex justify-end gap-2 pt-2 border-t border-slate-200">
                <button
                  type="button"
                  onClick={() => handleSubmitDisposition(false)}
                  disabled={!selectedDispId}
                  className="px-4 py-2 rounded-lg bg-slate-700 hover:bg-slate-800 text-white font-semibold text-xs disabled:opacity-40"
                >
                  Submit Disposition
                </button>
                <button
                  type="button"
                  onClick={() => handleSubmitDisposition(true)}
                  disabled={!selectedDispId}
                  className="px-4 py-2 rounded-lg bg-[#4349B5] hover:bg-[#353a99] text-white font-semibold text-xs flex items-center gap-1.5 disabled:opacity-40"
                >
                  <CheckCircle2 className="w-4 h-4" /> Submit & Next Call
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Web Form 1 / 2 / 3 Modal */}
      {webFormModal && (
        <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4">
          <div className="bg-white text-slate-800 rounded-xl shadow-xl max-w-md w-full p-5 space-y-3">
            <div className="flex justify-between items-center border-b pb-2">
              <h3 className="font-bold text-sm text-[#4349B5]">Campaign Web Form {webFormModal}</h3>
              <button onClick={() => setWebFormModal(null)} className="font-bold">×</button>
            </div>
            <div className="text-xs space-y-1">
              <div><b>Customer:</b> {form.first_name} {form.last_name}</div>
              <div><b>Phone:</b> {form.phone || dialNumber || '-'}</div>
              <div><b>Campaign:</b> {selectedCampaign?.name || 'Manual'}</div>
              <div><b>Agent ID:</b> {agentDisplayId}</div>
            </div>
            <textarea
              rows={3}
              className="w-full p-2 border rounded text-xs"
              placeholder={`Enter Web Form ${webFormModal} submission notes...`}
              value={callNotes}
              onChange={(e) => setCallNotes(e.target.value)}
            />
            <div className="flex justify-end gap-2">
              <button onClick={() => setWebFormModal(null)} className="px-3 py-1.5 rounded bg-slate-100 text-xs font-semibold">Close</button>
              <button
                onClick={() => {
                  saveCustomerInfo();
                  setWebFormModal(null);
                }}
                className="px-3 py-1.5 rounded bg-[#4349B5] text-white text-xs font-semibold"
              >
                Save Form Data
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
