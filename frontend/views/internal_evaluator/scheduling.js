// Evaluation coordinator (step 7): candidates to schedule, evaluators' availability, manual scheduling.
// The assistant can orchestrate the whole thing (proposal → confirm); this page is the manual path.
import { api } from '../../api.js';
import { clearErrors, formError, input, readForm, showErrors, splitList } from '../../components/form.js';
import { openModal } from '../../components/modal.js';
import { toast } from '../../components/toast.js';
import { badge, btn, card, empty, fmtDateTime, html, mount, pageHeader, section, tags } from '../../components/ui.js';

const hhmm = (d) => String(d).slice(11, 16);
const day = (d) => new Date(d).toLocaleDateString('en-GB', { weekday: 'short', day: '2-digit', month: 'short' });

export async function render(el) {
  mount(el, html`${pageHeader('Interview scheduling', 'Shortlisted candidates waiting for interviews and evaluators\' free slots.')}
    <div class="mb-6 rounded-xl border border-violet-200 bg-violet-50 p-4 text-sm text-violet-900">✦ Tip: open the assistant (bottom right) and ask
      <i>“Schedule interviews for the shortlisted Data Analyst candidates”</i>. It reads the posting, finds qualified evaluators, checks their availability and proposes a plan you confirm.</div>
    <div class="grid gap-6 lg:grid-cols-5">
      <div class="lg:col-span-3">${card('Candidates to schedule', html`<div data-todo></div>`)}</div>
      <div class="lg:col-span-2">${card('Evaluators\' availability', html`<div data-av></div>`)}</div>
    </div>`);
  const refresh = () => render(el);
  const evaluators = await api.get('/users', { role: 'external_evaluator' }).catch(() => []);
  const todoEl = el.querySelector('[data-todo]');
  section(todoEl, () => api.get('/applications', { status: 'SHORTLISTED,INTERVIEW_SCHEDULED', size: 100 }), (r) => {
    const rows = r.items.sort((x, y) => x.interview_count - y.interview_count);
    if (!rows.length) return empty('Nobody to schedule', 'Shortlisted candidates appear here.');
    return html`<ul class="divide-y divide-slate-100">${rows.map((a) => html`<li class="flex flex-wrap items-center justify-between gap-2 py-2.5">
      <div><a class="text-sm font-medium text-brand-700 hover:underline" href="#/internal_evaluator/applications/${a.id}">${a.candidate.name}</a>
        <p class="text-xs text-slate-500">${a.posting.title} (v${a.posting.version}) · ${a.interview_count} interview(s)</p>
        <div class="mt-1">${tags(a.posting.must_have, 'bg-rose-50 text-rose-700')} ${tags(a.posting.nice_to_have, 'bg-emerald-50 text-emerald-700')}</div></div>
      <span class="flex items-center gap-2">${badge(a.status)}${btn('Schedule…', `data-sched="${a.id}"`, 'secondary')}</span></li>`)}</ul>`;
  }).then((r) => {
    todoEl.addEventListener('click', (e) => {
      const b = e.target.closest('[data-sched]');
      if (b) scheduleModal(r.items.find((a) => a.id === Number(b.dataset.sched)), evaluators, refresh);
    });
  });
  section(el.querySelector('[data-av]'), () => api.get('/availability'), (slots) => {
    if (!slots.length) return empty('No future availability');
    return html`<div class="space-y-4">${evaluators.map((ev) => {
      const mine = slots.filter((s) => s.user_id === ev.id);
      const byDay = mine.reduce((m, s) => { (m[day(s.slot_start)] = m[day(s.slot_start)] || []).push(s); return m; }, {});
      return html`<div><p class="text-sm font-medium">${ev.name}</p><p class="mb-1 text-xs text-slate-500">${ev.skills.join(', ')}</p>
        ${Object.keys(byDay).length ? Object.entries(byDay).map(([d, ss]) => html`<div class="mb-1 flex flex-wrap items-center gap-1"><span class="w-24 text-xs text-slate-500">${d}</span>
          ${ss.map((s) => html`<span title="${s.booked ? 'Booked' : 'Free'}" class="rounded px-1.5 py-0.5 text-[11px] ${s.booked ? 'bg-slate-200 text-slate-500 line-through' : 'bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200'}">${hhmm(s.slot_start)}</span>`)}</div>`)
          : html`<p class="text-xs text-slate-400">No slot</p>`}</div>`;
    })}</div>`;
  });
}

async function scheduleModal(a, evaluators, done) {
  const slots = await api.get('/availability');
  const crit = [...a.posting.must_have, ...a.posting.nice_to_have];
  const m = openModal(`Schedule an interview — ${a.candidate.name}`, html`<form class="space-y-3" novalidate>
    ${input({ name: 'evaluator_id', label: 'Evaluator', kind: 'select', required: true, options: evaluators.map((e) => ({ value: e.id, label: `${e.name} — ${e.skills.join(', ')}` })) })}
    <div data-field="slot"><label class="block text-sm font-medium" for="f-slot">Free slot <span class="text-rose-600">*</span></label>
      <select id="f-slot" name="slot" class="mt-1 block w-full rounded-md border-0 px-3 py-2 text-sm ring-1 ring-inset ring-slate-300"><option value="">Choose an evaluator first</option></select>
      <p data-error class="mt-1 hidden text-xs text-rose-600"></p></div>
    ${input({ name: 'kind', label: 'Format', kind: 'select', value: 'technical', options: [{ value: 'technical', label: 'Technical interview' }, { value: 'role_play', label: 'Role play' }] })}
    <fieldset data-field="skills"><legend class="text-sm font-medium">Skills this evaluator assesses <span class="text-rose-600">*</span></legend>
      <div data-skills class="mt-1 flex flex-wrap gap-2">${crit.map((c) => html`<label class="flex items-center gap-1 rounded-md px-2 py-1 text-sm ring-1 ring-slate-200"><input type="checkbox" name="skills" value="${c}"> ${c}</label>`)}</div>
      <p data-error class="mt-1 hidden text-xs text-rose-600"></p></fieldset>
    ${formError()}<div class="flex justify-end gap-2">${btn('Cancel', 'type="button" data-close', 'secondary')}${btn('Schedule', 'type="submit"')}</div></form>`, { wide: true });
  const f = m.el.querySelector('form');
  f.evaluator_id.addEventListener('change', () => {
    const ev = evaluators.find((x) => x.id === Number(f.evaluator_id.value));
    const free = slots.filter((s) => s.user_id === Number(f.evaluator_id.value) && !s.booked);
    mount(f.slot, html`<option value="">${free.length ? 'Choose…' : 'No free slot'}</option>${free.map((s) => html`<option value="${s.slot_start}|${s.slot_end}">${fmtDateTime(s.slot_start)}</option>`)}`);
    f.querySelectorAll('[name=skills]').forEach((c) => { c.checked = !!ev && ev.skills.some((s) => s.toLowerCase() === c.value.toLowerCase()); });
  });
  f.addEventListener('submit', async (e) => {
    e.preventDefault();
    clearErrors(f);
    const d = readForm(f);
    const skills = [...f.querySelectorAll('[name=skills]:checked')].map((x) => x.value);
    const errs = {};
    if (!d.evaluator_id) errs.evaluator_id = 'Choose an evaluator';
    if (!d.slot) errs.slot = 'Choose a slot';
    if (!skills.length) errs.skills = 'Assign at least one skill';
    if (Object.keys(errs).length) return showErrors(f, errs);
    const [slot_start, slot_end] = d.slot.split('|');
    try {
      await api.post('/interviews', { application_id: a.id, evaluator_id: Number(d.evaluator_id), slot_start, slot_end, kind: d.kind || 'technical', skills: splitList(skills.join(',')) });
      toast('Interview proposed: candidate and evaluator notified');
      m.close();
      done();
    } catch (err) { showErrors(f, err.fields, err.message); }
  });
}
