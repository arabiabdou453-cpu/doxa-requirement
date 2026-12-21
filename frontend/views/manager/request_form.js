// New request (step 1). Helps the manager separate what is needed on arrival from what can be learned.
import { api } from '../../api.js';
import { clearErrors, formError, input, readForm, showErrors, splitList } from '../../components/form.js';
import { toast } from '../../components/toast.js';
import { btn, card, html, mount, pageHeader } from '../../components/ui.js';

export function requestForm(el, r = {}, { onSubmit, submitLabel = 'Submit to HR' }) {
  mount(el, html`<form class="space-y-4" novalidate>
    <div class="grid gap-4 sm:grid-cols-3">
      <div class="sm:col-span-2">${input({ name: 'title', label: 'Job title', required: true, value: r.title || '', placeholder: 'e.g. Account Manager' })}</div>
      ${input({ name: 'headcount', label: 'Positions', kind: 'number', required: true, value: r.headcount || 1, min: 1, max: 100 })}</div>
    ${input({ name: 'location', label: 'Location(s)', required: true, value: r.location || '', placeholder: 'e.g. Oran (2), Tlemcen (1)' })}
    ${input({ name: 'reason', label: 'Why this hire?', kind: 'textarea', required: true, value: r.reason || '', hint: 'Departure, new position, increased activity… HR uses this to validate the need.' })}
    ${input({ name: 'responsibilities', label: 'Responsibilities', kind: 'textarea', required: true, value: r.responsibilities || '' })}
    <div class="grid gap-4 sm:grid-cols-2">
      ${input({ name: 'must_have', label: 'Must have on arrival', required: true, value: (r.must_have || []).join(', '), hint: 'Only what cannot be learned in a few weeks. Comma separated.' })}
      ${input({ name: 'nice_to_have', label: 'Nice to have (can be learned after hiring)', value: (r.nice_to_have || []).join(', '), hint: 'e.g. a CRM tool, sector knowledge. Comma separated.' })}</div>
    <div data-tip class="hidden rounded-md bg-sky-50 px-3 py-2 text-xs text-sky-800"></div>
    ${formError()}
    <div class="flex flex-wrap justify-end gap-2">${btn('Save draft', 'type="button" data-draft', 'secondary')}${btn(submitLabel, 'type="submit"')}</div></form>`);
  const form = el.querySelector('form');
  const tip = el.querySelector('[data-tip]');
  const LEARNABLE = /crm|excel|tool|outil|software|logiciel|\d+\s*y|years|ans|experience/i;
  form.must_have.addEventListener('input', () => {
    const flagged = splitList(form.must_have.value).filter((s) => LEARNABLE.test(s));
    tip.classList.toggle('hidden', !flagged.length);
    tip.textContent = flagged.length ? `Tip: “${flagged.join('”, “')}” can often be learned after hiring — consider moving it to nice-to-have to widen the pool.` : '';
  });
  form.must_have.dispatchEvent(new Event('input'));
  const collect = () => {
    const d = readForm(form);
    return { ...d, headcount: Number(d.headcount), must_have: splitList(d.must_have), nice_to_have: splitList(d.nice_to_have) };
  };
  const check = (d, submit) => {
    const errs = {};
    if (!d.title || d.title.length < 3) errs.title = 'At least 3 characters';
    if (!(d.headcount >= 1)) errs.headcount = 'At least 1 position';
    if (submit) {
      ['location', 'reason', 'responsibilities'].forEach((k) => { if (!d[k]) errs[k] = 'Required before submitting'; });
      if (!d.must_have.length) errs.must_have = 'List at least one must-have skill';
    }
    return errs;
  };
  const send = async (submit) => {
    clearErrors(form);
    const d = collect();
    const errs = check(d, submit);
    if (Object.keys(errs).length) return showErrors(form, errs, 'Please fix the highlighted fields.');
    form.querySelectorAll('button').forEach((b) => { b.disabled = true; });
    try { await onSubmit(d, submit); } catch (e) { showErrors(form, e.fields, e.message); }
    form.querySelectorAll('button').forEach((b) => { b.disabled = false; });
  };
  form.addEventListener('submit', (e) => { e.preventDefault(); send(true); });
  form.querySelector('[data-draft]').addEventListener('click', () => send(false));
}

export async function render(el) {
  mount(el, html`${pageHeader('New recruitment request', 'Step 1 of 9 — HR reviews it and may ask for details (that is not a rejection).')}
    <div class="max-w-3xl">${card('Request', html`<div data-form></div>`)}</div>`);
  requestForm(el.querySelector('[data-form]'), {}, {
    onSubmit: async (data, submit) => {
      const r = await api.post('/requests', { ...data, submit });
      toast(submit ? 'Request sent to HR' : 'Draft saved');
      location.hash = `#/manager/requests/${r.id}`;
    },
  });
}
