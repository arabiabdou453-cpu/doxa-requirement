// Thin fetch wrapper: JWT header, JSON, {detail, code, fields} errors, 401 -> logout.
import { store } from './store.js';

const BASE = location.port === '5500' ? `${location.protocol}//${location.hostname}:8000/api` : '/api';

export class ApiError extends Error {
  constructor(status, body) {
    super(body?.detail || `HTTP ${status}`);
    this.status = status;
    this.code = body?.code;
    this.fields = body?.fields || {};
  }
}

async function request(method, path, body) {
  const headers = { 'Content-Type': 'application/json' };
  if (store.token) headers.Authorization = `Bearer ${store.token}`;
  let res;
  try {
    res = await fetch(BASE + path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  } catch {
    throw new ApiError(0, { detail: 'Server unreachable. Is the backend running?' });
  }
  const data = res.status === 204 ? null : await res.json().catch(() => null);
  if (res.status === 401 && store.token) { store.logout(); }
  if (!res.ok) throw new ApiError(res.status, data);
  return data;
}

export const api = {
  get: (p, params) => request('GET', p + qs(params)),
  post: (p, body = {}) => request('POST', p, body),
  patch: (p, body) => request('PATCH', p, body),
  action: (etype, id, action, payload = {}) => request('POST', `/entities/${etype}/${id}/actions/${action}`, payload),
  actions: (etype, id) => request('GET', `/entities/${etype}/${id}/actions`),
  async openFile(path) {
    const res = await fetch(BASE + path, { headers: { Authorization: `Bearer ${store.token}` } });
    if (!res.ok) throw new ApiError(res.status, await res.json().catch(() => null));
    const url = URL.createObjectURL(await res.blob());
    window.open(url, '_blank');
  },
};

export function qs(params) {
  if (!params) return '';
  const p = Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== '');
  return p.length ? '?' + new URLSearchParams(p).toString() : '';
}
