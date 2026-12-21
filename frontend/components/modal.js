import { html, mount } from './ui.js';

// Opens a modal; returns { el, close }. body is an html() value. Esc / backdrop click closes.
export function openModal(title, body, { wide = false } = {}) {
  const root = document.getElementById('modal-root');
  const el = document.createElement('div');
  el.className = 'fixed inset-0 z-50 flex items-end justify-center bg-slate-900/40 p-4 sm:items-center';
  mount(el, html`<div role="dialog" aria-modal="true" aria-label="${title}" class="max-h-[90vh] w-full ${wide ? 'max-w-3xl' : 'max-w-lg'} overflow-y-auto rounded-xl bg-white shadow-xl scroll-thin">
    <div class="flex items-center justify-between border-b border-slate-100 px-5 py-3"><h3 class="font-semibold">${title}</h3>
    <button data-close class="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600" aria-label="Close">✕</button></div>
    <div class="p-5" data-body>${body}</div></div>`);
  const close = () => { el.remove(); document.removeEventListener('keydown', onKey); };
  const onKey = (e) => { if (e.key === 'Escape') close(); };
  el.addEventListener('click', (e) => { if (e.target === el || e.target.closest('[data-close]')) close(); });
  document.addEventListener('keydown', onKey);
  root.appendChild(el);
  el.querySelector('input,textarea,select')?.focus();
  return { el, close, body: el.querySelector('[data-body]') };
}
