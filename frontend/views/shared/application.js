// Application file: resume, interviews, evaluations, manager opinion, HR compare + dual decision, history.
import { api } from '../../api.js';
import { renderActions } from '../../components/actions.js';
import { mountCompare } from '../../components/compare.js';
import { evaluationsList, rubricForm } from '../../components/rubric.js';
import { timeline } from '../../components/timeline.js';
import { badge, btn, card, errorBox, fmtDateTime, html, loading, mount, pageHeader, section, stepper, tags } from '../../components/ui.js';
import { store } from '../../store.js';

const VERDICT = { selected: 'Select this candidate', none: 'Select no one' };

function decisionPanel(a) {
  const l = a.latest_decisions || {};
  const cell = (role, label) => {
    const d = l[role];
    return html`<div class="rounded-lg border ${d ? 'border-slate-300' : 'border-dashed border-slate-300'} p-3"><p class="text-xs font-medium uppercase text-slate-500">${label}</p>
      ${d ? html`<p class="mt-1 text-sm font-semibold ${d.verdict === 'selected' ? 'text-emerald-700' : 'text-slate-700'}">${VERDICT[d.verdict] || d.verdict}</p><p class="text-xs text-slate-500">${fmtDateTime(d.created_at)}${d.comment ? ` · ${d.comment}` : ''}</p>`
        : html`<p class="mt-1 text-sm text-slate-400">Waiting…</p>`}</div>`;
  };
  return html`<div class="space-y-3"><div class="flex items-center gap-2"><span class="text-sm text-slate-600">Decision state</span>${badge(a.decision_state, { decision: true })}</div>
    <div class="grid gap-2 sm:grid-cols-2">${cell('hr', 'HR director')}${cell('manager', 'Hiring manager')}</div>
    <p class="text-xs text-slate-500">The decision is final only when HR and the manager give the same verdict. Every vote is kept (append-only).</p>
    ${a.decisions?.length ? html`<details class="text-sm"><summary class="cursor-pointer text-slate-600">All votes (${a.decisions.length})</summary>
      <ol class="mt-2 space-y-1">${a.decisions.map((d) => html`<li class="text-xs"><b>${d.actor?.name}</b> (${d.actor_role}) → ${VERDICT[d.verdict] || d.verdict} · ${fmtDateTime(d.created_at)}${d.comment ? ` — ${d.comment}` : ''}</li>`)}</ol></details>` : ''}</div>`;
}

export async function render(el, { id }) {
  mount(el, loading());
  let a;
  try { a = await api.get(`/applications/${id}`); } catch (e) { mount(el, errorBox(e, false)); return; }
  const role = store.user.role;
  const refresh = () => render(el, { id });
  const showCompare = ['hr', 'manager'].includes(role) && ['EVALUATED', 'SENT_TO_HR', 'DECIDED'].includes(a.status);
  const showDecision = ['hr', 'manager', 'recruiter'].includes(role) && ['SENT_TO_HR', 'DECIDED'].includes(a.status);
  const canOpinion = role === 'manager' && ['SHORTLISTED', 'INTERVIEW_SCHEDULED', 'EVALUATED', 'SENT_TO_HR'].includes(a.status);
  const postingHref = ['hr', 'recruiter', 'manager'].includes(role) ? `#/${role}/postings/${a.posting_id}` : null;
  mount(el, html`${pageHeader(a.candidate.name, html`Application #${a.id} · ${postingHref ? html`<a class="text-brand-700 hover:underline" href="${postingHref}">${a.posting.title}</a>` : a.posting.title} (current v${a.posting.version})`, badge(a.status))}
    ${a.status === 'REJECTED' && a.reject_reason ? html`<div class="mb-4 rounded-lg border border-rose-300 bg-rose-50 p-3 text-sm text-rose-900"><b>Rejected.</b> Reason: ${a.reject_reason}</div>` : ''}
    ${a.final_verdict ? html`<div class="mb-4 rounded-lg border border-emerald-300 bg-emerald-50 p-3 text-sm text-emerald-900"><b>Final decision:</b> ${VERDICT[a.final_verdict]}</div>` : ''}
    <div class="mb-4 rounded-xl border border-slate-200 bg-white p-4">${stepper('application', a.status)}</div>
    <div class="grid gap-6 lg:grid-cols-3">
      <div class="space-y-6 lg:col-span-2">
        ${showDecision ? card('Final decision (dual approval)', decisionPanel(a)) : ''}
        ${showCompare ? card('✦ Compare evaluations (decision helper)', html`<div data-compare></div>`) : ''}
        ${card('Interviews', html`<div data-ivs></div>`)}
        ${card('Evaluations', html`<div data-evals></div>`)}
        ${canOpinion ? card('My opinion (same rubric)', html`<div data-opinion></div>`) : ''}
        ${card('Resume', html`${a.has_resume_file ? html`<div class="mb-3">${btn('Download PDF', 'data-pdf', 'secondary')}</div>` : ''}
          <pre class="max-h-[28rem] overflow-y-auto whitespace-pre-wrap rounded-lg bg-slate-50 p-4 font-sans text-sm text-slate-700 scroll-thin">${a.resume_text || 'No resume text'}</pre>`)}
      </div>
      <div class="space-y-6">
        ${card('Actions', html`<div data-actions></div>`)}
        ${card('Posting criteria', html`<p class="text-xs font-medium uppercase text-slate-500">Must have</p>${tags(a.posting.must_have, 'bg-rose-50 text-rose-700')}
          <p class="mt-2 text-xs font-medium uppercase text-slate-500">Nice to have</p>${tags(a.posting.nice_to_have, 'bg-emerald-50 text-emerald-700')}`)}
        ${a.shortlist_note || a.summary ? card('Notes', html`${a.shortlist_note ? html`<p class="text-sm"><b>Shortlist:</b> ${a.shortlist_note}</p>` : ''}${a.summary ? html`<p class="mt-2 text-sm"><b>Summary sent to HR:</b> ${a.summary}</p>` : ''}`) : ''}
        ${card('History', html`<div data-tl>${loading()}</div>`)}
      </div></div>`);
  renderActions(el.querySelector('[data-actions]'), 'application', a.id, a.actions, { onDone: refresh });
  el.querySelector('[data-pdf]')?.addEventListener('click', () => api.openFile(`/applications/${a.id}/resume`).catch((e) => alert(e.message)));
  const ivHref = ['internal_evaluator', 'external_evaluator'].includes(role) ? (iv) => `#/${role}/interviews/${iv.id}` : null;
  section(el.querySelector('[data-ivs]'), () => api.get('/interviews', { application_id: a.id, size: 50 }), (r) => (r.items.length
    ? html`<ul class="divide-y divide-slate-100">${r.items.map((iv) => html`<li class="flex flex-wrap items-center justify-between gap-2 py-2 text-sm">
      <div>${ivHref ? html`<a class="font-medium text-brand-700 hover:underline" href="${ivHref(iv)}">${fmtDateTime(iv.slot_start)}</a>` : html`<b>${fmtDateTime(iv.slot_start)}</b>`}
        · ${iv.evaluator?.name} · <span class="text-slate-500">${iv.kind.replace('_', '-')}</span> ${tags(iv.skills)} <span class="text-xs text-slate-400">v${iv.posting_version}</span></div>${badge(iv.status)}</li>`)}</ul>`
    : html`<p class="text-sm text-slate-500">No interview yet.</p>`));
  section(el.querySelector('[data-evals]'), () => api.get(`/applications/${a.id}/evaluations`), evaluationsList);
  if (showCompare) mountCompare(el.querySelector('[data-compare]'), a.id).catch((e) => mount(el.querySelector('[data-compare]'), errorBox(e, false)));
  if (canOpinion) {
    const box = el.querySelector('[data-opinion]');
    section(box, () => api.get(`/applications/${a.id}/rubric`), () => html``).then((rb) => {
      if (rb) rubricForm(box, rb, { submitUrl: `/applications/${a.id}/opinion`, onDone: refresh, title: 'Manager opinion' });
    });
  }
  try { mount(el.querySelector('[data-tl]'), timeline(await api.get(`/entities/application/${a.id}/timeline`))); } catch (e) { mount(el.querySelector('[data-tl]'), errorBox(e, false)); }
}
