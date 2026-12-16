const API_BASE = import.meta.env.VITE_API_BASE_URL || '/api/v1';

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

export function getAccessToken(): string | null {
  return sessionStorage.getItem('nextgen_access_token') || localStorage.getItem('nextgen_access_token');
}

export function setTokens(access: string, refresh?: string, tabScoped = false) {
  if (tabScoped) {
    sessionStorage.setItem('nextgen_access_token', access);
    if (refresh) sessionStorage.setItem('nextgen_refresh_token', refresh);
  } else {
    sessionStorage.removeItem('nextgen_access_token');
    sessionStorage.removeItem('nextgen_refresh_token');
    localStorage.setItem('nextgen_access_token', access);
    if (refresh) localStorage.setItem('nextgen_refresh_token', refresh);
  }
}

export function clearTokens() {
  sessionStorage.removeItem('nextgen_access_token');
  sessionStorage.removeItem('nextgen_refresh_token');
  localStorage.removeItem('nextgen_access_token');
  localStorage.removeItem('nextgen_refresh_token');
}

export function getWebSocketUrl(): string {
  const token = getAccessToken() || '';
  const configured = import.meta.env.VITE_WS_BASE_URL;
  if (configured) {
    return `${configured.replace(/\/$/, '')}/ws?token=${encodeURIComponent(token)}`;
  }
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  return `${proto}//${window.location.host}/ws?token=${encodeURIComponent(token)}`;
}

export async function apiRequest<T = any>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const token = getAccessToken();
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string>),
  };

  if (!(options.body instanceof FormData) && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      detail = data.detail || JSON.stringify(data);
    } catch {
      // ignore
    }
    throw new ApiError(detail, res.status);
  }

  const contentType = res.headers.get('content-type') || '';
  if (contentType.includes('application/json')) {
    return res.json();
  }
  return (await res.text()) as unknown as T;
}

export async function downloadFile(path: string, filename: string) {
  const token = getAccessToken();
  const res = await fetch(`${API_BASE}${path}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!res.ok) {
    throw new ApiError(`Download failed (${res.status})`, res.status);
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
