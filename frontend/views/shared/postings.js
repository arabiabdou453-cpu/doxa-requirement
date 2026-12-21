// Postings list (recruiter home / HR). Recruiter also sees approved requests waiting for a posting.
import { api } from '../../api.js';
import { dataTable } from '../../components/table.js';
import { toast } from '../../components/toast.js';
import { badge, btn, card, fmtDate, html, mount, pageHeader, section, tags } from '../../components/ui.js';
import { store } from '../../store.js';

const STATUS = { name: 'status', label: 'Status', options: [['DRAFT', 'Draft'], ['PENDING_HR', 'Pending HR'], ['APPROVED', 'Approved'], ['PUBLISHED', 'Published']].map(([value, label]) => ({ value, label })) };

export async function render(el) {
  const role = store.user.role;
  mount(el, html`${pageHeader(role === 'recruiter' ? 'My job postings' : 'Job postings', 'Every edit creates a new version; evaluations stay tied to the version they used.')}
    ${role === 'recruiter' ? html`<div class="mb-6" data-todo></div>` : ''}<div data-t></div>`);
  if (role === 'recruiter') {
    const box = el.querySelector('[data-todo]');
    const load = () => section(box, () => api.get('/requests', { status: 'APPROVED', size: 50 }), (r) => {
      const todo = r.items.filter((x) => !x.posting);
      if (!todo.length) return html``;
      return card(`Approved requests waiting for a posting (${todo.length})`, html`<ul class="divide-y divide-slate-100">${todo.map((x) => html`<li class="flex flex-wrap items-center justify-between gap-2 py-2">
        <div><a class="font-medium text-brand-700 hover:underline" href="#/recruiter/requests/${x.id}">${x.title}</a><div class="text-xs text-slate-500">${x.headcount} position(s) · ${x.location} · must: ${x.must_have.join(', ')}</div></div>
        ${btn('Create posting v1', `data-create="${x.id}"`)}</li>`)}</ul>`);
    });
    box.addEventListener('click', async (e) => {
      const b = e.target.closest('[data-create]');
      if (!b) return;
      b.disabled = true;
      try { const p = await api.post('/postings', { request_id: Number(b.dataset.create) }); toast('Posting created'); location.hash = `#/recruiter/postings/${p.id}`; } catch (err) { b.disabled = false; toast(err.message, 'error'); }
    });
    load();
  }
  dataTable(el.querySelector('[data-t]'), {
    fetch: (q) => api.get('/postings', q),
    columns: [
      { key: 'title', label: 'Posting', sort: 'title', render: (p) => html`<span class="font-medium">${p.title}</span> <span class="text-xs text-slate-500">v${p.version}</span><div class="text-xs text-slate-500">${p.request?.location}</div>` },
      { key: 'status', label: 'Status', sort: 'status', render: (p) => badge(p.status) },
      { key: 'must', label: 'Must have', render: (p) => tags(p.must_have, 'bg-rose-50 text-rose-700') },
      { key: 'strategy', label: 'Strategy', render: (p) => (p.strategy ? badge(p.strategy.status) : html`<span class="text-xs text-slate-400">none</span>`) },
      { key: 'apps', label: 'Applications', sort: 'application_count', render: (p) => html`<b>${p.application_count}</b> <span class="text-xs text-slate-500">${Object.entries(p.counts).map(([k, v]) => `${v} ${k.toLowerCase().replace(/_/g, ' ')}`).join(' · ')}</span>` },
      { key: 'created_at', label: 'Version date', sort: 'created_at', render: (p) => fmtDate(p.created_at) },
    ],
    filters: [STATUS], search: 'Search postings…', rowHref: (p) => `#/${role}/postings/${p.id}`, emptyTitle: 'No posting yet',
  });
}
