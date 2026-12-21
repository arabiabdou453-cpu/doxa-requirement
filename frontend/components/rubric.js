// Shared rubric: the same criteria (from the pinned posting version) for every evaluator and the manager.
import { api } from '../api.js';
import { clearErrors, formError, showErrors } from './form.js';
import { toast } from './toast.js';
import { btn, html, mount, raw } from './ui.js';

export function rubricForm(el, rubric, { required = [], submitUrl, onDone, title = 'Evaluation rubric' }) {
  const scale = [1, 2, 3, 4, 5];
  const row = (c) => {
    const must = rubric.must_have.includes(c);
    const req = required.some((r) => r.toLowerCase() === c.toLowerCase());
    return html`<div data-field="criteria_scores.${c}" class="rounded-lg border ${req ? 'border-brand-200 bg-brand-50/40' : 'border-slate-200'} p-3">
      <div class="flex flex-wrap items-center justify-between gap-2"><p class="text-sm font-medium">${c}
        <span class="ml-1 text-[11px] ${must ? 'text-rose-700' : 'text-slate-500'}">${must ? 'must-have' : 'nice-to-have'}</span>
        ${req ? html`<span class="ml-1 rounded bg-brand-600 px-1.5 text-[11px] text-white">assigned to you</span>` : ''}</p>
      <div class="flex gap-1" role="radiogroup" aria-label="${c}">
        ${req ? '' : html`<label class="cursor-pointer"><input type="radio" class="peer sr-only" name="c:${c}" value="" checked><span class="block rounded px-2 py-1 text-xs ring-1 ring-slate-300 peer-checked:bg-slate-700 peer-checked:text-white">N/A</span></label>`}
        ${scale.map((n) => html`<label class="cursor-pointer"><input type="radio" class="peer sr-only" name="c:${c}" value="${n}"><span class="block w-8 rounded py-1 text-center text-xs ring-1 ring-slate-300 peer-checked:bg-brand-600 peer-checked:text-white">${n}</span></label>`)}</div></div>
      <p data-error class="mt-1 hidden text-xs text-rose-600"></p></div>`;
  };
  mount(el, html`<form class="space-y-3" novalidate>
    <p class="text-xs text-slate-500">${title} · posting <b>v${rubric.posting_version}</b> (criteria pinned to this version) · 1 = insufficient, 5 = excellent</p>
    ${rubric.criteria.map(row)}
    <div data-field="overall"><p class="text-sm font-medium">Overall assessment <span class="text-rose-600">*</span></p>
      <div class="mt-1 flex gap-1">${scale.map((n) => html`<label class="cursor-pointer"><input type="radio" class="peer sr-only" name="overall" value="${n}"><span class="block w-10 rounded py-1.5 text-center text-sm ring-1 ring-slate-300 peer-checked:bg-brand-600 peer-checked:text-white">${n}</span></label>`)}</div>
      <p data-error class="mt-1 hidden text-xs text-rose-600"></p></div>
    <div data-field="comment"><label class="text-sm font-medium" for="rb-comment">Observations <span class="text-rose-600">*</span></label>
      <textarea id="rb-comment" name="comment" rows="3" placeholder="Facts observed, reasoning of the candidate, examples…" class="mt-1 block w-full rounded-md border-0 px-3 py-2 text-sm ring-1 ring-inset ring-slate-300 focus:ring-2 focus:ring-brand-600"></textarea>
      <p data-error class="mt-1 hidden text-xs text-rose-600"></p></div>
    ${formError()}<div class="flex justify-end">${btn('Submit evaluation', 'type="submit"')}</div></form>`);
  const form = el.querySelector('form');
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    clearErrors(form);
    const fd = new FormData(form);
    const scores = {};
    const errs = {};
    rubric.criteria.forEach((c) => {
      const v = fd.get(`c:${c}`);
      scores[c] = v ? Number(v) : null;
      if (required.some((r) => r.toLowerCase() === c.toLowerCase()) && !v) errs[`criteria_scores.${c}`] = 'Required: this skill was assigned to you';
    });
    const overall = Number(fd.get('overall'));
    const comment = (fd.get('comment') || '').trim();
    if (!overall) errs.overall = 'Choose an overall score';
    if (comment.length < 3) errs.comment = 'Describe your observations';
    if (Object.keys(errs).length) return showErrors(form, errs);
    const b = form.querySelector('[type=submit]');
    b.disabled = true;
    try {
      await api.post(submitUrl, { criteria_scores: scores, overall, comment });
      toast('Evaluation recorded');
      onDone?.();
    } catch (err) { b.disabled = false; showErrors(form, err.fields, err.message); }
  });
}

export function evaluationsList(evals) {
  if (!evals.length) return html`<p class="text-sm text-slate-500">No evaluation yet.</p>`;
  return html`<div class="space-y-3">${evals.map((e) => html`<div class="rounded-lg border border-slate-200 p-3">
    <div class="flex flex-wrap items-center gap-2 text-sm"><b>${e.evaluator?.name}</b><span class="text-xs text-slate-500">${e.evaluator_role === 'manager' ? 'manager opinion' : 'operational evaluation'} · posting v${e.posting_version}</span>
    <span class="ml-auto rounded bg-slate-800 px-2 py-0.5 text-xs text-white">overall ${e.overall}/5</span></div>
    <div class="mt-2 flex flex-wrap gap-1.5">${Object.entries(e.criteria_scores).map(([k, v]) => html`<span class="rounded px-2 py-0.5 text-xs ring-1 ${v == null ? 'text-slate-400 ring-slate-200' : 'ring-slate-300'}">${k}: <b>${v == null ? 'N/A' : v}</b></span>`)}</div>
    <p class="mt-2 text-sm text-slate-700">${e.comment}</p></div>`)}${raw('')}</div>`;
}
