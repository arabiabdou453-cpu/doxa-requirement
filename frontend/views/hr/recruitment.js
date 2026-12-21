// One recruitment, whole history on one screen: request → posting versions → strategy → applications → interviews → decisions.
import { api } from '../../api.js';
import { timeline } from '../../components/timeline.js';
import { badge, card, errorBox, html, loading, mount, pageHeader } from '../../components/ui.js';

export async function render(el, { id }) {
  mount(el, loading());
  let r;
  try { r = await api.get(`/recruitments/${id}/timeline`); } catch (e) { mount(el, errorBox(e, false)); return; }
  const q = r.request;
  const counts = r.events.reduce((m, e) => { const k = e.entity; m[k] = (m[k] || 0) + 1; return m; }, {});
  mount(el, html`${pageHeader(`Recruitment #${q.id} — ${q.title}`, `${q.manager?.name || ''} · ${q.location} · ${q.headcount} position(s)`,
    html`${badge(q.status)}<a href="#/hr/requests/${q.id}" class="rounded-md bg-white px-3 py-1.5 text-sm ring-1 ring-slate-300">Request</a>${q.posting ? html`<a href="#/hr/postings/${q.posting.id}" class="rounded-md bg-white px-3 py-1.5 text-sm ring-1 ring-slate-300">Posting v${q.posting.version}</a>` : ''}`)}
    <div class="mb-4 flex flex-wrap gap-2 text-xs">${Object.entries(counts).map(([k, v]) => html`<span class="rounded-full bg-white px-3 py-1 ring-1 ring-slate-200">${k}: <b>${v}</b></span>`)}</div>
    ${card(`Timeline (${r.events.length} events)`, timeline(r.events, { showEntity: true }))}`);
}
