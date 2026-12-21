// RAG resume search panel + result list (quotes highlighted, course-only profiles shown as excluded).
import { api } from '../api.js';
import { badge, btn, empty, errorBox, html, loading, mount } from './ui.js';

const EVIDENCE = {
  project_experience: ['Real project experience', 'bg-emerald-50 text-emerald-700 ring-emerald-200'],
  training_only: ['Training course only', 'bg-amber-50 text-amber-800 ring-amber-200'],
  mention_only: ['Keyword only', 'bg-slate-100 text-slate-600 ring-slate-200'],
  none: ['No evidence', 'bg-slate-100 text-slate-500 ring-slate-200'],
};

export function searchResults(r, { compact = false, onShortlist = null } = {}) {
  if (!r.results.length) return empty('No matching resume', `Searched ${r.searched} resume(s) you can access.`);
  const rel = r.results.filter((x) => x.relevant);
  const other = r.results.filter((x) => !x.relevant);
  const item = (x) => {
    const [label, cls] = EVIDENCE[x.evidence_type] || EVIDENCE.none;
    return html`<li class="rounded-lg border ${x.relevant ? 'border-emerald-200 bg-white' : 'border-slate-200 bg-slate-50'} p-3">
      <div class="flex flex-wrap items-center gap-2"><a href="#/${location.hash.split('/')[1]}/applications/${x.application_id}" class="font-medium text-brand-700 hover:underline">${x.candidate}</a>
        <span class="text-xs text-slate-400">#${x.application_id}</span><span class="rounded-full px-2 py-0.5 text-[11px] ring-1 ${cls}">${label}</span>${badge(x.status)}
        ${onShortlist && x.relevant && x.status === 'RECEIVED' ? html`<span class="ml-auto">${btn('Shortlist…', `data-shortlist="${x.application_id}"`, 'secondary')}</span>` : ''}</div>
      <p class="mt-1 text-sm text-slate-700">${x.reasoning}</p>
      ${x.quotes.map((q) => html`<blockquote class="mt-1 border-l-2 ${x.relevant ? 'border-emerald-400' : 'border-amber-400'} pl-2 text-xs italic text-slate-600"><mark>${q}</mark></blockquote>`)}</li>`;
  };
  return html`<div class="space-y-3">
    <p class="text-xs text-slate-500">Searched <b>${r.searched}</b> resume(s) you can access · judged ${r.judged} · <b>${rel.length}</b> with real experience · mode: ${r.mode === 'llm' ? 'LLM judge (quotes verified)' : 'deterministic judge'}</p>
    ${r.warning ? html`<p class="text-xs text-amber-700">${r.warning}</p>` : ''}
    <ul class="space-y-2">${rel.map(item)}</ul>
    ${other.length ? html`<details ${compact ? '' : 'open'}><summary class="cursor-pointer text-sm font-medium text-slate-600">Not retained (${other.length}): course only or missing evidence</summary><ul class="mt-2 space-y-2">${other.map(item)}</ul></details>` : ''}</div>`;
}

export function searchPanel(el, postingId, { onShortlist } = {}) {
  mount(el, html`<form data-search class="flex flex-col gap-2 sm:flex-row">
      <input name="q" required minlength="3" value="Candidates who worked on banking projects with Power BI" aria-label="Search query"
        class="flex-1 rounded-md border-0 px-3 py-2 text-sm ring-1 ring-inset ring-slate-300 focus:ring-2 focus:ring-brand-600">
      ${btn('✦ Search resumes', 'type="submit"')}</form>
    <p class="mt-1 text-xs text-slate-500">Semantic search: separates real project experience from short courses and quotes the exact passages.</p>
    <div data-results class="mt-4"></div>`);
  const out = el.querySelector('[data-results]');
  el.querySelector('form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const q = e.target.q.value.trim();
    if (q.length < 3) return;
    mount(out, loading('Searching and judging resumes…'));
    try {
      const r = await api.post('/ai/search', { query: q, posting_id: postingId });
      mount(out, searchResults(r, { onShortlist }));
    } catch (err) { mount(out, errorBox(err, false)); }
  });
  out.addEventListener('click', (e) => {
    const b = e.target.closest('[data-shortlist]');
    if (b && onShortlist) onShortlist(Number(b.dataset.shortlist), b);
  });
}
