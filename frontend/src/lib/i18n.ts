export type SupportedLang = 'en' | 'es' | 'fr' | 'de' | 'ar' | 'ur';

export const LANGUAGES: { code: SupportedLang; label: string; rtl?: boolean }[] = [
  { code: 'en', label: 'English' },
  { code: 'es', label: 'Español' },
  { code: 'fr', label: 'Français' },
  { code: 'de', label: 'Deutsch' },
  { code: 'ar', label: 'العربية', rtl: true },
  { code: 'ur', label: 'اردو', rtl: true },
];

const DICT: Record<SupportedLang, Record<string, string>> = {
  en: {
    sign_out: 'Sign Out',
    search_placeholder: 'Global search (Ctrl+K)...',
    notifications: 'Notifications',
    preferences: 'Profile & Preferences',
    shortcuts: 'Keyboard Shortcuts',
    theme_light: 'Light Mode',
    theme_dark: 'Dark Mode',
    theme_night: 'Night Mode',
    theme_system: 'System Default',
    recordings: 'Call Recordings',
  },
  es: {
    sign_out: 'Cerrar Sesión',
    search_placeholder: 'Búsqueda global (Ctrl+K)...',
    notifications: 'Notificaciones',
    preferences: 'Perfil y Preferencias',
    shortcuts: 'Atajos de Teclado',
    theme_light: 'Modo Claro',
    theme_dark: 'Modo Oscuro',
    theme_night: 'Modo Nocturno',
    theme_system: 'Sistema',
    recordings: 'Grabaciones',
  },
  fr: {
    sign_out: 'Déconnexion',
    search_placeholder: 'Recherche globale (Ctrl+K)...',
    notifications: 'Notifications',
    preferences: 'Profil et Préférences',
    shortcuts: 'Raccourcis Clavier',
    theme_light: 'Mode Clair',
    theme_dark: 'Mode Sombre',
    theme_night: 'Mode Nuit',
    theme_system: 'Système',
    recordings: 'Enregistrements',
  },
  de: {
    sign_out: 'Abmelden',
    search_placeholder: 'Globale Suche (Strg+K)...',
    notifications: 'Benachrichtigungen',
    preferences: 'Profil & Einstellungen',
    shortcuts: 'Tastenkürzel',
    theme_light: 'Hellmodus',
    theme_dark: 'Dunkelmodus',
    theme_night: 'Nachtmodus',
    theme_system: 'Systemstandard',
    recordings: 'Anrufaufzeichnungen',
  },
  ar: {
    sign_out: 'تسجيل الخروج',
    search_placeholder: 'بحث شامل (Ctrl+K)...',
    notifications: 'الإشعارات',
    preferences: 'الملف الشخصي والتفضيلات',
    shortcuts: 'اختصارات لوحة المفاتيح',
    theme_light: 'الوضع الفاتح',
    theme_dark: 'الوضع الداكن',
    theme_night: 'الوضع الليلي',
    theme_system: 'افتراضي النظام',
    recordings: 'تسجيلات المكالمات',
  },
  ur: {
    sign_out: 'لاگ آؤٹ',
    search_placeholder: 'عالمی تلاش (Ctrl+K)...',
    notifications: 'اطلاعات',
    preferences: 'پروفائل اور ترجیحات',
    shortcuts: 'کی بورڈ شارٹ کٹس',
    theme_light: 'لائٹ موڈ',
    theme_dark: 'ڈارک موڈ',
    theme_night: 'نائٹ موڈ',
    theme_system: 'سسٹم ڈیفالٹ',
    recordings: 'کال ریکارڈنگز',
  },
};

export function t(lang: string | undefined, key: string): string {
  const code = (lang as SupportedLang) in DICT ? (lang as SupportedLang) : 'en';
  return DICT[code][key] || DICT.en[key] || key;
}

export function formatUserDateTime(
  iso: string | null | undefined,
  opts?: { timezone?: string; dateFormat?: string; timeFormat?: string }
): string {
  if (!iso) return '-';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  const tz = opts?.timezone || 'UTC';
  const hour12 = opts?.timeFormat === '12h';
  try {
    const parts = new Intl.DateTimeFormat('en-US', {
      timeZone: tz,
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      hour12,
    }).formatToParts(d);
    const get = (type: string) => parts.find((p) => p.type === type)?.value || '';
    const yyyy = get('year');
    const mm = get('month');
    const dd = get('day');
    const dateStr =
      opts?.dateFormat === 'MM/DD/YYYY'
        ? `${mm}/${dd}/${yyyy}`
        : opts?.dateFormat === 'DD/MM/YYYY'
        ? `${dd}/${mm}/${yyyy}`
        : `${yyyy}-${mm}-${dd}`;
    const dp = get('dayPeriod') ? ` ${get('dayPeriod')}` : '';
    return `${dateStr} ${get('hour')}:${get('minute')}${dp}`;
  } catch {
    return d.toLocaleString();
  }
}
