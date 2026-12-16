import React, { useState } from 'react';
import { Bell, Globe, Moon, Monitor, Sparkles, Sun, User, X } from 'lucide-react';
import { ThemeChoice, useAuth } from '../context/AuthContext';
import { LANGUAGES } from '../lib/i18n';

interface PreferencesModalProps {
  open: boolean;
  onClose: () => void;
}

const COMMON_TIMEZONES = [
  'UTC',
  'America/New_York',
  'America/Chicago',
  'America/Denver',
  'America/Los_Angeles',
  'Europe/London',
  'Europe/Berlin',
  'Asia/Dubai',
  'Asia/Karachi',
  'Asia/Singapore',
  'Australia/Sydney',
];

export const PreferencesModal: React.FC<PreferencesModalProps> = ({ open, onClose }) => {
  const { user, preferences, updatePreferences } = useAuth();
  const [fullName, setFullName] = useState(user?.full_name || '');
  const [phone, setPhone] = useState(user?.phone || '');
  const [theme, setTheme] = useState<ThemeChoice>(preferences.theme_preference);
  const [language, setLanguage] = useState(preferences.language);
  const [timezone, setTimezone] = useState(preferences.timezone);
  const [dateFormat, setDateFormat] = useState(preferences.date_format);
  const [timeFormat, setTimeFormat] = useState(preferences.time_format);
  const [notifPrefs, setNotifPrefs] = useState<Record<string, boolean>>({
    call_alerts: true,
    campaign_alerts: true,
    subscription_alerts: true,
    maintenance_alerts: true,
    sound_enabled: true,
    ...(preferences.notification_preferences || {}),
  });
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState('');

  if (!open) return null;

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setSavedMsg('');
    try {
      await updatePreferences({
        full_name: fullName,
        phone,
        theme_preference: theme,
        language,
        timezone,
        date_format: dateFormat,
        time_format: timeFormat,
        notification_preferences: notifPrefs,
      });
      setSavedMsg('Preferences saved to your account.');
    } finally {
      setSaving(false);
    }
  };

  const themeOptions: { id: ThemeChoice; label: string; desc: string; icon: React.ReactNode }[] = [
    { id: 'light', label: 'Light Mode', desc: 'Crisp white surface', icon: <Sun className="w-4 h-4 text-amber-500" /> },
    { id: 'dark', label: 'Dark Mode', desc: 'High-contrast dark UI', icon: <Moon className="w-4 h-4 text-blue-400" /> },
    { id: 'night', label: 'Night Mode', desc: 'Low-glare night shift', icon: <Sparkles className="w-4 h-4 text-indigo-400" /> },
    { id: 'system', label: 'System Default', desc: 'Matches OS setting', icon: <Monitor className="w-4 h-4 text-slate-400" /> },
  ];

  return (
    <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4" role="dialog" aria-modal="true" aria-label="User Profile and Preferences">
      <div className="card w-full max-w-2xl max-h-[90vh] overflow-y-auto p-6 space-y-5">
        <div className="flex items-center justify-between border-b border-slate-200 dark:border-slate-800 pb-3">
          <h2 className="text-lg font-bold flex items-center gap-2">
            <User className="w-5 h-5 text-blue-600" /> Profile, Theme & Preferences
          </h2>
          <button onClick={onClose} aria-label="Close preferences" className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800">
            <X className="w-5 h-5" />
          </button>
        </div>

        {savedMsg && (
          <div className="p-2.5 rounded-lg bg-emerald-50 dark:bg-emerald-950/40 text-emerald-700 dark:text-emerald-300 text-xs font-medium">
            {savedMsg}
          </div>
        )}

        <form onSubmit={handleSave} className="space-y-5">
          {/* Profile */}
          <div className="grid sm:grid-cols-2 gap-3">
            <div>
              <label className="text-xs font-semibold block mb-1">Full Name</label>
              <input className="input" required value={fullName} onChange={(e) => setFullName(e.target.value)} />
            </div>
            <div>
              <label className="text-xs font-semibold block mb-1">Phone</label>
              <input className="input" value={phone} onChange={(e) => setPhone(e.target.value)} />
            </div>
          </div>

          {/* Theme Selector */}
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <label className="text-xs font-semibold uppercase text-slate-500">Appearance Theme</label>
              <button
                type="button"
                onClick={() => setTheme('inherit')}
                className={`text-xs px-2 py-0.5 rounded ${
                  theme === 'inherit' ? 'bg-blue-600 text-white' : 'text-blue-600 hover:underline'
                }`}
              >
                Use Company Default ({preferences.company_default_theme})
              </button>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              {themeOptions.map((opt) => (
                <button
                  type="button"
                  key={opt.id}
                  onClick={() => setTheme(opt.id)}
                  className={`p-3 rounded-lg border text-left transition ${
                    theme === opt.id
                      ? 'border-blue-600 bg-blue-50/70 dark:bg-blue-950/40'
                      : 'border-slate-200 dark:border-slate-800 hover:border-slate-400'
                  }`}
                >
                  <div className="flex items-center gap-1.5 font-semibold text-xs">
                    {opt.icon} {opt.label}
                  </div>
                  <div className="text-[11px] text-slate-500 mt-1">{opt.desc}</div>
                </button>
              ))}
            </div>
          </div>

          {/* Language, Timezone, Date & Time */}
          <div className="grid sm:grid-cols-2 gap-3 pt-2 border-t border-slate-200 dark:border-slate-800">
            <div>
              <label className="text-xs font-semibold flex items-center gap-1 mb-1">
                <Globe className="w-3.5 h-3.5" /> Language
              </label>
              <select className="input" value={language} onChange={(e) => setLanguage(e.target.value)}>
                {LANGUAGES.map((l) => (
                  <option key={l.code} value={l.code}>{l.label}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="text-xs font-semibold block mb-1">Time Zone</label>
              <select className="input" value={timezone} onChange={(e) => setTimezone(e.target.value)}>
                {COMMON_TIMEZONES.map((tz) => (
                  <option key={tz} value={tz}>{tz}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="text-xs font-semibold block mb-1">Date Format</label>
              <select className="input" value={dateFormat} onChange={(e) => setDateFormat(e.target.value)}>
                <option value="YYYY-MM-DD">YYYY-MM-DD</option>
                <option value="MM/DD/YYYY">MM/DD/YYYY</option>
                <option value="DD/MM/YYYY">DD/MM/YYYY</option>
              </select>
            </div>
            <div>
              <label className="text-xs font-semibold block mb-1">Time Format</label>
              <select className="input" value={timeFormat} onChange={(e) => setTimeFormat(e.target.value)}>
                <option value="24h">24-Hour (14:30)</option>
                <option value="12h">12-Hour (2:30 PM)</option>
              </select>
            </div>
          </div>

          {/* Notification Preferences */}
          <div className="pt-2 border-t border-slate-200 dark:border-slate-800 space-y-2">
            <label className="text-xs font-semibold uppercase text-slate-500 flex items-center gap-1.5">
              <Bell className="w-3.5 h-3.5" /> Notification Preferences
            </label>
            <div className="grid sm:grid-cols-2 gap-2 text-xs">
              {[
                ['call_alerts', 'Incoming & Missed Call Alerts'],
                ['campaign_alerts', 'Campaign & Emergency Stop Alerts'],
                ['maintenance_alerts', 'System Maintenance Notices'],
                ['sound_enabled', 'Desktop Audio Alert Chimes'],
              ].map(([key, label]) => (
                <label key={key} className="flex items-center gap-2 p-2 rounded-lg bg-slate-50 dark:bg-slate-800/60 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={Boolean(notifPrefs[key])}
                    onChange={(e) => setNotifPrefs({ ...notifPrefs, [key]: e.target.checked })}
                  />
                  <span>{label}</span>
                </label>
              ))}
            </div>
          </div>

          <div className="flex justify-end gap-2 pt-3 border-t border-slate-200 dark:border-slate-800">
            <button type="button" onClick={onClose} className="btn-secondary">Close</button>
            <button type="submit" disabled={saving} className="btn-primary">
              {saving ? 'Saving...' : 'Save Preferences'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
