// AI assistant panel. Write proposals are shown with Confirm / Cancel: nothing changes until the user confirms.
import { api } from '../api.js';
import { store } from '../store.js';
import { searchResults } from './search.js';
import { toast } from './toast.js';
import { $, btn, fmtDateTime, html, mount, raw } from './ui.js';

const SUGGESTIONS = {
  recruiter: ['Candidates with banking projects and Power BI for the Data Analyst posting', 'Shortlist #12 and #14'],
  internal_evaluator: ['Schedule interviews for the shortlisted Data Analyst candidates', 'Mehdi withdrew: reschedule his interviews'],
  external_evaluator: ['Who has real SQL experience among my candidates?', 'I have a client emergency, withdraw me from my interviews'],
  hr: ['Compare the evaluations of Yacine and list the points to verify', 'Candidates with banking projects and Power BI'],
  manager: ['Compare the evaluations of Yacine', 'Where are my recruitments?'],
};

let history = [];

export function mountChat(root) {
  if (store.user.role === 'candidate') return;
  history = [];
  const el = document.createElement('div');
  el.innerHTML = `<button data-chat-toggle aria-label="Open the AI assistant" class="fixed bottom-5 right-5 z-40 flex h-12 items-center gap-2 rounded-full bg-brand-600 px-5 text-sm font-medium text-white shadow-lg hover:bg-brand-700">✦ Assistant</button>
    <aside data-chat hidden class="fixed inset-x-2 bottom-2 z-40 flex h-[75vh] flex-col rounded-xl border border-slate-200 bg-white shadow-2xl sm:inset-x-auto sm:right-5 sm:w-[440px]">
      <header class="flex items-center justify-between border-b border-slate-100 px-4 py-3"><div><p class="text-sm font-semibold">Doxa assistant</p>
      <p data-mode class="text-xs text-slate-500">Answers only from your documents · changes need your confirmation</p></div>
      <button data-chat-toggle class="rounded p-1 text-slate-400 hover:bg-slate-100" aria-label="Close">✕</button></header>
      <div data-msgs class="flex-1 space-y-3 overflow-y-auto p-4 scroll-thin"></div>
      <form data-send class="flex gap-2 border-t border-slate-100 p-3"><input data-input aria-label="Message" placeholder="Ask or give an instruction…" class="flex-1 rounded-md border-0 px-3 py-2 text-sm ring-1 ring-inset ring-slate-300 focus:ring-2 focus:ring-brand-600">
      <button class="rounded-md bg-brand-600 px-3 text-sm font-medium text-white hover:bg-brand-700">Send</button></form></aside>`;
  root.appendChild(el);
  const panel = $('[data-chat]', el);
  const msgs = $('[data-msgs]', el);
  el.querySelectorAll('[data-chat-toggle]').forEach((b) => b.addEventListener('click', () => { panel.hidden = !panel.hidden; if (!panel.hidden) $('[data-input]', el).focus(); }));
  api.get('/ai/status').then((s) => { $('[data-mode]', el).textContent = s.llm ? `LLM: ${s.model} · changes need your confirmation` : 'Offline planner (no API key) · changes need your confirmation'; }).catch(() => {});
  welcome();

  function welcome() {
    mount(msgs, html`<div class="rounded-lg bg-slate-50 p-3 text-sm text-slate-600"><p>Hello ${store.user.name.split(' ')[0]}. Try:</p>
      <div class="mt-2 flex flex-col gap-1.5">${(SUGGESTIONS[store.user.role] || []).map((s) => html`<button data-suggest class="rounded-md bg-white px-2.5 py-1.5 text-left text-xs ring-1 ring-slate-200 hover:ring-brand-500">${s}</button>`)}</div></div>`);
  }

  msgs.addEventListener('click', async (e) => {
    const s = e.target.closest('[data-suggest]');
    if (s) { $('[data-input]', el).value = s.textContent; return; }
    const c = e.target.closest('[data-confirm],[data-cancel]');
    if (!c) return;
    const id = c.dataset.confirm || c.dataset.cancel;
    const box = c.closest('[data-proposal]');
    box.querySelectorAll('button').forEach((b) => { b.disabled = true; });
    try {
      if (c.dataset.confirm) {
        const r = await api.post(`/ai/confirm/${id}`);
        const ok = r.results.filter((x) => x.ok).length;
        const failed = r.results.filter((x) => !x.ok);
        mount(box.querySelector('[data-result]'), html`<p class="mt-2 text-xs ${failed.length ? 'text-amber-700' : 'text-emerald-700'}">✓ Executed ${ok}/${r.results.length}${failed.map((f) => html`<br>✗ ${f.error}`)}</p>`);
        toast(`Proposal executed (${ok}/${r.results.length})`);
        window.dispatchEvent(new Event('doxa:refresh'));
      } else {
        await api.post(`/ai/cancel/${id}`);
        mount(box.querySelector('[data-result]'), html`<p class="mt-2 text-xs text-slate-500">Cancelled — nothing was changed.</p>`);
      }
    } catch (err) { toast(err.message, 'error'); }
  });

  $('[data-send]', el).addEventListener('submit', async (e) => {
    e.preventDefault();
    const inp = $('[data-input]', el);
    const text = inp.value.trim();
    if (!text) return;
    if (history.length === 0) msgs.innerHTML = '';
    inp.value = '';
    history.push({ role: 'user', content: text });
    msgs.insertAdjacentHTML('beforeend', html`<div class="ml-8 rounded-lg bg-brand-600 px-3 py-2 text-sm text-white">${text}</div>`.s);
    const wait = document.createElement('div');
    wait.className = 'text-xs text-slate-400';
    wait.textContent = 'Thinking… (running tools)';
    msgs.appendChild(wait);
    msgs.scrollTop = msgs.scrollHeight;
    try {
      const r = await api.post('/ai/chat', { messages: history });
      history.push({ role: 'assistant', content: r.reply });
      wait.remove();
      msgs.insertAdjacentHTML('beforeend', reply(r).s);
    } catch (err) {
      wait.remove();
      history.pop();
      msgs.insertAdjacentHTML('beforeend', html`<div class="rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">Assistant unavailable: ${err.message}. The rest of the app keeps working.</div>`.s);
    }
    msgs.scrollTop = msgs.scrollHeight;
  });
}

function reply(r) {
  return html`<div class="mr-4 space-y-2">
    <div class="whitespace-pre-line rounded-lg bg-slate-100 px-3 py-2 text-sm">${r.reply}</div>
    ${r.warning ? html`<p class="text-[11px] text-amber-700">${r.warning}</p>` : ''}
    ${r.steps?.length ? html`<details class="text-xs text-slate-500"><summary class="cursor-pointer">${r.steps.length} tool step(s) · ${r.mode}</summary>
      <ol class="mt-1 list-decimal space-y-0.5 pl-5">${r.steps.map((s) => html`<li><code>${s.tool}</code> ${JSON.stringify(s.args)}${s.error ? html` <span class="text-rose-600">${s.error}</span>` : ''}</li>`)}</ol></details>` : ''}
    ${r.search ? html`<details class="rounded-lg border border-slate-200 p-2 text-xs"><summary class="cursor-pointer font-medium">Search details</summary>${searchResults(r.search, { compact: true })}</details>` : ''}
    ${(r.proposals || []).map(proposal)}</div>`;
}

function proposal(p) {
  const rows = (p.items || []).map((i) => {
    const who = i.candidate ? `${i.candidate}` : `#${i.application_id || i.interview_id}`;
    let what = '';
    if (p.kind === 'schedule') what = `${i.evaluator} · ${(i.skills || []).join(', ')} · ${fmtDateTime(i.slot_start)}`;
    else if (p.kind === 'reschedule') what = `${i.old_evaluator} → ${i.evaluator} · ${fmtDateTime(i.slot_start)} ${i.slot_changed ? '(new time)' : '(same time)'}`;
    else if (p.kind === 'reject') what = `Reason: ${i.reject_reason}`;
    else if (p.kind === 'withdraw') what = fmtDateTime(i.slot_start);
    else what = i.comment || '';
    return html`<li class="py-1"><span class="font-medium">${who}</span> <span class="text-slate-600">${what}</span>${i.note ? html`<br><span class="text-amber-700">⚠ ${i.note}</span>` : ''}</li>`;
  });
  return html`<div data-proposal class="rounded-lg border-2 border-brand-500/40 bg-brand-50/40 p-3 text-xs">
    <p class="text-sm font-semibold text-brand-900">Proposal: ${p.summary}</p>
    <ul class="mt-1 divide-y divide-brand-100">${rows}</ul>
    ${(p.notes || []).filter((n) => !(p.items || []).some((i) => i.note && n.endsWith(i.note))).map((n) => html`<p class="mt-1 text-amber-700">⚠ ${n}</p>`)}
    ${(p.unscheduled || p.unresolved || []).map((u) => html`<p class="mt-1 text-rose-700">✗ ${u.candidate}: ${u.reason}</p>`)}
    <div class="mt-2 flex gap-2">${btn('Confirm', `data-confirm="${p.proposal_id}"`)}${btn('Cancel', `data-cancel="${p.proposal_id}"`, 'secondary')}</div>
    <div data-result>${raw('')}</div></div>`;
}
