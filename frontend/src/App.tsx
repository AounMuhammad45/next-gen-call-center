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
  <BrowserRouter>
    <AuthProvider>
      <AppRouter />
    </AuthProvider>
  </BrowserRouter>
);

export default App;
