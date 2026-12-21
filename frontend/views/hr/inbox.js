// HR inbox: everything waiting for an HR decision, in process order.
import { api } from '../../api.js';
import { badge, card, fmtDate, html, mount, pageHeader, section, tags } from '../../components/ui.js';

const list = (items, row, none) => (items.length ? html`<ul class="divide-y divide-slate-100">${items.map(row)}</ul>` : html`<p class="text-sm text-slate-500">${none}</p>`);
const li = (href, title, sub, right) => html`<li><a href="${href}" class="flex items-center justify-between gap-3 py-2.5 hover:bg-slate-50"><div><p class="text-sm font-medium text-slate-800">${title}</p><p class="text-xs text-slate-500">${sub}</p></div>${right}</a></li>`;

export async function render(el) {
  mount(el, html`${pageHeader('HR inbox', 'Items waiting for you. Every action is recorded in the audit log.')}
    <div class="grid gap-6 lg:grid-cols-2">
      ${card('1 · Recruitment requests to review', html`<div data-req></div>`)}
      ${card('3 · Job postings to approve', html`<div data-post></div>`)}
      ${card('4 · Search strategies to approve', html`<div data-strat></div>`)}
      ${card('9 · Final decisions', html`<div data-dec></div>`)}
    </div>
    <div class="mt-6">${card('Recruitments (full history on one screen)', html`<div data-rec></div>`)}</div>`);
  section(el.querySelector('[data-req]'), () => api.get('/requests', { status: 'SUBMITTED', size: 50 }), (r) => list(r.items,
    (x) => li(`#/hr/requests/${x.id}`, x.title, `${x.manager?.name || ''} · ${x.headcount} position(s) · ${fmtDate(x.created_at)}`, badge(x.status)), 'Nothing to review.'));
  section(el.querySelector('[data-post]'), () => api.get('/postings', { status: 'PENDING_HR', size: 50 }), (r) => list(r.items,
    (p) => li(`#/hr/postings/${p.id}`, `${p.title} (v${p.version})`, `must: ${p.must_have.join(', ')}`, badge(p.status)), 'No posting waiting.'));
  section(el.querySelector('[data-strat]'), () => api.get('/strategies', { status: 'PROPOSED' }), (rows) => list(rows,
    (s) => li(`#/hr/postings/${s.posting_id}`, `${s.posting.title} (v${s.posting.version})`, s.channels.join(' · '), badge(s.status)), 'No strategy waiting.'));
  section(el.querySelector('[data-dec]'), () => api.get('/applications', { status: 'SENT_TO_HR', size: 50 }), (r) => list(r.items,
    (a) => li(`#/hr/applications/${a.id}`, a.candidate.name, a.posting.title, badge(a.decision_state, { decision: true })), 'No file waiting for a decision.'));
  section(el.querySelector('[data-rec]'), () => api.get('/recruitments'), (rows) => list(rows,
    (x) => li(`#/hr/recruitments/${x.id}`, x.title, `${x.location || ''} · ${fmtDate(x.created_at)}`, html`<span class="flex items-center gap-2">${tags([`${x.headcount} pos.`])}${badge(x.status)}</span>`), 'No recruitment yet.'));
}
