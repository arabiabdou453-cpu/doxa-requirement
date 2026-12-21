// Action buttons rendered from GET /entities/{type}/{id}/actions (never hardcoded permissions).
// Actions with fields open a modal form; conditional fields (e.g. reject_reason) appear only for that action.
import { api } from '../api.js';
import { clearErrors, formError, input, readForm, showErrors, splitList, validate } from './form.js';
import { openModal } from './modal.js';
import { toast } from './toast.js';
import { btn, html, mount } from './ui.js';

const KIND = { reject: 'danger', cancel: 'danger', needs_info: 'warn', send_back: 'warn', withdraw: 'danger', request_alternative: 'secondary', request_extra: 'warn' };

let evaluatorsCache = null;
async function evaluatorOptions() {
  evaluatorsCache = evaluatorsCache || await api.get('/users', { role: 'external_evaluator' });
  return evaluatorsCache.map((u) => ({ value: u.id, label: `${u.name} — ${u.skills.join(', ')}` }));
}

function toLocalInput(d) { return d ? String(d).slice(0, 16) : ''; }

export function renderActions(el, etype, id, actions, { onDone, context = {} } = {}) {
  if (!actions?.length) { mount(el, html`<p class="text-sm text-slate-500">No action available for you at this stage.</p>`); return; }
  mount(el, html`<div class="flex flex-wrap gap-2">${actions.map((a) => btn(a.label, `data-action="${a.action}"`, KIND[a.action] || 'primary'))}</div>`);
  el.querySelectorAll('[data-action]').forEach((b) => b.addEventListener('click', () => {
    const a = actions.find((x) => x.action === b.dataset.action);
    if (!a.fields.length) return run(a, {}, b);
    openForm(a);
  }));

  async function run(a, payload, button) {
    if (button) button.disabled = true;
    try {
      await api.action(etype, id, a.action, payload);
      toast(`${a.label}: done`);
      onDone?.();
      return true;
    } catch (e) {
      if (button) button.disabled = false;
      toast(e.message, 'error');
      throw e;
    }
  }

  async function openForm(a) {
    const fields = await Promise.all(a.fields.map(async (f) => {
      const required = a.required.includes(f.name);
      if (f.kind === 'verdict') return input({ name: f.name, label: f.label, kind: 'select', required, options: [{ value: 'selected', label: 'Select this candidate' }, { value: 'none', label: 'Select no one' }] });
      if (f.kind === 'evaluator') return input({ name: f.name, label: f.label, kind: 'select', options: await evaluatorOptions(), value: context.evaluator_id });
      if (f.kind === 'datetime') return input({ name: f.name, label: f.label, kind: 'datetime-local', required, value: toLocalInput(context[f.name]) });
      if (f.kind === 'list') return input({ name: f.name, label: f.label, required, hint: 'Comma separated' });
      return input({ name: f.name, label: f.label, kind: f.kind === 'textarea' ? 'textarea' : 'text', required });
    }));
    const m = openModal(a.label, html`<form class="space-y-4" novalidate>${fields}${formError()}
      <div class="flex justify-end gap-2 pt-2">${btn('Cancel', 'type="button" data-close', 'secondary')}${btn(a.label, 'type="submit"', KIND[a.action] || 'primary')}</div></form>`);
    const form = m.el.querySelector('form');
    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      clearErrors(form);
      const errs = validate(form, a.required);
      if (Object.keys(errs).length) return showErrors(form, errs);
      const data = readForm(form);
      a.fields.forEach((f) => { if (f.kind === 'list') data[f.name] = splitList(data[f.name]); if (f.kind === 'evaluator' && !data[f.name]) delete data[f.name]; });
      try {
        await run(a, data, form.querySelector('[type=submit]'));
        m.close();
      } catch (err) { showErrors(form, err.fields, err.message); }
    });
  }
}

export async function loadActions(el, etype, id, opts) {
  try {
    const { actions } = await api.actions(etype, id);
    renderActions(el, etype, id, actions, opts);
  } catch (e) { mount(el, html`<p class="text-sm text-rose-600">${e.message}</p>`); }
}
