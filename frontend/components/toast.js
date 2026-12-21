import { html, mount } from './ui.js';

export function toast(message, kind = 'success') {
  const root = document.getElementById('toasts');
  const el = document.createElement('div');
  const cls = { success: 'border-emerald-300 bg-emerald-50 text-emerald-900', error: 'border-rose-300 bg-rose-50 text-rose-900',
    info: 'border-sky-300 bg-sky-50 text-sky-900' }[kind];
  el.className = `rounded-lg border px-4 py-3 text-sm shadow-lg transition ${cls}`;
  el.setAttribute('role', kind === 'error' ? 'alert' : 'status');
  mount(el, html`${message}`);
  root.appendChild(el);
  setTimeout(() => { el.style.opacity = '0'; setTimeout(() => el.remove(), 300); }, kind === 'error' ? 6000 : 3500);
}
