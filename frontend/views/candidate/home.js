// Candidate space: my applications (plain-language status), my interviews (confirm / ask another date).
// Internal data (reject reasons, evaluations, notes) is never sent to this role by the API.
import { api } from '../../api.js';
import { renderActions } from '../../components/actions.js';
import { timeline } from '../../components/timeline.js';
import { card, empty, fmtDateTime, html, mount, pageHeader, section } from '../../components/ui.js';

const TONE = { REJECTED: 'bg-slate-100 text-slate-600', DECIDED: 'bg-emerald-50 text-emerald-700', RECEIVED: 'bg-sky-50 text-sky-700' };
const IV_LABEL = { PROPOSED: 'Please confirm', CONFIRMED: 'Confirmed', ALT_REQUESTED: 'New date requested', WITHDRAWN: 'Date may change', CANCELLED: 'Cancelled', COMPLETED: 'Done' };

export async function render(el) {
  mount(el, html`${pageHeader('My applications', 'Follow your applications and manage your interview appointments.')}
    <div class="grid gap-6 lg:grid-cols-2"><div>${card('My interviews', html`<div data-ivs></div>`)}</div><div data-apps class="space-y-4"></div></div>`);
  const refresh = () => render(el);
  const ivEl = el.querySelector('[data-ivs]');
  section(ivEl, () => api.get('/interviews', { size: 50, sort: 'slot_start' }), (r) => (r.items.length
    ? html`<ul class="space-y-3">${r.items.map((iv) => html`<li class="rounded-lg border border-slate-200 p-3">
      <div class="flex flex-wrap items-center justify-between gap-2"><p class="text-sm font-medium">${fmtDateTime(iv.slot_start)}</p>
        <span class="rounded-full px-2.5 py-0.5 text-xs font-medium ${iv.status === 'PROPOSED' ? 'bg-amber-50 text-amber-800 ring-1 ring-amber-300' : 'bg-slate-100 text-slate-700'}">${IV_LABEL[iv.status] || iv.status}</span></div>
      <p class="text-xs text-slate-500">${iv.posting_title} · ${iv.kind === 'role_play' ? 'Role play' : 'Interview'} with ${iv.evaluator?.name}${iv.focus ? ` · focus: ${iv.focus}` : ''}</p>
      ${iv.status === 'WITHDRAWN' ? html`<p class="mt-1 text-xs text-orange-700">The interviewer is no longer available. We will confirm a new arrangement shortly.</p>` : ''}
      <div data-ivact="${iv.id}" class="mt-2"></div></li>`)}</ul>`
    : empty('No interview yet'))).then((r) => {
    (r?.items || []).forEach((iv) => {
      const box = ivEl.querySelector(`[data-ivact="${iv.id}"]`);
      api.actions('interview', iv.id).then(({ actions }) => (actions.length ? renderActions(box, 'interview', iv.id, actions, { onDone: refresh }) : mount(box, html``)))
        .catch(() => mount(box, html``));
    });
  });
  const appsEl = el.querySelector('[data-apps]');
  section(appsEl, () => api.get('/applications', { size: 50 }), (r) => (r.items.length
    ? html`${r.items.map((a) => card(a.posting.title, html`<div class="mb-3 flex items-center gap-2"><span class="rounded-full px-2.5 py-0.5 text-xs font-medium ${TONE[a.status] || 'bg-indigo-50 text-indigo-700'}">${a.status_label}</span>
        ${a.status === 'DECIDED' ? html`<span class="text-xs text-slate-500">You will be contacted by HR.</span>` : ''}</div><div data-tl="${a.id}"></div>`))}`
    : empty('No application yet'))).then((r) => {
    (r?.items || []).forEach(async (a) => {
      const box = appsEl.querySelector(`[data-tl="${a.id}"]`);
      try { mount(box, timeline(await api.get(`/entities/application/${a.id}/timeline`))); } catch (e) { mount(box, html`<p class="text-xs text-rose-600">${e.message}</p>`); }
    });
  });
}
