// Interview detail: slot, assigned skills, generated questions, rubric (operational evaluator), actions.
import { api } from '../../api.js';
import { renderActions } from '../../components/actions.js';
import { evaluationsList, rubricForm } from '../../components/rubric.js';
import { timeline } from '../../components/timeline.js';
import { badge, card, errorBox, field, fmtDateTime, html, loading, mount, pageHeader, section, stepper, tags } from '../../components/ui.js';
import { store } from '../../store.js';

export async function render(el, { id }) {
  mount(el, loading());
  let iv;
  try { iv = await api.get(`/interviews/${id}`); } catch (e) { mount(el, errorBox(e, false)); return; }
  const role = store.user.role;
  const refresh = () => render(el, { id });
  const mine = role === 'external_evaluator' && iv.evaluator?.id === store.user.id;
  const canEvaluate = mine && iv.status === 'CONFIRMED' && !iv.has_evaluation;
  const rb = iv.rubric;
  mount(el, html`${pageHeader(`Interview — ${iv.candidate?.name}`, `${iv.posting_title} · evaluation on posting v${iv.posting_version}`, badge(iv.status))}
    ${iv.status === 'WITHDRAWN' ? html`<div class="mb-4 rounded-lg border border-orange-300 bg-orange-50 p-3 text-sm text-orange-900">The evaluator withdrew. The coordinator must reschedule (same slot with another evaluator when possible).</div>` : ''}
    ${iv.status === 'ALT_REQUESTED' ? html`<div class="mb-4 rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">The candidate asked for another date${iv.candidate_note ? `: “${iv.candidate_note}”` : ''}.</div>` : ''}
    ${iv.status === 'CANCELLED' && iv.cancel_reason ? html`<div class="mb-4 rounded-lg border border-rose-300 bg-rose-50 p-3 text-sm text-rose-900">Cancelled: ${iv.cancel_reason}</div>` : ''}
    <div class="mb-4 rounded-xl border border-slate-200 bg-white p-4">${stepper('interview', iv.status)}</div>
    <div class="grid gap-6 lg:grid-cols-3">
      <div class="space-y-6 lg:col-span-2">
        ${card('Details', html`<dl class="grid gap-4 sm:grid-cols-2">${field('Slot', `${fmtDateTime(iv.slot_start)} → ${fmtDateTime(iv.slot_end).split(' ').pop()}`)}${field('Format', iv.kind === 'role_play' ? 'Role play' : 'Technical interview')}
          ${field('Evaluator', iv.evaluator?.name)}${field('Candidate', iv.candidate?.name)}
          <div class="sm:col-span-2"><dt class="text-xs font-medium uppercase text-slate-500">Skills assigned to this evaluator</dt><dd class="mt-1">${tags(iv.skills, 'bg-brand-50 text-brand-700')}</dd></div></dl>
          ${iv.application ? html`<p class="mt-4 text-sm"><a class="text-brand-700 hover:underline" href="#/${role}/applications/${iv.application.id}">Open the application file (resume) →</a></p>` : ''}`)}
        ${iv.questions?.length ? card('✦ Suggested questions', html`<ol class="list-decimal space-y-1.5 pl-5 text-sm text-slate-700">${iv.questions.map((q) => html`<li>${q}</li>`)}</ol>`) : ''}
        ${canEvaluate ? card('My evaluation', html`<div data-rubric></div>`) : ''}
        ${iv.has_evaluation ? card('Evaluation', html`<div data-evals></div>`) : ''}
      </div>
      <div class="space-y-6">
        ${card('Actions', html`<div data-actions></div>`)}
        ${rb ? card(`Rubric criteria (v${rb.posting_version})`, html`<p class="text-xs font-medium uppercase text-slate-500">Must have</p>${tags(rb.must_have, 'bg-rose-50 text-rose-700')}<p class="mt-2 text-xs font-medium uppercase text-slate-500">Nice to have</p>${tags(rb.nice_to_have, 'bg-emerald-50 text-emerald-700')}`) : ''}
        ${card('History', html`<div data-tl>${loading()}</div>`)}
      </div></div>`);
  renderActions(el.querySelector('[data-actions]'), 'interview', iv.id, iv.actions, {
    onDone: refresh, context: { slot_start: iv.slot_start, slot_end: iv.slot_end, evaluator_id: iv.evaluator?.id },
  });
  if (canEvaluate) rubricForm(el.querySelector('[data-rubric]'), rb, { required: iv.skills, submitUrl: `/interviews/${iv.id}/evaluation`, onDone: refresh });
  if (iv.has_evaluation && iv.application) {
    section(el.querySelector('[data-evals]'), () => api.get(`/applications/${iv.application.id}/evaluations`),
      (rows) => evaluationsList(rows.filter((e) => e.interview_id === iv.id)));
  }
  try { mount(el.querySelector('[data-tl]'), timeline(await api.get(`/entities/interview/${iv.id}/timeline`))); } catch (e) { mount(el.querySelector('[data-tl]'), errorBox(e, false)); }
}
