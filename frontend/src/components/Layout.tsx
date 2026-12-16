import React, { useEffect, useState } from 'react';
import {
  Bell,
  ChevronLeft,
  ChevronRight,
  Headphones,
  Keyboard,
  LogOut,
  Maximize2,
  Menu,
  Minimize2,
  Monitor,
  Moon,
  Search,
  Settings2,
  Sparkles,
  Sun,
  Wifi,
  WifiOff,
  X,
} from 'lucide-react';
import { ThemeChoice, useAuth } from '../context/AuthContext';
import { apiRequest } from '../lib/api';
import { t } from '../lib/i18n';
import { PreferencesModal } from './PreferencesModal';

export interface NavItem {
  id: string;
  label: string;
  icon: React.ReactNode;
}

interface LayoutProps {
  navItems: NavItem[];
  activeTab: string;
  onSelectTab: (id: string) => void;
  title: string;
  children: React.ReactNode;
}

export const Layout: React.FC<LayoutProps> = ({
  navItems,
  activeTab,
  onSelectTab,
  title,
  children,
}) => {
  const {
    user,
    tenant,
    branding,
    preferences,
    resolvedTheme,
    setThemeChoice,
    updatePreferences,
    logout,
    wsConnected,
  } = useAuth();

  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(preferences.sidebar_collapsed);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [themeOpen, setThemeOpen] = useState(false);
  const [prefsOpen, setPrefsOpen] = useState(false);
  const [shortcutsOpen, setShortcutsOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState<any>(null);
  const [notifications, setNotifications] = useState<any[]>([]);

  useEffect(() => {
    setCollapsed(preferences.sidebar_collapsed);
  }, [preferences.sidebar_collapsed]);

  useEffect(() => {
    apiRequest('/support/notifications')
      .then(setNotifications)
      .catch(() => {});
  }, []);

  // Global keyboard shortcuts
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setSearchOpen((o) => !o);
      } else if (e.altKey && e.key.toLowerCase() === 'b') {
        e.preventDefault();
        toggleSidebarCollapsed();
      } else if (e.altKey && e.key.toLowerCase() === 'f') {
        e.preventDefault();
        toggleFullscreen();
      } else if (e.altKey && e.key.toLowerCase() === 'p') {
        e.preventDefault();
        setPrefsOpen((o) => !o);
      } else if (e.key === '?' && !['INPUT', 'TEXTAREA', 'SELECT'].includes((e.target as HTMLElement)?.tagName)) {
        e.preventDefault();
        setShortcutsOpen((o) => !o);
      } else if (e.key === 'Escape') {
        setSearchOpen(false);
        setShortcutsOpen(false);
        setPrefsOpen(false);
        setNotifOpen(false);
        setThemeOpen(false);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [collapsed]);

  useEffect(() => {
    if (searchQuery.trim().length < 2) {
      setSearchResults(null);
      return;
    }
    const timer = window.setTimeout(() => {
      apiRequest(`/search?q=${encodeURIComponent(searchQuery.trim())}`)
        .then(setSearchResults)
        .catch(() => {});
    }, 250);
    return () => clearTimeout(timer);
  }, [searchQuery]);

  const toggleSidebarCollapsed = () => {
    const next = !collapsed;
    setCollapsed(next);
    updatePreferences({ sidebar_collapsed: next }).catch(() => {});
  };

  const toggleFullscreen = async () => {
    try {
      if (!document.fullscreenElement) {
        await document.documentElement.requestFullscreen();
        setIsFullscreen(true);
      } else {
        await document.exitFullscreen();
        setIsFullscreen(false);
      }
    } catch {
      // ignore unsupported fullscreen
    }
  };

  const unreadCount = notifications.filter((n) => !n.is_read).length;

  const markRead = async (id: string) => {
    await apiRequest(`/support/notifications/${id}/read`, { method: 'POST' });
    setNotifications((prev) => prev.map((n) => (n.id === id ? { ...n, is_read: true } : n)));
  };

  const themeIcon =
    resolvedTheme === 'night' ? (
      <Sparkles className="w-4 h-4 text-indigo-400" />
    ) : resolvedTheme === 'dark' ? (
      <Moon className="w-4 h-4 text-blue-400" />
    ) : (
      <Sun className="w-4 h-4 text-amber-500" />
    );

  return (
    <div className="min-h-screen flex bg-slate-50 dark:bg-[#0B1020] night-bg">
      <a href="#main-content" className="sr-only focus:not-sr-only focus:p-2 bg-[#8B5CF6] text-white z-50">
        Skip to main content
      </a>

      {sidebarOpen && (
        <div
          className="fixed inset-0 bg-black/60 z-30 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Collapsible Deep Navy (#111827) Sidebar with Electric Purple (#8B5CF6) Accents */}
      <aside
        aria-label="Primary Sidebar Navigation"
        className={`fixed lg:static inset-y-0 left-0 z-40 night-sidebar bg-[#111827] text-slate-200 flex flex-col border-r border-[#1F2937] transition-all duration-200 ${
          collapsed ? 'lg:w-20 w-64' : 'w-64'
        } ${sidebarOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'}`}
      >
        <div className="h-16 px-4 flex items-center justify-between border-b border-[#1F2937]">
          <div className="flex items-center gap-2.5 overflow-hidden">
            <div className="w-9 h-9 rounded-lg bg-gradient-to-br from-[#8B5CF6] to-[#3B82F6] flex items-center justify-center shadow-lg shadow-purple-500/20 shrink-0">
              <Headphones className="w-5 h-5 text-white" />
            </div>
            {!collapsed && (
              <div className="leading-tight truncate">
                <div className="font-bold text-white tracking-tight text-sm truncate">
                  {branding?.display_name || 'NEXTGEN DIALER'}
                </div>
                <div className="text-[11px] text-[#A78BFA] font-semibold uppercase tracking-wider">
                  {user?.role.replace('_', ' ')}
                </div>
              </div>
            )}
          </div>
          <button
            className="lg:hidden text-slate-400 hover:text-white"
            aria-label="Close navigation menu"
            onClick={() => setSidebarOpen(false)}
          >
            <X className="w-5 h-5" />
          </button>
          <button
            className="hidden lg:inline-flex p-1 rounded hover:bg-[#1E293B] text-slate-400 hover:text-white"
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            title="Toggle Sidebar (Alt+B)"
            onClick={toggleSidebarCollapsed}
          >
            {collapsed ? <ChevronRight className="w-4 h-4" /> : <ChevronLeft className="w-4 h-4" />}
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto p-3 space-y-1">
          {navItems.map((item) => {
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                title={collapsed ? item.label : undefined}
                onClick={() => {
                  onSelectTab(item.id);
                  setSidebarOpen(false);
                }}
                className={`w-full flex items-center ${collapsed ? 'justify-center px-2' : 'gap-3 px-3.5'} py-2.5 rounded-lg text-sm font-medium transition ${
                  active
                    ? 'bg-[#8B5CF6] text-white shadow-md shadow-purple-500/25'
                    : 'text-slate-400 hover:bg-[#171F33] hover:text-white'
                }`}
              >
                <span className="shrink-0">{item.icon}</span>
                {!collapsed && <span className="truncate">{item.label}</span>}
              </button>
            );
          })}
        </nav>

        <div className="p-3 border-t border-slate-800 space-y-2">
          {!collapsed && (
            <div className="px-1">
              <div className="text-xs text-slate-300 font-medium truncate">{user?.full_name}</div>
              <div className="text-[11px] text-slate-500 truncate">{user?.email}</div>
            </div>
          )}
          <button
            onClick={() => setPrefsOpen(true)}
            title={t(preferences.language, 'preferences')}
            className="w-full flex items-center justify-center gap-2 px-2.5 py-2 rounded-lg bg-slate-800/80 hover:bg-slate-700 text-slate-200 text-xs font-medium transition"
          >
            <Settings2 className="w-4 h-4 shrink-0" />
            {!collapsed && <span>{t(preferences.language, 'preferences')}</span>}
          </button>
          <button
            onClick={logout}
            title={t(preferences.language, 'sign_out')}
            className="w-full flex items-center justify-center gap-2 px-2.5 py-2 rounded-lg bg-slate-800 hover:bg-red-600/90 text-slate-200 hover:text-white text-xs font-medium transition"
          >
            <LogOut className="w-4 h-4 shrink-0" />
            {!collapsed && <span>{t(preferences.language, 'sign_out')}</span>}
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-16 night-header bg-white dark:bg-[#111827]/95 backdrop-blur border-b border-slate-200 dark:border-[#1F2937] px-4 lg:px-6 flex items-center justify-between gap-3 sticky top-0 z-20">
          <div className="flex items-center gap-3 min-w-0">
            <button
              className="lg:hidden p-2 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800"
              aria-label="Open navigation menu"
              onClick={() => setSidebarOpen(true)}
            >
              <Menu className="w-5 h-5" />
            </button>
            <div className="truncate">
              <h1 className="text-base sm:text-lg font-semibold text-slate-900 dark:text-white truncate">{title}</h1>
              {tenant && (
                <p className="text-xs text-slate-500 dark:text-slate-400 truncate">
                  Tenant: <span className="font-medium text-blue-600 dark:text-blue-400">{tenant.name}</span> ({tenant.status})
                </p>
              )}
            </div>
          </div>

          <div className="flex items-center gap-1.5 sm:gap-2">
            {/* Global Search Trigger */}
            <button
              onClick={() => setSearchOpen(true)}
              aria-label="Open global search"
              className="hidden md:flex items-center gap-2 px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/70 text-xs text-slate-500 hover:text-slate-800 dark:hover:text-slate-200 transition"
            >
              <Search className="w-3.5 h-3.5" />
              <span>{t(preferences.language, 'search_placeholder')}</span>
            </button>
            <button
              onClick={() => setSearchOpen(true)}
              aria-label="Search"
              className="md:hidden p-2 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              <Search className="w-4 h-4" />
            </button>

            {/* WS Status */}
            <div
              className={`hidden sm:flex items-center gap-1 px-2 py-1 rounded-full text-xs font-medium ${
                wsConnected
                  ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-400'
                  : 'bg-amber-50 text-amber-700 dark:bg-amber-950/60 dark:text-amber-400'
              }`}
            >
              {wsConnected ? <Wifi className="w-3.5 h-3.5" /> : <WifiOff className="w-3.5 h-3.5" />}
              <span className="hidden xl:inline">{wsConnected ? 'Live' : 'Sync'}</span>
            </div>

            {/* Theme Selector Dropdown (Light / Dark / Night / System) */}
            <div className="relative">
              <button
                onClick={() => setThemeOpen((o) => !o)}
                aria-label="Select theme mode"
                title="Theme Mode (Light / Dark / Night / System)"
                className="p-2 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 flex items-center gap-1"
              >
                {themeIcon}
              </button>
              {themeOpen && (
                <div className="absolute right-0 mt-2 w-48 card p-1.5 shadow-xl z-50">
                  {(
                    [
                      ['light', t(preferences.language, 'theme_light'), <Sun className="w-3.5 h-3.5 text-amber-500" />],
                      ['dark', t(preferences.language, 'theme_dark'), <Moon className="w-3.5 h-3.5 text-blue-400" />],
                      ['night', t(preferences.language, 'theme_night'), <Sparkles className="w-3.5 h-3.5 text-indigo-400" />],
                      ['system', t(preferences.language, 'theme_system'), <Monitor className="w-3.5 h-3.5 text-slate-400" />],
                    ] as [ThemeChoice, string, React.ReactNode][]
                  ).map(([id, label, icon]) => (
                    <button
                      key={id}
                      onClick={() => {
                        setThemeChoice(id);
                        setThemeOpen(false);
                      }}
                      className={`w-full flex items-center gap-2 px-3 py-2 rounded-lg text-xs font-medium transition ${
                        preferences.effective_theme === id
                          ? 'bg-blue-600 text-white'
                          : 'hover:bg-slate-100 dark:hover:bg-slate-800'
                      }`}
                    >
                      {icon} <span>{label}</span>
                    </button>
                  ))}
                </div>
              )}
            </div>

            {/* Fullscreen Toggle */}
            <button
              onClick={toggleFullscreen}
              aria-label="Toggle fullscreen dashboard"
              title="Fullscreen (Alt+F)"
              className="hidden sm:inline-flex p-2 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              {isFullscreen ? <Minimize2 className="w-4 h-4" /> : <Maximize2 className="w-4 h-4" />}
            </button>

            {/* Keyboard Shortcuts */}
            <button
              onClick={() => setShortcutsOpen(true)}
              aria-label="Keyboard shortcuts"
              title="Keyboard Shortcuts (?)"
              className="hidden sm:inline-flex p-2 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              <Keyboard className="w-4 h-4" />
            </button>

            {/* Notification Center */}
            <div className="relative">
              <button
                onClick={() => setNotifOpen((o) => !o)}
                aria-label="Notifications"
                className="p-2 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 relative"
              >
                <Bell className="w-4 h-4 text-slate-600 dark:text-slate-300" />
                {unreadCount > 0 && (
                  <span className="absolute -top-0.5 -right-0.5 w-4 h-4 rounded-full bg-red-600 text-white text-[10px] flex items-center justify-center font-bold">
                    {unreadCount}
                  </span>
                )}
              </button>
              {notifOpen && (
                <div className="absolute right-0 mt-2 w-80 card p-3 shadow-xl z-50">
                  <div className="flex items-center justify-between mb-2">
                    <span className="font-semibold text-sm">{t(preferences.language, 'notifications')}</span>
                    <button
                      onClick={() => {
                        setNotifOpen(false);
                        setPrefsOpen(true);
                      }}
                      className="text-xs text-blue-600 hover:underline"
                    >
                      Preferences
                    </button>
                  </div>
                  {notifications.length === 0 ? (
                    <div className="text-xs text-slate-500 py-4 text-center">No notifications</div>
                  ) : (
                    <div className="space-y-2 max-h-72 overflow-y-auto">
                      {notifications.map((n) => (
                        <div
                          key={n.id}
                          onClick={() => markRead(n.id)}
                          className={`p-2.5 rounded-lg text-xs cursor-pointer border ${
                            n.is_read
                              ? 'border-slate-100 dark:border-slate-800 opacity-70'
                              : 'border-blue-200 dark:border-blue-900 bg-blue-50/50 dark:bg-blue-950/40'
                          }`}
                        >
                          <div className="font-semibold">{n.title}</div>
                          <div className="text-slate-500 dark:text-slate-400 mt-0.5">{n.message}</div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>
          </div>
        </header>

        <main id="main-content" className="flex-1 p-4 lg:p-8 max-w-7xl w-full mx-auto">
          {children}
        </main>
      </div>

      {/* Global Search Modal */}
      {searchOpen && (
        <div className="fixed inset-0 z-50 bg-black/60 flex items-start justify-center pt-20 p-4" role="dialog" aria-modal="true" aria-label="Global Search">
          <div className="card w-full max-w-xl p-4 space-y-3 shadow-2xl">
            <div className="flex items-center gap-2 border-b border-slate-200 dark:border-slate-800 pb-2">
              <Search className="w-4 h-4 text-slate-400" />
              <input
                autoFocus
                className="flex-1 bg-transparent text-sm focus:outline-none"
                placeholder="Search customers, phones, leads, campaigns, calls, recordings..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
              />
              <button onClick={() => setSearchOpen(false)} className="text-xs text-slate-500">ESC</button>
            </div>
            {searchResults ? (
              <div className="space-y-3 max-h-80 overflow-y-auto text-xs">
                {Object.entries(searchResults).map(([group, items]: [string, any]) =>
                  items.length > 0 ? (
                    <div key={group}>
                      <div className="uppercase font-bold text-slate-400 mb-1">{group}</div>
                      <div className="space-y-1">
                        {items.map((item: any) => (
                          <div key={item.id} className="p-2 rounded bg-slate-50 dark:bg-slate-800/70 flex justify-between">
                            <span className="font-medium">
                              {item.name || item.file_name || item.destination || item.phone}
                            </span>
                            <span className="text-slate-500">{item.phone || item.status || item.call_id?.slice(0, 8)}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  ) : null
                )}
                {Object.values(searchResults).every((arr: any) => arr.length === 0) && (
                  <div className="text-center text-slate-500 py-4">No matching records found.</div>
                )}
              </div>
            ) : (
              <div className="text-xs text-slate-500 py-3 text-center">Type at least 2 characters to search across your workspace.</div>
            )}
          </div>
        </div>
      )}

      {/* Keyboard Shortcuts Modal */}
      {shortcutsOpen && (
        <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4" role="dialog" aria-modal="true" aria-label="Keyboard Shortcuts">
          <div className="card w-full max-w-md p-5 space-y-3">
            <div className="flex justify-between items-center border-b border-slate-200 dark:border-slate-800 pb-2">
              <h3 className="font-bold text-sm flex items-center gap-2">
                <Keyboard className="w-4 h-4 text-blue-600" /> {t(preferences.language, 'shortcuts')}
              </h3>
              <button onClick={() => setShortcutsOpen(false)}><X className="w-4 h-4" /></button>
            </div>
            <div className="space-y-2 text-xs">
              {[
                ['Ctrl + K', 'Open Global Search'],
                ['Alt + B', 'Collapse / Expand Sidebar'],
                ['Alt + F', 'Toggle Fullscreen Dashboard'],
                ['Alt + P', 'Open Profile & Theme Preferences'],
                ['?', 'Show Keyboard Shortcuts'],
                ['Esc', 'Close Active Modal / Menu'],
              ].map(([k, d]) => (
                <div key={k} className="flex justify-between items-center py-1 border-b border-slate-100 dark:border-slate-800">
                  <span>{d}</span>
                  <kbd className="px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800 font-mono font-semibold">{k}</kbd>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      <PreferencesModal open={prefsOpen} onClose={() => setPrefsOpen(false)} />
    </div>
  );
};
