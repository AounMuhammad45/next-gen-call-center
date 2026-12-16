import React, { createContext, useContext, useEffect, useRef, useState } from 'react';
import { apiRequest, clearTokens, getAccessToken, getWebSocketUrl, setTokens } from '../lib/api';
import { LANGUAGES } from '../lib/i18n';

export type ThemeChoice = 'light' | 'dark' | 'night' | 'system' | 'inherit';
export type ResolvedTheme = 'light' | 'dark' | 'night';

export interface UserInfo {
  id: string;
  email: string;
  full_name: string;
  phone?: string;
  role: 'super_admin' | 'company_admin' | 'supervisor' | 'agent';
  tenant_id: string | null;
  is_email_verified: boolean;
}

export interface UserPreferences {
  theme_preference: ThemeChoice;
  company_default_theme: 'light' | 'dark' | 'night' | 'system';
  effective_theme: 'light' | 'dark' | 'night' | 'system';
  language: string;
  timezone: string;
  date_format: string;
  time_format: string;
  sidebar_collapsed: boolean;
  notification_preferences: Record<string, boolean>;
}

export interface TenantInfo {
  id: string;
  slug: string;
  name: string;
  status: string;
}

export interface BrandingInfo {
  display_name: string;
  logo_url?: string | null;
  primary_color: string;
}

export interface SubscriptionInfo {
  id: string;
  plan_code: string;
  plan_name: string;
  status: string;
  billing_cycle: string;
  max_agents: number;
  current_period_end: string;
  features: Record<string, boolean>;
}

export interface WsEvent {
  event: string;
  payload: any;
  timestamp: string;
}

const DEFAULT_PREFS: UserPreferences = {
  theme_preference: 'dark',
  company_default_theme: 'dark',
  effective_theme: 'dark',
  language: 'en',
  timezone: 'UTC',
  date_format: 'YYYY-MM-DD',
  time_format: '24h',
  sidebar_collapsed: false,
  notification_preferences: {
    call_alerts: true,
    campaign_alerts: true,
    maintenance_alerts: true,
    sound_enabled: true,
  },
};

interface AuthContextValue {
  user: UserInfo | null;
  tenant: TenantInfo | null;
  branding: BrandingInfo | null;
  subscription: SubscriptionInfo | null;
  preferences: UserPreferences;
  resolvedTheme: ResolvedTheme;
  loading: boolean;
  darkMode: boolean;
  wsConnected: boolean;
  lastWsEvent: WsEvent | null;
  setThemeChoice: (choice: ThemeChoice) => Promise<void>;
  updatePreferences: (patch: Record<string, any>) => Promise<void>;
  toggleDarkMode: () => void;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
  refreshMe: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

function computeResolvedTheme(effective: string, systemDark: boolean): ResolvedTheme {
  if (effective === 'night') return 'night';
  if (effective === 'dark') return 'dark';
  if (effective === 'light') return 'light';
  return systemDark ? 'dark' : 'light';
}

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<UserInfo | null>(null);
  const [tenant, setTenant] = useState<TenantInfo | null>(null);
  const [branding, setBranding] = useState<BrandingInfo | null>(null);
  const [subscription, setSubscription] = useState<SubscriptionInfo | null>(null);
  const [preferences, setPreferences] = useState<UserPreferences>(() => {
    const saved = (localStorage.getItem('nextgen_theme') as ThemeChoice) || 'dark';
    return { ...DEFAULT_PREFS, theme_preference: saved, effective_theme: saved === 'inherit' ? 'dark' : saved };
  });
  const [systemDark, setSystemDark] = useState(() =>
    typeof window !== 'undefined' ? window.matchMedia('(prefers-color-scheme: dark)').matches : false
  );
  const [loading, setLoading] = useState(true);
  const [wsConnected, setWsConnected] = useState(false);
  const [lastWsEvent, setLastWsEvent] = useState<WsEvent | null>(null);
  const wsRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    const mq = window.matchMedia('(prefers-color-scheme: dark)');
    const onChange = (e: MediaQueryListEvent) => setSystemDark(e.matches);
    mq.addEventListener('change', onChange);
    return () => mq.removeEventListener('change', onChange);
  }, []);

  const resolvedTheme = computeResolvedTheme(preferences.effective_theme, systemDark);

  // Apply Light / Dark / Night classes and RTL direction to <html>
  useEffect(() => {
    const root = document.documentElement;
    root.classList.remove('dark', 'night');
    if (resolvedTheme === 'dark') {
      root.classList.add('dark');
    } else if (resolvedTheme === 'night') {
      root.classList.add('dark', 'night');
    }
    localStorage.setItem('nextgen_theme', preferences.effective_theme);

    const langObj = LANGUAGES.find((l) => l.code === preferences.language);
    root.dir = langObj?.rtl ? 'rtl' : 'ltr';
    root.lang = preferences.language || 'en';
  }, [resolvedTheme, preferences.effective_theme, preferences.language]);

  const refreshMe = async () => {
    const token = getAccessToken();
    if (!token) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      const data = await apiRequest('/auth/me');
      if (!data || !data.user) {
        clearTokens();
        setUser(null);
        setTenant(null);
        return;
      }
      setUser(data.user);
      setTenant(data.tenant);
      setBranding(data.branding);
      setSubscription(data.subscription);
      if (data.preferences) {
        setPreferences({ ...DEFAULT_PREFS, ...data.preferences });
      }
    } catch {
      clearTokens();
      setUser(null);
      setTenant(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    refreshMe();
  }, []);

  // Connect authenticated tenant-isolated WebSocket (skip on serverless hosts without WS support)
  useEffect(() => {
    if (!user || window.location.hostname.endsWith('.vercel.app')) {
      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }
      setWsConnected(false);
      return;
    }

    let closed = false;
    let reconnectTimer: number | undefined;

    const connect = () => {
      if (closed) return;
      try {
        const ws = new WebSocket(getWebSocketUrl());
        wsRef.current = ws;
        ws.onopen = () => setWsConnected(true);
        ws.onclose = () => {
          setWsConnected(false);
          if (!closed) {
            reconnectTimer = window.setTimeout(connect, 5000);
          }
        };
        ws.onmessage = (evt) => {
          try {
            const parsed = JSON.parse(evt.data);
            setLastWsEvent(parsed);
          } catch {
            // ignore
          }
        };
      } catch {
        setWsConnected(false);
      }
    };

    connect();
    return () => {
      closed = true;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (wsRef.current) wsRef.current.close();
    };
  }, [user?.id]);

  const updatePreferences = async (patch: Record<string, any>) => {
    const updated = await apiRequest('/preferences/me', {
      method: 'PATCH',
      body: JSON.stringify(patch),
    });
    setPreferences((prev) => ({ ...prev, ...updated }));
    if (patch.full_name || patch.phone !== undefined) {
      setUser((prev) => (prev ? { ...prev, full_name: updated.full_name, phone: updated.phone } : prev));
    }
  };

  const setThemeChoice = async (choice: ThemeChoice) => {
    const effective = choice === 'inherit' ? preferences.company_default_theme : choice;
    setPreferences((prev) => ({ ...prev, theme_preference: choice, effective_theme: effective }));
    if (user) {
      try {
        await updatePreferences({ theme_preference: choice });
      } catch {
        // ignore network error
      }
    }
  };

  const toggleDarkMode = () => {
    const order: ThemeChoice[] = ['light', 'dark', 'night', 'system'];
    const idx = order.indexOf(preferences.effective_theme as ThemeChoice);
    const next = order[(idx + 1) % order.length];
    setThemeChoice(next);
  };

  const login = async (email: string, password: string) => {
    const res = await apiRequest('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    });
    const isAgentTab = new URLSearchParams(window.location.search).has('agent_id') || res.user?.role === 'agent';
    setTokens(res.access_token, res.refresh_token, isAgentTab);
    await refreshMe();
  };

  const logout = () => {
    const hasTabToken = Boolean(sessionStorage.getItem('nextgen_access_token'));
    if (hasTabToken) {
      sessionStorage.removeItem('nextgen_access_token');
      sessionStorage.removeItem('nextgen_refresh_token');
    } else {
      clearTokens();
    }
    setUser(null);
    setTenant(null);
    setBranding(null);
    setSubscription(null);
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        tenant,
        branding,
        subscription,
        preferences,
        resolvedTheme,
        loading,
        darkMode: resolvedTheme !== 'light',
        wsConnected,
        lastWsEvent,
        setThemeChoice,
        updatePreferences,
        toggleDarkMode,
        login,
        logout,
        refreshMe,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
