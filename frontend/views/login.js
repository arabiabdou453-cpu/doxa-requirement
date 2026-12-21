import { api } from '../api.js';
import { toast } from '../components/toast.js';
import { btn, html, mount, ROLE_LABELS } from '../components/ui.js';
import { store } from '../store.js';

const WHAT = {
  manager: 'Express needs, follow requests, give opinions, co-sign the decision',
  hr: 'Approve requests, postings, strategies; compare opinions; final decision; audit',
  recruiter: 'Write postings, screen resumes with AI, shortlist, send summaries',
  internal_evaluator: 'Assign evaluators and schedule interviews (AI orchestration)',
  external_evaluator: 'See assigned interviews only, fill the rubric',
  candidate: 'Track applications, confirm or move interviews',
};

export async function render(el) {
  mount(el, html`<div class="flex min-h-screen items-center justify-center bg-gradient-to-br from-brand-900 via-brand-700 to-brand-500 p-4">
    <div class="w-full max-w-md rounded-2xl bg-white p-8 shadow-2xl">
      <div class="flex items-center gap-2"><span class="grid h-9 w-9 place-items-center rounded-lg bg-brand-600 font-bold text-white">D</span>
        <div><h1 class="text-lg font-semibold">Doxa Recruitment</h1><p class="text-xs text-slate-500">From the manager's need to the final decision</p></div></div>
      <form class="mt-6 space-y-4" novalidate>
        <div><label for="who" class="text-sm font-medium">Demo account (role switch)</label>
          <select id="who" name="email" class="mt-1 block w-full rounded-md border-0 px-3 py-2 text-sm ring-1 ring-inset ring-slate-300 focus:ring-2 focus:ring-brand-600"><option>Loading…</option></select>
          <p data-what class="mt-1 text-xs text-slate-500"></p></div>
        <div><label for="pw" class="text-sm font-medium">Password</label>
          <input id="pw" name="password" type="password" value="demo" class="mt-1 block w-full rounded-md border-0 px-3 py-2 text-sm ring-1 ring-inset ring-slate-300 focus:ring-2 focus:ring-brand-600"></div>
        <p data-err class="hidden rounded-md bg-rose-50 px-3 py-2 text-sm text-rose-700"></p>
        ${btn('Sign in', 'type="submit" style="width:100%"')}
      </form>
      <div class="mt-6 flex items-center justify-between border-t border-slate-100 pt-4 text-xs text-slate-500">
        <span>Fictional demo data · password <code>demo</code></span>
        <button data-reset class="rounded px-2 py-1 text-brand-700 ring-1 ring-brand-200 hover:bg-brand-50">Reset demo data</button></div>
    </div></div>`);
  const sel = el.querySelector('select');
  const what = el.querySelector('[data-what]');
  try {
    const users = await api.get('/auth/demo-users');
    mount(sel, html`${users.map((u) => html`<option value="${u.email}" data-role="${u.role}">${ROLE_LABELS[u.role]} — ${u.name}</option>`)}`);
  } catch (e) {
    mount(sel, html`<option value="">Backend unreachable</option>`);
    what.textContent = e.message;
  }
  const upd = () => { what.textContent = WHAT[sel.selectedOptions[0]?.dataset.role] || ''; };
  sel.addEventListener('change', upd);
  upd();
  el.querySelector('form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const err = el.querySelector('[data-err]');
    err.classList.add('hidden');
    try {
      const r = await api.post('/auth/login', { email: sel.value, password: el.querySelector('#pw').value });
      store.login(r.access_token, r.user);
      location.hash = `#/${r.user.role}`;
    } catch (ex) { err.textContent = ex.message; err.classList.remove('hidden'); }
  });
  el.querySelector('[data-reset]').addEventListener('click', async (e) => {
    e.target.disabled = true;
    e.target.textContent = 'Resetting…';
    try { await api.post('/dev/reset'); toast('Demo data reset'); } catch (ex) { toast(ex.message, 'error'); }
    e.target.disabled = false;
    e.target.textContent = 'Reset demo data';
  });
}
