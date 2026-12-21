// Search strategies (step 4): HR approves or rejects; a posting can only be published with an approved strategy.
import { api } from '../../api.js';
import { renderActions } from '../../components/actions.js';
import { badge, card, empty, fmtDate, html, mount, pageHeader, section, tags } from '../../components/ui.js';

export async function render(el) {
  mount(el, html`${pageHeader('Search strategies', 'Channels proposed by recruiters. A posting can only be published once its strategy is approved.')}
    <div class="mb-4 flex gap-2 text-sm" role="tablist">${[['PROPOSED', 'To review'], ['', 'All']].map(([v, l], i) => html`<button data-tab="${v}" class="rounded-md px-3 py-1.5 ring-1 ring-slate-300 ${i === 0 ? 'bg-brand-600 text-white ring-brand-600' : 'bg-white'}">${l}</button>`)}</div>
    <div data-list></div>`);
  const box = el.querySelector('[data-list]');
  const load = (status) => section(box, () => api.get('/strategies', status ? { status } : {}), (rows) => (rows.length
    ? html`<div class="grid gap-4 md:grid-cols-2">${rows.map((s) => card(html`<a class="hover:underline" href="#/hr/postings/${s.posting_id}">${s.posting.title}</a> <span class="text-xs font-normal text-slate-500">posting v${s.posting.version}</span>`,
      html`<div class="space-y-2">${tags(s.channels, 'bg-brand-50 text-brand-700')}${s.note ? html`<p class="text-sm text-slate-600">${s.note}</p>` : ''}
        ${s.reject_reason ? html`<p class="text-sm text-rose-700">Rejected: ${s.reject_reason}</p>` : ''}
        <p class="text-xs text-slate-500">Proposed ${fmtDate(s.created_at)}</p><div data-act="${s.id}" class="pt-1"></div></div>`, badge(s.status)))}</div>`
    : empty('No strategy here'))).then((rows) => {
    (rows || []).forEach((s) => renderActions(box.querySelector(`[data-act="${s.id}"]`), 'strategy', s.id, s.actions, { onDone: () => load(status) }));
  });
  el.querySelectorAll('[data-tab]').forEach((b) => b.addEventListener('click', () => {
    el.querySelectorAll('[data-tab]').forEach((x) => { x.className = 'rounded-md px-3 py-1.5 ring-1 ring-slate-300 bg-white'; });
    b.className = 'rounded-md px-3 py-1.5 ring-1 bg-brand-600 text-white ring-brand-600';
    load(b.dataset.tab);
  }));
  load('PROPOSED');
}
