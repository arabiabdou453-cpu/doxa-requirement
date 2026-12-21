// Rendering helpers. `html` escapes every interpolated value unless wrapped in raw().
const RAW = Symbol('raw');
export const raw = (s) => ({ [RAW]: true, s: String(s ?? '') });

export function esc(v) {
  return String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

function val(v) {
  if (v === null || v === undefined || v === false) return '';
  if (Array.isArray(v)) return v.map(val).join('');
  if (typeof v === 'object' && v[RAW]) return v.s;
  return esc(v);
}

export function html(strings, ...values) {
  return raw(strings.reduce((out, s, i) => out + s + (i < values.length ? val(values[i]) : ''), ''));
}

export function mount(el, content) { el.innerHTML = typeof content === 'string' ? content : content.s; return el; }
export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

export function on(root, event, selector, handler) {
  root.addEventListener(event, (e) => {
    const t = e.target.closest(selector);
    if (t && root.contains(t)) handler(e, t);
  });
}

export function fmtDate(d) {
  if (!d) return '—';
  return new Date(d).toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' });
}
export function fmtDateTime(d) {
  if (!d) return '—';
  return new Date(d).toLocaleString('en-GB', { weekday: 'short', day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' });
}
export function ago(d) {
  const s = (Date.now() - new Date(d).getTime()) / 1000;
  if (s < 60) return 'just now';
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  return `${Math.floor(s / 86400)} d ago`;
}

export const ROLE_LABELS = {
  manager: 'Hiring manager', hr: 'HR director', recruiter: 'Recruiter', internal_evaluator: 'Evaluation coordinator',
  external_evaluator: 'Operational evaluator', candidate: 'Candidate',
};

// Status wording + colour. NEEDS_INFO is amber "Needs info", never confused with REJECTED (red).
const STATUS = {
  DRAFT: ['Draft', 'bg-slate-100 text-slate-700 ring-slate-300'],
  SUBMITTED: ['Submitted to HR', 'bg-sky-50 text-sky-700 ring-sky-300'],
  NEEDS_INFO: ['Needs info', 'bg-amber-50 text-amber-800 ring-amber-300'],
  APPROVED: ['Approved', 'bg-emerald-50 text-emerald-700 ring-emerald-300'],
  REJECTED: ['Rejected', 'bg-rose-50 text-rose-700 ring-rose-300'],
  PENDING_HR: ['Pending HR approval', 'bg-sky-50 text-sky-700 ring-sky-300'],
  PUBLISHED: ['Published', 'bg-emerald-600 text-white ring-emerald-600'],
  PROPOSED: ['Proposed', 'bg-sky-50 text-sky-700 ring-sky-300'],
  RECEIVED: ['Received', 'bg-slate-100 text-slate-700 ring-slate-300'],
  SHORTLISTED: ['Shortlisted', 'bg-indigo-50 text-indigo-700 ring-indigo-300'],
  INTERVIEW_SCHEDULED: ['Interviews', 'bg-violet-50 text-violet-700 ring-violet-300'],
  EVALUATED: ['Evaluated', 'bg-teal-50 text-teal-700 ring-teal-300'],
  SENT_TO_HR: ['Final review', 'bg-sky-50 text-sky-800 ring-sky-400'],
  DECIDED: ['Decided', 'bg-emerald-600 text-white ring-emerald-600'],
  CONFIRMED: ['Confirmed', 'bg-emerald-50 text-emerald-700 ring-emerald-300'],
  ALT_REQUESTED: ['Other date asked', 'bg-amber-50 text-amber-800 ring-amber-300'],
  WITHDRAWN: ['Evaluator withdrew', 'bg-orange-50 text-orange-700 ring-orange-300'],
  CANCELLED: ['Cancelled', 'bg-rose-50 text-rose-700 ring-rose-300'],
  COMPLETED: ['Completed', 'bg-teal-50 text-teal-700 ring-teal-300'],
  PENDING_BOTH: ['Waiting HR + manager', 'bg-slate-100 text-slate-700 ring-slate-300'],
  PENDING_HR_D: ['Waiting HR', 'bg-sky-50 text-sky-700 ring-sky-300'],
  PENDING_MANAGER: ['Waiting manager', 'bg-sky-50 text-sky-700 ring-sky-300'],
  CONFLICT: ['HR and manager disagree', 'bg-rose-50 text-rose-700 ring-rose-300'],
  FINAL: ['Final', 'bg-emerald-600 text-white ring-emerald-600'],
};

export function badge(status, { decision = false } = {}) {
  const key = decision && status === 'PENDING_HR' ? 'PENDING_HR_D' : status;
  const [label, cls] = STATUS[key] || [status, 'bg-slate-100 text-slate-700 ring-slate-300'];
  return html`<span class="inline-flex items-center whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset ${raw(cls)}">${label}</span>`;
}
export const statusLabel = (s) => (STATUS[s] || [s])[0];

const FLOWS = {
  request: ['DRAFT', 'SUBMITTED', 'APPROVED'],
  posting: ['DRAFT', 'PENDING_HR', 'APPROVED', 'PUBLISHED'],
  application: ['RECEIVED', 'SHORTLISTED', 'INTERVIEW_SCHEDULED', 'EVALUATED', 'SENT_TO_HR', 'DECIDED'],
  interview: ['PROPOSED', 'CONFIRMED', 'COMPLETED'],
};
const OFF_PATH = { NEEDS_INFO: 1, REJECTED: -1, ALT_REQUESTED: 0, WITHDRAWN: 0, CANCELLED: -1 };

// Horizontal status stepper; off-path states (Needs info, Rejected...) are shown at the step where they happen.
export function stepper(type, status) {
  const steps = FLOWS[type] || [];
  let idx = steps.indexOf(status);
  const off = !steps.includes(status);
  if (off) idx = OFF_PATH[status] ?? 0;
  return html`<ol class="flex flex-wrap items-center gap-y-2 text-xs">${steps.map((s, i) => {
    const done = idx >= 0 && i < idx;
    const cur = i === idx || (idx === -1 && i === steps.length - 1);
    const label = cur && off ? statusLabel(status) : statusLabel(s);
    const color = cur && off ? (status === 'REJECTED' || status === 'CANCELLED' ? 'bg-rose-600 text-white' : 'bg-amber-500 text-white')
      : cur ? 'bg-brand-600 text-white' : done ? 'bg-brand-100 text-brand-700' : 'bg-slate-100 text-slate-500';
    return html`<li class="flex items-center"><span class="rounded-full px-2.5 py-1 font-medium ${raw(color)}">${done ? '✓ ' : ''}${label}</span>${i < steps.length - 1 ? html`<span class="mx-1 h-px w-4 bg-slate-300"></span>` : ''}</li>`;
  })}</ol>`;
}

export const loading = (text = 'Loading…') => html`<div class="flex items-center gap-3 p-6 text-sm text-slate-500"><span class="h-4 w-4 animate-spin rounded-full border-2 border-slate-300 border-t-brand-600"></span>${text}</div>`;
export const empty = (title, hint = '') => html`<div class="rounded-lg border border-dashed border-slate-300 p-8 text-center"><p class="font-medium text-slate-700">${title}</p>${hint ? html`<p class="mt-1 text-sm text-slate-500">${hint}</p>` : ''}</div>`;
export const errorBox = (err, retry = true) => html`<div class="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800"><p class="font-medium">Something went wrong</p><p class="mt-1">${err?.message || err}</p>${retry ? html`<button data-retry class="mt-3 rounded-md bg-white px-3 py-1.5 text-xs font-medium ring-1 ring-rose-300 hover:bg-rose-100">Retry</button>` : ''}</div>`;

export const card = (title, body, extra = '') => html`<section class="rounded-xl border border-slate-200 bg-white shadow-sm"><header class="flex items-center justify-between gap-3 border-b border-slate-100 px-5 py-3"><h2 class="text-sm font-semibold text-slate-700">${title}</h2>${extra}</header><div class="p-5">${body}</div></section>`;

export const btn = (label, attrs = '', kind = 'primary') => {
  const cls = {
    primary: 'bg-brand-600 text-white hover:bg-brand-700 shadow-sm',
    secondary: 'bg-white text-slate-700 ring-1 ring-inset ring-slate-300 hover:bg-slate-50',
    danger: 'bg-white text-rose-700 ring-1 ring-inset ring-rose-300 hover:bg-rose-50',
    warn: 'bg-white text-amber-800 ring-1 ring-inset ring-amber-300 hover:bg-amber-50',
    ghost: 'text-brand-700 hover:bg-brand-50',
  }[kind];
  return html`<button ${raw(attrs)} class="inline-flex items-center justify-center gap-1.5 rounded-md px-3 py-1.5 text-sm font-medium disabled:opacity-50 ${raw(cls)}">${label}</button>`;
};

export const pageHeader = (title, subtitle = '', right = '') => html`<div class="mb-6 flex flex-wrap items-start justify-between gap-4"><div><h1 class="text-xl font-semibold text-slate-900">${title}</h1>${subtitle ? html`<p class="mt-1 text-sm text-slate-500">${subtitle}</p>` : ''}</div><div class="flex flex-wrap gap-2">${right}</div></div>`;

export const tags = (items, cls = 'bg-slate-100 text-slate-700') => html`<span class="inline-flex flex-wrap gap-1">${(items || []).map((t) => html`<span class="rounded px-1.5 py-0.5 text-xs ${raw(cls)}">${t}</span>`)}</span>`;

export const field = (label, value) => html`<div><dt class="text-xs font-medium uppercase tracking-wide text-slate-500">${label}</dt><dd class="mt-0.5 whitespace-pre-line text-sm text-slate-800">${value || '—'}</dd></div>`;

// Render an async section with loading / error (+retry) states.
export async function section(el, load, renderFn) {
  mount(el, loading());
  try {
    const data = await load();
    mount(el, renderFn(data));
    return data;
  } catch (e) {
    mount(el, errorBox(e));
    el.querySelector('[data-retry]')?.addEventListener('click', () => section(el, load, renderFn));
    return null;
  }
}
