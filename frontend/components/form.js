// Form fields with client validation + server error display (per field, from {fields} in API errors).
import { html, raw, $$ } from './ui.js';

const INPUT = 'mt-1 block w-full rounded-md border-0 px-3 py-2 text-sm ring-1 ring-inset ring-slate-300 focus:ring-2 focus:ring-brand-600';

export function input(f) {
  const { name, label, kind = 'text', value = '', required = false, hint = '', options = [], placeholder = '', min, max, show } = f;
  const common = `name="${name}" id="f-${name}" ${required ? 'required' : ''} ${placeholder ? `placeholder="${placeholder}"` : ''}`;
  let control;
  if (kind === 'textarea') control = html`<textarea ${raw(common)} rows="3" class="${INPUT}">${value}</textarea>`;
  else if (kind === 'select') control = html`<select ${raw(common)} class="${INPUT}"><option value="">Choose…</option>${options.map((o) => html`<option value="${o.value}" ${String(o.value) === String(value) ? 'selected' : ''}>${o.label}</option>`)}</select>`;
  else control = html`<input ${raw(common)} type="${kind}" value="${value}" ${min !== undefined ? raw(`min="${min}"`) : ''} ${max !== undefined ? raw(`max="${max}"`) : ''} class="${INPUT}">`;
  return html`<div data-field="${name}" ${show === false ? raw('hidden') : ''}><label for="f-${name}" class="block text-sm font-medium text-slate-700">${label}${required ? html`<span class="text-rose-600"> *</span>` : ''}</label>${control}${hint ? html`<p class="mt-1 text-xs text-slate-500">${hint}</p>` : ''}<p data-error class="mt-1 hidden text-xs text-rose-600"></p></div>`;
}

export function readForm(form) {
  const out = {};
  new FormData(form).forEach((v, k) => { out[k] = typeof v === 'string' ? v.trim() : v; });
  return out;
}

export function clearErrors(form) {
  $$('[data-error]', form).forEach((e) => { e.textContent = ''; e.classList.add('hidden'); });
  form.querySelector('[data-form-error]')?.classList.add('hidden');
}

export function showErrors(form, fields = {}, message = '') {
  let unplaced = [];
  Object.entries(fields).forEach(([k, msg]) => {
    const key = k.split('.')[0] === 'criteria_scores' ? k : k.split('.').pop();
    const box = form.querySelector(`[data-field="${CSS.escape(key)}"] [data-error]`) || form.querySelector(`[data-field="${CSS.escape(k.split('.')[0])}"] [data-error]`);
    if (box) { box.textContent = msg; box.classList.remove('hidden'); } else unplaced.push(`${k}: ${msg}`);
  });
  const top = form.querySelector('[data-form-error]');
  if (top && (message || unplaced.length)) {
    top.textContent = [message, ...unplaced].filter(Boolean).join(' — ');
    top.classList.remove('hidden');
  }
}

// Required-field check before calling the server (server re-validates everything).
export function validate(form, required) {
  const data = readForm(form);
  const errs = {};
  required.forEach((k) => { if (!data[k]) errs[k] = 'This field is required'; });
  return errs;
}

export const formError = () => html`<p data-form-error class="hidden rounded-md bg-rose-50 px-3 py-2 text-sm text-rose-700"></p>`;
export const splitList = (s) => (s || '').split(',').map((x) => x.trim()).filter(Boolean);
