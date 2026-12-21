// HR decision helper: manager vs evaluators per criterion, divergences and points to verify.
import { api } from '../api.js';
import { btn, html, loading, mount, raw } from './ui.js';

const cell = (v, divergent) => (v == null
  ? html`<span class="text-slate-300">—</span>`
  : html`<span class="inline-block w-7 rounded py-0.5 text-center text-xs font-semibold ${raw(v >= 4 ? 'bg-emerald-100 text-emerald-800' : v <= 2 ? 'bg-rose-100 text-rose-800' : 'bg-slate-100 text-slate-700')} ${divergent ? 'ring-2 ring-amber-400' : ''}">${v}</span>`);

export function compareView(c) {
  return html`<div class="space-y-4">
    <div class="overflow-x-auto rounded-lg border border-slate-200 scroll-thin"><table class="min-w-full text-sm">
      <thead class="bg-slate-50 text-xs text-slate-500"><tr><th class="px-3 py-2 text-left">Criterion</th>
        ${c.columns.map((col) => html`<th class="px-3 py-2 text-center"><div class="font-semibold text-slate-700">${col.who}</div>
          <div class="font-normal">${col.role === 'manager' ? 'manager' : col.kind} · v${col.posting_version}</div>
          ${col.assigned_skills ? html`<div class="font-normal text-slate-400">assessed: ${col.assigned_skills.join(', ')}</div>` : ''}</th>`)}</tr></thead>
      <tbody class="divide-y divide-slate-100">
        ${c.rows.map((r) => html`<tr class="${r.divergent ? 'bg-amber-50/60' : ''}"><td class="px-3 py-2 font-medium">${r.criterion}${r.divergent ? html` <span class="text-xs text-amber-700">⚠ gap ${r.spread}</span>` : ''}</td>
          ${c.columns.map((col) => html`<td class="px-3 py-2 text-center">${cell(r.scores[col.key], r.divergent)}</td>`)}</tr>`)}
        <tr class="bg-slate-50 font-semibold"><td class="px-3 py-2">Overall</td>${c.columns.map((col) => html`<td class="px-3 py-2 text-center">${cell(col.overall, Math.abs(c.overall_gap || 0) >= 2)}</td>`)}</tr>
      </tbody></table></div>
    <div class="grid gap-4 md:grid-cols-2">
      <div class="rounded-lg border border-amber-200 bg-amber-50 p-3"><p class="text-sm font-semibold text-amber-900">Divergences</p>
        <ul class="mt-1 list-disc space-y-1 pl-5 text-sm text-amber-900">${c.divergences.length ? c.divergences.map((d) => html`<li>${d}</li>`) : html`<li>None</li>`}</ul></div>
      <div class="rounded-lg border border-sky-200 bg-sky-50 p-3"><p class="text-sm font-semibold text-sky-900">Points to verify before deciding</p>
        <ul class="mt-1 list-disc space-y-1 pl-5 text-sm text-sky-900">${c.points_to_verify.map((p) => html`<li>${p}</li>`)}</ul></div></div>
    <details class="text-sm"><summary class="cursor-pointer font-medium text-slate-600">Comments side by side</summary>
      <div class="mt-2 grid gap-2 md:grid-cols-${Math.min(c.columns.length, 3)}">${c.columns.map((col) => html`<div class="rounded-lg border border-slate-200 p-3"><p class="text-xs font-semibold">${col.who}</p><p class="mt-1 text-sm text-slate-700">${col.comment}</p></div>`)}</div></details>
    <div data-narrative>${btn('✦ Ask AI for a narrative summary', 'data-ai-narrative', 'ghost')}</div></div>`;
}

export async function mountCompare(el, appId) {
  mount(el, loading('Comparing evaluations…'));
  const c = await api.get(`/applications/${appId}/compare`);
  if (!c.columns.length) { mount(el, html`<p class="text-sm text-slate-500">No evaluation recorded yet.</p>`); return; }
  mount(el, compareView(c));
  el.querySelector('[data-ai-narrative]')?.addEventListener('click', async (e) => {
    const box = el.querySelector('[data-narrative]');
    e.target.disabled = true;
    mount(box, loading('Asking the AI…'));
    try {
      const r = await api.get(`/applications/${appId}/compare`, { ai: true });
      mount(box, r.narrative ? html`<div class="whitespace-pre-line rounded-lg border border-violet-200 bg-violet-50 p-3 text-sm">${r.narrative}</div>`
        : html`<p class="text-xs text-slate-500">${r.narrative_error || 'AI not configured (no API key): the deterministic analysis above is complete.'}</p>`);
    } catch (err) { mount(box, html`<p class="text-xs text-rose-600">${err.message}</p>`); }
  });
}
