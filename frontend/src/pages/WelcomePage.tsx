import React from 'react';
import { Link } from 'react-router-dom';
import { Clock, Headphones, ShieldCheck } from 'lucide-react';

export const WelcomePage: React.FC = () => {
  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-50 via-white to-blue-50 text-slate-900 flex items-center justify-center p-4">
      <div className="w-full max-w-[580px] rounded-xl shadow-xl border border-[#9BB6D8] overflow-hidden bg-white">
        {/* Stylish Royal Blue Gradient Header Bar */}
        <div className="bg-gradient-to-r from-[#0B3D91] via-[#015B91] to-[#1D4ED8] px-5 py-3.5 flex items-center justify-between gap-4">
          {/* Stylish Next Gen Call Center Brand Badge */}
          <div className="bg-white/95 px-3 py-1.5 rounded-lg flex items-center gap-2.5 shadow-md select-none">
            <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-[#2563EB] via-[#4F46E5] to-[#7C3AED] flex items-center justify-center shadow-sm">
              <Headphones className="w-4 h-4 text-white" />
            </div>
            <div className="leading-none">
              <div className="font-extrabold tracking-tight text-sm bg-gradient-to-r from-[#0F2C67] via-[#1D4ED8] to-[#6D28D9] bg-clip-text text-transparent">
                NEXT GEN
              </div>
              <div className="text-[10px] font-bold tracking-[0.18em] text-slate-500 uppercase mt-0.5">
                CALL CENTER
              </div>
            </div>
          </div>

          {/* Header Title */}
          <div className="text-right">
            <h1 className="text-white font-bold text-lg tracking-wide">Welcome</h1>
            <p className="text-[11px] text-sky-100/90">Enterprise Dialer Portal</p>
          </div>
        </div>

        {/* Light Blue Content Panel */}
        <div className="bg-gradient-to-b from-[#D2E3F8] to-[#C2D7F2] min-h-[265px] flex flex-col items-center justify-center gap-4 py-10 px-6">
          <Link
            to="/agent-login"
            className="w-64 py-2.5 px-5 rounded-lg bg-white/85 hover:bg-white border border-[#9BB6D8] shadow-sm hover:shadow text-[#0B3D91] hover:text-[#1D4ED8] text-[16px] font-bold flex items-center justify-center gap-2.5 transition"
          >
            <Headphones className="w-4 h-4 text-[#2563EB]" />
            <span className="underline decoration-[#2563EB]/60 underline-offset-4">Agent Login</span>
          </Link>

          <Link
            to="/timeclock"
            className="w-64 py-2.5 px-5 rounded-lg bg-white/85 hover:bg-white border border-[#9BB6D8] shadow-sm hover:shadow text-[#0B3D91] hover:text-[#1D4ED8] text-[16px] font-bold flex items-center justify-center gap-2.5 transition"
          >
            <Clock className="w-4 h-4 text-[#4F46E5]" />
            <span className="underline decoration-[#4F46E5]/60 underline-offset-4">Timeclock</span>
          </Link>

          <Link
            to="/admin-login"
            className="w-64 py-2.5 px-5 rounded-lg bg-white/85 hover:bg-white border border-[#9BB6D8] shadow-sm hover:shadow text-[#0B3D91] hover:text-[#1D4ED8] text-[16px] font-bold flex items-center justify-center gap-2.5 transition"
          >
            <ShieldCheck className="w-4 h-4 text-[#7C3AED]" />
            <span className="underline decoration-[#7C3AED]/60 underline-offset-4">Administration</span>
          </Link>
        </div>
      </div>
    </div>
  );
};
