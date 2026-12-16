import React, { useEffect, useRef, useState } from 'react';
import {
  Mic,
  MicOff,
  Pause,
  Phone,
  PhoneForwarded,
  PhoneOff,
  Play,
  Radio,
} from 'lucide-react';
import { Inviter, Registerer, SessionState, UserAgent } from 'sip.js';

interface SoftphoneProps {
  sipConfig: {
    extension_number: string;
    sip_username: string;
    sip_password: string;
    wss_url: string;
    sip_domain: string;
    webrtc_enabled: boolean;
  } | null;
  telephonyStatus: {
    connected: boolean;
    error?: string | null;
  } | null;
  destination: string;
  onDestinationChange: (val: string) => void;
  onOriginateBackend: (dest: string) => Promise<void>;
}

export const Softphone: React.FC<SoftphoneProps> = ({
  sipConfig,
  telephonyStatus,
  destination,
  onDestinationChange,
  onOriginateBackend,
}) => {
  const [sipState, setSipState] = useState<'unconfigured' | 'connecting' | 'registered' | 'error'>('unconfigured');
  const [sipError, setSipError] = useState<string>('');
  const [inCall, setInCall] = useState(false);
  const [incomingInvitation, setIncomingInvitation] = useState<any>(null);
  const [incomingCaller, setIncomingCaller] = useState<string>('');
  const [callSeconds, setCallSeconds] = useState(0);
  const [muted, setMuted] = useState(false);
  const [onHold, setOnHold] = useState(false);
  const [transferTarget, setTransferTarget] = useState('');
  const uaRef = useRef<UserAgent | null>(null);
  const sessionRef = useRef<any>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);

  useEffect(() => {
    if (!inCall) {
      setCallSeconds(0);
      return;
    }
    const timer = window.setInterval(() => setCallSeconds((s) => s + 1), 1000);
    return () => clearInterval(timer);
  }, [inCall]);

  useEffect(() => {
    if (!sipConfig || !sipConfig.webrtc_enabled) {
      setSipState('unconfigured');
      return;
    }

    let cancelled = false;
    const initSip = async () => {
      setSipState('connecting');
      setSipError('');
      try {
        const uri = UserAgent.makeURI(`sip:${sipConfig.sip_username}@${sipConfig.sip_domain}`);
        if (!uri) throw new Error('Invalid SIP URI');

        const ua = new UserAgent({
          uri,
          authorizationUsername: sipConfig.sip_username,
          authorizationPassword: sipConfig.sip_password,
          transportOptions: { server: sipConfig.wss_url },
          logLevel: 'error',
        });

        ua.delegate = {
          onInvite: (invitation) => {
            sessionRef.current = invitation;
            setIncomingInvitation(invitation);
            setIncomingCaller(invitation.remoteIdentity?.uri?.user || 'Incoming Caller');
            invitation.stateChange.addListener((st) => {
              if (st === SessionState.Established) {
                setIncomingInvitation(null);
                setInCall(true);
              }
              if (st === SessionState.Terminated) {
                setIncomingInvitation(null);
                setInCall(false);
                sessionRef.current = null;
              }
            });
          },
        };

        await ua.start();
        const registerer = new Registerer(ua);
        await registerer.register();
        if (!cancelled) {
          uaRef.current = ua;
          setSipState('registered');
        }
      } catch (err: any) {
        if (!cancelled) {
          setSipState('error');
          setSipError(err?.message || 'Asterisk WebRTC WSS unreachable');
        }
      }
    };

    initSip();
    return () => {
      cancelled = true;
      uaRef.current?.stop().catch(() => {});
      uaRef.current = null;
    };
  }, [sipConfig?.sip_username, sipConfig?.wss_url]);

  const handleDial = async () => {
    if (!destination.trim()) return;
    if (sipState === 'registered' && uaRef.current && sipConfig) {
      try {
        const target = UserAgent.makeURI(`sip:${destination.trim()}@${sipConfig.sip_domain}`);
        if (!target) return;
        const inviter = new Inviter(uaRef.current, target);
        sessionRef.current = inviter;
        inviter.stateChange.addListener((st) => {
          if (st === SessionState.Established) setInCall(true);
          if (st === SessionState.Terminated) {
            setInCall(false);
            sessionRef.current = null;
          }
        });
        await inviter.invite();
        setInCall(true);
        return;
      } catch (err: any) {
        setSipError(err?.message || 'SIP invite failed');
      }
    }
    // Fall back to backend Asterisk ARI origination (which enforces real Asterisk connectivity)
    await onOriginateBackend(destination.trim());
  };

  const handleHangup = async () => {
    try {
      await sessionRef.current?.bye?.();
      await sessionRef.current?.cancel?.();
    } catch {
      // ignore
    }
    setInCall(false);
    setOnHold(false);
  };

  const handleTransfer = async () => {
    if (!transferTarget.trim() || !sessionRef.current || !sipConfig) return;
    const target = UserAgent.makeURI(`sip:${transferTarget.trim()}@${sipConfig.sip_domain}`);
    if (target) {
      try {
        await sessionRef.current.refer(target);
      } catch (err: any) {
        setSipError(err?.message || 'Transfer failed');
      }
    }
  };

  const handleAnswerIncoming = async () => {
    if (!incomingInvitation) return;
    try {
      await incomingInvitation.accept();
      setIncomingInvitation(null);
      setInCall(true);
    } catch (err: any) {
      setSipError(err?.message || 'Failed to answer incoming call');
    }
  };

  const handleRejectIncoming = async () => {
    if (!incomingInvitation) return;
    try {
      await incomingInvitation.reject();
    } catch {
      // ignore
    }
    setIncomingInvitation(null);
  };

  const formatTimer = (s: number) =>
    `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`;

  const keypad = ['1', '2', '3', '4', '5', '6', '7', '8', '9', '*', '0', '#'];

  return (
    <div className="card p-5 space-y-4 border-[#8B5CF6]/40">
      <audio ref={audioRef} autoPlay />
      <div className="flex items-center justify-between">
        <div>
          <h3 className="font-semibold text-slate-900 dark:text-white flex items-center gap-2">
            <Radio className="w-4 h-4 text-[#8B5CF6]" /> Inbound & Outbound Dialer
          </h3>
          <p className="text-xs text-slate-400">
            {sipConfig ? `Ext ${sipConfig.extension_number} (${sipConfig.sip_username})` : 'WebRTC Softphone (SIP.js)'}
          </p>
        </div>
        <span
          className={`px-2.5 py-1 rounded-full text-xs font-semibold ${
            sipState === 'registered'
              ? 'bg-[#22C55E]/20 text-[#22C55E]'
              : sipState === 'connecting'
              ? 'bg-[#3B82F6]/20 text-[#3B82F6]'
              : 'bg-[#F59E0B]/20 text-[#F59E0B]'
          }`}
        >
          {sipState === 'registered'
            ? 'Inbound/Outbound Ready'
            : sipState === 'connecting'
            ? 'Connecting SIP...'
            : 'Asterisk Offline'}
        </span>
      </div>

      {incomingInvitation && (
        <div className="p-3 rounded-xl bg-[#22C55E]/15 border border-[#22C55E] space-y-2">
          <div className="text-xs font-bold text-[#22C55E] uppercase animate-pulse">Incoming Call Ringing</div>
          <div className="font-mono font-bold text-base">{incomingCaller}</div>
          <div className="grid grid-cols-2 gap-2">
            <button onClick={handleAnswerIncoming} className="btn-success text-xs py-2">Answer Inbound</button>
            <button onClick={handleRejectIncoming} className="btn-danger text-xs py-2">Reject</button>
          </div>
        </div>
      )}

      {inCall && (
        <div className="text-center py-1.5 rounded-lg bg-[#22C55E]/15 text-[#22C55E] font-mono text-sm font-bold">
          ● ON CALL — {formatTimer(callSeconds)}
        </div>
      )}

      {(!telephonyStatus?.connected || sipState === 'error') && (
        <div className="text-xs bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800 text-amber-800 dark:text-amber-300 rounded-lg p-2.5">
          {sipError || telephonyStatus?.error || 'Asterisk PBX is not connected. Real SIP calls require a configured Asterisk server and authorized SIP trunk.'}
        </div>
      )}

      <input
        className="input font-mono text-base tracking-wider"
        placeholder="+15551234567"
        value={destination}
        onChange={(e) => onDestinationChange(e.target.value)}
      />

      <div className="grid grid-cols-3 gap-2">
        {keypad.map((k) => (
          <button
            key={k}
            type="button"
            onClick={() => onDestinationChange(destination + k)}
            className="py-2 rounded-lg bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 font-semibold text-sm transition"
          >
            {k}
          </button>
        ))}
      </div>

      <div className="grid grid-cols-2 gap-2">
        {!inCall ? (
          <button onClick={handleDial} className="btn-success col-span-2 py-2.5">
            <Phone className="w-4 h-4" /> Dial Outbound Call
          </button>
        ) : (
          <>
            <button onClick={() => setMuted((m) => !m)} className="btn-secondary">
              {muted ? <MicOff className="w-4 h-4" /> : <Mic className="w-4 h-4" />}
              {muted ? 'Unmute' : 'Mute'}
            </button>
            <button onClick={() => setOnHold((h) => !h)} className="btn-secondary">
              {onHold ? <Play className="w-4 h-4" /> : <Pause className="w-4 h-4" />}
              {onHold ? 'Resume' : 'Hold'}
            </button>
            <button onClick={handleHangup} className="btn-danger col-span-2">
              <PhoneOff className="w-4 h-4" /> Hang Up
            </button>
          </>
        )}
      </div>

      {inCall && (
        <div className="flex gap-2 pt-2 border-t border-slate-200 dark:border-slate-800">
          <input
            className="input"
            placeholder="Transfer ext..."
            value={transferTarget}
            onChange={(e) => setTransferTarget(e.target.value)}
          />
          <button onClick={handleTransfer} className="btn-secondary shrink-0">
            <PhoneForwarded className="w-4 h-4" />
          </button>
        </div>
      )}
    </div>
  );
};
