import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';
import { WelcomePage } from './pages/WelcomePage';
import { TimeclockPage } from './pages/TimeclockPage';
import { LoginPage } from './pages/LoginPage';
import { AgentLoginPage } from './pages/AgentLoginPage';
import { PlatformDashboard } from './pages/PlatformDashboard';
import { CompanyDashboard } from './pages/CompanyDashboard';
import { SupervisorDashboard } from './pages/SupervisorDashboard';
import { AgentDashboard } from './pages/AgentDashboard';
import { WallboardPage } from './pages/WallboardPage';

class AppErrorBoundary extends React.Component<
  { children: React.ReactNode },
  { hasError: boolean; message: string }
> {
  constructor(props: { children: React.ReactNode }) {
    super(props);
    this.state = { hasError: false, message: '' };
  }

  static getDerivedStateFromError(error: Error) {
    return { hasError: true, message: error?.message || 'Unexpected application error' };
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="min-h-screen bg-[#0B1020] text-white flex items-center justify-center p-6">
          <div className="max-w-md w-full bg-[#171F33] border border-[#24304B] rounded-xl p-6 space-y-4 text-center">
            <h2 className="text-lg font-bold text-red-400">Next Gen Call Center — Recovery</h2>
            <p className="text-xs text-slate-300 font-mono break-words">{this.state.message}</p>
            <button
              onClick={() => {
                localStorage.clear();
                sessionStorage.clear();
                window.location.href = '/';
              }}
              className="px-4 py-2 rounded-lg bg-[#8B5CF6] hover:bg-[#7C3AED] text-white text-sm font-semibold"
            >
              Reset Session & Reload
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}

const AppRouter: React.FC = () => {
  const { user, loading } = useAuth();
  const hasAgentInviteParam = new URLSearchParams(window.location.search).has('agent_id');

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-white text-[#015B91]">
        <div className="text-sm font-semibold tracking-wide">Loading Next Gen Call Center...</div>
      </div>
    );
  }

  // If opened via a copied Agent Login Link (?agent_id=...), open Agent Login directly
  if (hasAgentInviteParam && (!user || user.role !== 'agent')) {
    return <AgentLoginPage />;
  }

  if (!user) {
    return (
      <Routes>
        <Route path="/" element={<WelcomePage />} />
        <Route path="/welcome" element={<WelcomePage />} />
        <Route path="/agent-login" element={<AgentLoginPage />} />
        <Route path="/agent-login/:slug" element={<AgentLoginPage />} />
        <Route path="/timeclock" element={<TimeclockPage />} />
        <Route path="/admin-login" element={<LoginPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    );
  }

  if (window.location.pathname === '/wallboard') {
    return <WallboardPage />;
  }

  switch (user.role) {
    case 'super_admin':
      return <PlatformDashboard />;
    case 'company_admin':
      return <CompanyDashboard />;
    case 'supervisor':
      return <SupervisorDashboard />;
    case 'agent':
      return <AgentDashboard />;
    default:
      return <Navigate to="/" replace />;
  }
};

export const App: React.FC = () => (
  <AppErrorBoundary>
    <BrowserRouter>
      <AuthProvider>
        <AppRouter />
      </AuthProvider>
    </BrowserRouter>
  </AppErrorBoundary>
);

export default App;
