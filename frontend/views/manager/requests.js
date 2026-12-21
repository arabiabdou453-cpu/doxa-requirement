import { api } from '../../api.js';
import { dataTable } from '../../components/table.js';
import { badge, fmtDate, html, mount, pageHeader } from '../../components/ui.js';

export const REQUEST_FILTER = { name: 'status', label: 'Status', options: ['DRAFT', 'SUBMITTED', 'NEEDS_INFO', 'APPROVED', 'REJECTED'].map((s) => ({ value: s, label: { DRAFT: 'Draft', SUBMITTED: 'Submitted', NEEDS_INFO: 'Needs info', APPROVED: 'Approved', REJECTED: 'Rejected' }[s] })) };

export function requestsTable(el, base) {
  return dataTable(el, {
    fetch: (q) => api.get('/requests', q),
    columns: [
      { key: 'title', label: 'Request', sort: 'title', render: (r) => html`<span class="font-medium">${r.title}</span><div class="text-xs text-slate-500">${r.headcount} position(s) · ${r.location || '—'}</div>` },
      { key: 'status', label: 'Status', sort: 'status', render: (r) => html`${badge(r.status)}${r.status === 'NEEDS_INFO' ? html`<div class="mt-1 max-w-xs text-xs text-amber-700">HR: ${r.info_request}</div>` : ''}${r.status === 'REJECTED' ? html`<div class="mt-1 max-w-xs text-xs text-rose-700">${r.reject_reason}</div>` : ''}` },
      { key: 'posting', label: 'Posting', render: (r) => (r.posting ? html`v${r.posting.version} ${badge(r.posting.status)}` : '—') },
      { key: 'manager', label: 'Manager', render: (r) => r.manager?.name },
      { key: 'updated_at', label: 'Updated', sort: 'updated_at', render: (r) => fmtDate(r.updated_at) },
    ],
    filters: [REQUEST_FILTER], search: 'Search requests…', sort: '-updated_at',
    rowHref: (r) => `${base}/${r.id}`, emptyTitle: 'No request', emptyHint: 'Create one with “New request”.',
  });
}

export async function render(el) {
  mount(el, html`${pageHeader('My recruitment requests', 'Follow every request without calling HR.', html`<a href="#/manager/new" class="rounded-md bg-brand-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-brand-700">+ New request</a>`)}<div data-t></div>`);
  requestsTable(el.querySelector('[data-t]'), '#/manager/requests');
}
