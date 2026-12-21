// Data table: server-side search, filters, sort, pagination + loading / empty / error states.
import { $, empty, errorBox, html, loading, mount, raw } from './ui.js';

/**
 * dataTable(el, {
 *   fetch: (query) => api.get(...),             // query: { page, size, sort, q, ...filters } -> {items,total,page,pages}
 *   columns: [{ key, label, sort?: 'field', render?: (row) => html }],
 *   filters: [{ name, label, options: [{value,label}] }], search: 'placeholder', size, rowHref?: (row) => '#/..',
 *   emptyTitle, emptyHint, initial: { status: '...' }
 * })  -> { reload }
 */
export function dataTable(el, opts) {
  const state = { page: 1, size: opts.size || 10, sort: opts.sort || '', q: '', ...(opts.initial || {}) };
  mount(el, html`<div class="space-y-3">
    <div class="flex flex-wrap items-center gap-2">
      ${opts.search !== false ? html`<input data-q type="search" placeholder="${opts.search || 'Search…'}" aria-label="Search"
        class="w-full rounded-md border-0 px-3 py-1.5 text-sm ring-1 ring-inset ring-slate-300 focus:ring-2 focus:ring-brand-600 sm:w-64">` : ''}
      ${(opts.filters || []).map((f) => html`<select data-filter="${f.name}" aria-label="${f.label}" class="rounded-md border-0 py-1.5 pl-3 pr-8 text-sm ring-1 ring-inset ring-slate-300">
        <option value="">${f.label}: all</option>${f.options.map((o) => html`<option value="${o.value}" ${state[f.name] === o.value ? 'selected' : ''}>${o.label}</option>`)}</select>`)}
      <span data-count class="ml-auto text-xs text-slate-500"></span>
    </div>
    <div data-body class="overflow-x-auto rounded-lg border border-slate-200 bg-white scroll-thin"></div>
    <div data-pager class="flex items-center justify-end gap-2 text-sm"></div></div>`);
  const body = $('[data-body]', el);
  let timer;
  $('[data-q]', el)?.addEventListener('input', (e) => { clearTimeout(timer); timer = setTimeout(() => { state.q = e.target.value; state.page = 1; load(); }, 250); });
  el.querySelectorAll('[data-filter]').forEach((s) => s.addEventListener('change', () => { state[s.dataset.filter] = s.value; state.page = 1; load(); }));
  el.addEventListener('click', (e) => {
    const th = e.target.closest('[data-sort]');
    if (th) { const k = th.dataset.sort; state.sort = state.sort === k ? `-${k}` : k; load(); return; }
    const pg = e.target.closest('[data-page]');
    if (pg) { state.page = Number(pg.dataset.page); load(); return; }
    if (e.target.closest('[data-retry]')) { load(); return; }
    const tr = e.target.closest('tr[data-href]');
    if (tr && !e.target.closest('button,a,input,select')) location.hash = tr.dataset.href;
  });

  async function load() {
    mount(body, loading());
    let data;
    try { data = await opts.fetch({ ...state }); } catch (err) { mount(body, errorBox(err)); return; }
    $('[data-count]', el).textContent = `${data.total} result${data.total === 1 ? '' : 's'}`;
    if (!data.items.length) {
      mount(body, html`<div class="p-4">${empty(opts.emptyTitle || 'Nothing here yet', state.q ? 'Try another search or filter.' : (opts.emptyHint || ''))}</div>`);
    } else {
      const arrow = (k) => (state.sort === k ? ' ↑' : state.sort === `-${k}` ? ' ↓' : '');
      mount(body, html`<table class="min-w-full divide-y divide-slate-200 text-sm">
        <thead class="bg-slate-50"><tr>${opts.columns.map((c) => html`<th scope="col" class="whitespace-nowrap px-4 py-2.5 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">
          ${c.sort ? html`<button data-sort="${c.sort}" class="hover:text-slate-800">${c.label}${arrow(c.sort)}</button>` : c.label}</th>`)}</tr></thead>
        <tbody class="divide-y divide-slate-100">${data.items.map((row) => html`<tr ${opts.rowHref ? raw(`data-href="${opts.rowHref(row)}"`) : ''} class="${opts.rowHref ? 'cursor-pointer hover:bg-brand-50/50' : ''}">
          ${opts.columns.map((c) => html`<td class="px-4 py-2.5 align-top">${c.render ? c.render(row) : row[c.key]}</td>`)}</tr>`)}</tbody></table>`);
    }
    const pager = $('[data-pager]', el);
    mount(pager, data.pages > 1 ? html`<button data-page="${data.page - 1}" ${data.page <= 1 ? 'disabled' : ''} class="rounded px-2 py-1 ring-1 ring-slate-300 disabled:opacity-40">‹ Prev</button>
      <span class="text-slate-500">Page ${data.page} / ${data.pages}</span>
      <button data-page="${data.page + 1}" ${data.page >= data.pages ? 'disabled' : ''} class="rounded px-2 py-1 ring-1 ring-slate-300 disabled:opacity-40">Next ›</button>` : '');
  }
  load();
  return { reload: load, state };
}
