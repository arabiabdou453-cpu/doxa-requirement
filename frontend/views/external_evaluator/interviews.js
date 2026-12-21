// Operational evaluator (step 8): my interviews, rubric to fill, withdraw from upcoming interviews.
// Access to a candidate ends 30 days after the interview closes (enforced server-side).
import { api } from '../../api.js';
import { clearErrors, formError, input, showErrors } from '../../components/form.js';
import { openModal } from '../../components/modal.js';
import { dataTable } from '../../components/table.js';
import { toast } from '../../components/toast.js';
import { btn, fmtDateTime, html, mount, pageHeader } from '../../components/ui.js';
import { IV_STATUS, ivColumns } from '../internal_evaluator/interviews.js';

export async function render(el) {
  mount(el, html`${pageHeader('My interviews', 'You only see the candidates you interview, and lose access 30 days after the interview is closed.', btn('Withdraw from interviews…', 'data-withdraw', 'danger'))}
    <div data-t></div>`);
  const table = dataTable(el.querySelector('[data-t]'), {
    fetch: (q) => api.get('/interviews', q), size: 15,
    columns: [...ivColumns('me'), { key: 'todo', label: '', render: (iv) => (iv.status === 'CONFIRMED' && !iv.has_evaluation ? html`<span class="rounded bg-brand-600 px-2 py-0.5 text-xs text-white">Evaluate</span>` : '') }],
    filters: [IV_STATUS], search: 'Search candidate or posting…',
    rowHref: (iv) => `#/external_evaluator/interviews/${iv.id}`, emptyTitle: 'No interview assigned to you',
  });
  el.querySelector('[data-withdraw]').addEventListener('click', () => withdrawModal(() => table.reload()));
}

async function withdrawModal(done) {
  const r = await api.get('/interviews', { status: 'PROPOSED,CONFIRMED,ALT_REQUESTED', upcoming: true, size: 100 });
  if (!r.items.length) { toast('No upcoming interview to withdraw from', 'error'); return; }
  const m = openModal('Withdraw from upcoming interviews', html`<form class="space-y-3" novalidate>
    <p class="text-sm text-slate-600">The coordinator and the candidates are notified; the coordinator reschedules (same slot with another evaluator when possible).</p>
    <fieldset data-field="interview_ids" class="space-y-1">${r.items.map((iv) => html`<label class="flex items-center gap-2 rounded-md p-2 text-sm ring-1 ring-slate-200"><input type="checkbox" name="iv" value="${iv.id}" checked>
      ${fmtDateTime(iv.slot_start)} — ${iv.candidate?.name} <span class="text-xs text-slate-500">${iv.posting_title}</span></label>`)}<p data-error class="mt-1 hidden text-xs text-rose-600"></p></fieldset>
    ${input({ name: 'reason', label: 'Reason', required: true, placeholder: 'e.g. emergency client visit' })}${formError()}
    <div class="flex justify-end gap-2">${btn('Cancel', 'type="button" data-close', 'secondary')}${btn('Withdraw', 'type="submit"', 'danger')}</div></form>`, { wide: true });
  const f = m.el.querySelector('form');
  f.addEventListener('submit', async (e) => {
    e.preventDefault();
    clearErrors(f);
    const ids = [...f.querySelectorAll('[name=iv]:checked')].map((x) => Number(x.value));
    const reason = f.reason.value.trim();
    const errs = {};
    if (!ids.length) errs.interview_ids = 'Pick at least one interview';
    if (!reason) errs.reason = 'Give a reason';
    if (Object.keys(errs).length) return showErrors(f, errs);
    try {
      const res = await api.post('/interviews/withdraw', { interview_ids: ids, reason });
      toast(`Withdrawn from ${res.withdrawn.length} interview(s)`);
      m.close();
      done();
    } catch (err) { showErrors(f, err.fields, err.message); }
  });
}
