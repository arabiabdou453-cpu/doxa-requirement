// Posting detail: versions (never overwritten), search strategy (step 4), applications + AI search (steps 5-6).
import { api } from '../../api.js';
import { renderActions } from '../../components/actions.js';
import { clearErrors, formError, input, readForm, showErrors, splitList } from '../../components/form.js';
import { openModal } from '../../components/modal.js';
import { searchPanel } from '../../components/search.js';
import { dataTable } from '../../components/table.js';
import { timeline } from '../../components/timeline.js';
import { toast } from '../../components/toast.js';
import { badge, btn, card, errorBox, fmtDate, html, loading, mount, pageHeader, stepper, tags } from '../../components/ui.js';
import { store } from '../../store.js';

const APP_STATUS = { name: 'status', label: 'Status', options: ['RECEIVED', 'SHORTLISTED', 'REJECTED', 'INTERVIEW_SCHEDULED', 'EVALUATED', 'SENT_TO_HR', 'DECIDED'].map((s) => ({ value: s, label: s.replace(/_/g, ' ').toLowerCase() })) };

function versionDiff(v, prev) {
  if (!prev) return '';
  const moved = (a, b) => a.filter((x) => !b.includes(x));
  const added = moved(v.must_have, prev.must_have);
  const removed = moved(prev.must_have, v.must_have);
  return html`${added.length ? html`<span class="text-xs text-rose-700">+ must: ${added.join(', ')} </span>` : ''}${removed.length ? html`<span class="text-xs text-emerald-700">− must: ${removed.join(', ')}</span>` : ''}`;
}

export async function render(el, { id }) {
  mount(el, loading());
  let p;
  try { p = await api.get(`/postings/${id}`); } catch (e) { mount(el, errorBox(e, false)); return; }
  const role = store.user.role;
  const isOwner = role === 'recruiter';
  const versions = p.versions.slice().reverse();
  mount(el, html`${pageHeader(p.title, `Posting #${p.id} · current version v${p.version} · recruiter ${p.recruiter?.name || '—'}`, html`${badge(p.status)}${isOwner ? btn('Edit → new version', 'data-revise', 'secondary') : ''}`)}
    ${p.hr_comment && p.status === 'DRAFT' ? html`<div class="mb-4 rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">HR asked for changes: “${p.hr_comment}”</div>` : ''}
    <div class="mb-4 rounded-xl border border-slate-200 bg-white p-4">${stepper('posting', p.status)}</div>
    <div class="grid gap-6 lg:grid-cols-3">
      <div class="space-y-6 lg:col-span-2">
        ${card('Posting content', html`<div class="mb-3 flex flex-wrap items-center gap-2"><label class="text-xs text-slate-500" for="ver">Version</label>
          <select id="ver" data-ver class="rounded-md border-0 py-1 pl-2 pr-8 text-sm ring-1 ring-slate-300">${versions.map((v) => html`<option value="${v.version}">v${v.version}${v.is_current ? ' (current)' : ''} — ${fmtDate(v.created_at)} — ${v.status.toLowerCase()}</option>`)}</select></div>
          <div data-vbody></div>`)}
        ${role !== 'manager' ? card('Applications', html`<div data-apps></div>`) : ''}
        ${['recruiter', 'hr'].includes(role) ? card('✦ AI resume search', html`<div data-search></div>`) : ''}
      </div>
      <div class="space-y-6">
        ${card('Actions', html`<div data-actions></div>`)}
        ${card('Search strategy (step 4)', html`<div data-strategy></div>`)}
        ${card('Version history', html`<ol class="space-y-2 text-sm">${p.versions.map((v, i) => html`<li class="rounded-md border border-slate-100 p-2"><div class="flex items-center justify-between"><b>v${v.version}</b>${badge(v.status)}</div>
          <div class="text-xs text-slate-500">${fmtDate(v.created_at)}${v.change_note ? ` · ${v.change_note}` : ''}</div>${versionDiff(v, p.versions[i - 1])}</li>`)}</ol>`)}
        ${card('History', html`<div data-tl>${loading()}</div>`)}
      </div></div>`);
  const refresh = () => render(el, { id });
  const showVersion = (num) => {
    const v = p.versions.find((x) => x.version === Number(num));
    mount(el.querySelector('[data-vbody]'), html`<div class="mb-3 grid gap-3 sm:grid-cols-2"><div><p class="text-xs font-medium uppercase text-slate-500">Must have on arrival</p>${tags(v.must_have, 'bg-rose-50 text-rose-700')}</div>
      <div><p class="text-xs font-medium uppercase text-slate-500">Nice to have</p>${tags(v.nice_to_have, 'bg-emerald-50 text-emerald-700')}</div></div>
      <pre class="whitespace-pre-wrap rounded-lg bg-slate-50 p-4 font-sans text-sm text-slate-700">${v.content}</pre>`);
  };
  el.querySelector('[data-ver]').addEventListener('change', (e) => showVersion(e.target.value));
  showVersion(p.version);
  renderActions(el.querySelector('[data-actions]'), 'posting', p.id, p.actions, { onDone: refresh });
  renderStrategy(el.querySelector('[data-strategy]'), p, refresh);
  el.querySelector('[data-revise]')?.addEventListener('click', () => reviseModal(p, refresh));
  const appsEl = el.querySelector('[data-apps]');
  if (appsEl) {
    const table = dataTable(appsEl, {
      fetch: (q) => api.get('/applications', { ...q, posting_id: p.id }),
      columns: [
        { key: 'candidate', label: 'Candidate', sort: 'candidate.name', render: (a) => html`<span class="font-medium">${a.candidate.name}</span> <span class="text-xs text-slate-400">#${a.id}</span>` },
        { key: 'status', label: 'Status', sort: 'status', render: (a) => html`${badge(a.status)}${a.reject_reason ? html`<div class="mt-1 max-w-xs text-xs text-rose-700">${a.reject_reason}</div>` : ''}` },
        { key: 'created_at', label: 'Received', sort: 'created_at', render: (a) => fmtDate(a.created_at) },
        { key: 'act', label: '', render: (a) => (isOwner && a.status === 'RECEIVED' ? html`<span class="flex gap-1">${btn('Shortlist', `data-sl="${a.id}"`, 'secondary')}${btn('Reject…', `data-rj="${a.id}"`, 'danger')}</span>` : '') },
      ],
      filters: [APP_STATUS], search: 'Search candidates…', rowHref: (a) => `#/${role}/applications/${a.id}`, emptyTitle: 'No application yet',
    });
    appsEl.addEventListener('click', async (e) => {
      const sl = e.target.closest('[data-sl]');
      const rj = e.target.closest('[data-rj]');
      if (sl) { sl.disabled = true; try { await api.action('application', sl.dataset.sl, 'shortlist', {}); toast('Shortlisted'); table.reload(); } catch (err) { sl.disabled = false; toast(err.message, 'error'); } }
      if (rj) rejectModal(Number(rj.dataset.rj), () => table.reload());
    });
    const searchEl = el.querySelector('[data-search]');
    if (searchEl) {
      searchPanel(searchEl, p.id, isOwner ? { onShortlist: async (appId, b) => {
        b.disabled = true;
        try { await api.action('application', appId, 'shortlist', { comment: 'Shortlisted from AI search (quotes checked)' }); toast('Shortlisted'); b.textContent = 'Shortlisted ✓'; table.reload(); } catch (err) { b.disabled = false; toast(err.message, 'error'); }
      } } : {});
    }
  }
  try { mount(el.querySelector('[data-tl]'), timeline(await api.get(`/entities/posting/${p.id}/timeline`))); } catch (e) { mount(el.querySelector('[data-tl]'), errorBox(e, false)); }
}

function renderStrategy(box, p, refresh) {
  const s = p.strategy;
  const isOwner = store.user.role === 'recruiter';
  if (!s || s.status === 'REJECTED') {
    mount(box, html`${s ? html`<p class="mb-2 text-sm text-rose-700">Rejected by HR: ${s.reject_reason}</p>` : html`<p class="mb-2 text-sm text-slate-500">No strategy proposed yet. HR must approve it before publishing.</p>`}
      ${isOwner ? html`<form data-sform class="space-y-2" novalidate>
        <fieldset data-field="channels"><legend class="text-sm font-medium">Channels <span class="text-rose-600">*</span></legend>
        ${['Internal posting', 'Job boards', 'LinkedIn', 'Professional networks', 'Specialised recruitment firm'].map((c) => html`<label class="mt-1 flex items-center gap-2 text-sm"><input type="checkbox" name="channels" value="${c}" ${(s?.channels || []).includes(c) ? 'checked' : ''}> ${c}</label>`)}
        <p data-error class="mt-1 hidden text-xs text-rose-600"></p></fieldset>
        ${input({ name: 'note', label: 'Rationale', kind: 'textarea', value: s?.note || '' })}${formError()}
        ${btn(s ? 'Propose again' : 'Propose to HR', 'type="submit"')}</form>` : ''}`);
    const f = box.querySelector('[data-sform]');
    f?.addEventListener('submit', async (e) => {
      e.preventDefault();
      clearErrors(f);
      const channels = [...f.querySelectorAll('[name=channels]:checked')].map((x) => x.value);
      if (!channels.length) return showErrors(f, { channels: 'Pick at least one channel' });
      try {
        if (s) await api.action('strategy', s.id, 'repropose', { channels, note: f.note.value });
        else await api.post('/strategies', { posting_id: p.id, channels, note: f.note.value });
        toast('Strategy sent to HR');
        refresh();
      } catch (err) { showErrors(f, err.fields, err.message); }
    });
    return;
  }
  mount(box, html`<div class="space-y-2"><div class="flex items-center justify-between">${badge(s.status)}<span class="text-xs text-slate-500">${fmtDate(s.created_at)}</span></div>
    ${tags(s.channels, 'bg-brand-50 text-brand-700')}${s.note ? html`<p class="text-sm text-slate-600">${s.note}</p>` : ''}<div data-sactions class="pt-2"></div></div>`);
  renderActions(box.querySelector('[data-sactions]'), 'strategy', s.id, p.strategy_actions || [], { onDone: refresh });
}

function reviseModal(p, refresh) {
  const m = openModal(`Edit “${p.title}” → creates v${p.version + 1}`, html`<form class="space-y-3" novalidate>
    <p class="rounded-md bg-sky-50 px-3 py-2 text-xs text-sky-800">v${p.version} stays readable. Interviews already scheduled keep the version they were pinned to.</p>
    ${input({ name: 'must_have', label: 'Must have on arrival', required: true, value: p.must_have.join(', '), hint: 'Comma separated' })}
    ${input({ name: 'nice_to_have', label: 'Nice to have', value: p.nice_to_have.join(', '), hint: 'Comma separated' })}
    <div data-field="content"><label class="text-sm font-medium" for="f-content">Posting text <span class="text-rose-600">*</span></label>
      <textarea id="f-content" name="content" rows="10" class="mt-1 block w-full rounded-md border-0 px-3 py-2 font-mono text-xs ring-1 ring-inset ring-slate-300">${p.content}</textarea><p data-error class="mt-1 hidden text-xs text-rose-600"></p></div>
    ${input({ name: 'change_note', label: 'What changed and why?', required: true })}${formError()}
    <div class="flex justify-end gap-2">${btn('Cancel', 'type="button" data-close', 'secondary')}${btn(`Create v${p.version + 1}`, 'type="submit"')}</div></form>`, { wide: true });
  const f = m.el.querySelector('form');
  f.addEventListener('submit', async (e) => {
    e.preventDefault();
    clearErrors(f);
    const d = readForm(f);
    const errs = {};
    if (!d.content) errs.content = 'Required';
    if (!d.change_note) errs.change_note = 'Explain the change (kept in the audit log)';
    if (!splitList(d.must_have).length) errs.must_have = 'At least one';
    if (Object.keys(errs).length) return showErrors(f, errs);
    try {
      await api.post(`/postings/${p.id}/versions`, { ...d, must_have: splitList(d.must_have), nice_to_have: splitList(d.nice_to_have) });
      toast(`Version v${p.version + 1} created (draft): submit it to HR`);
      m.close();
      refresh();
    } catch (err) { showErrors(f, err.fields, err.message); }
  });
}

export function rejectModal(appId, done) {
  const m = openModal('Reject application', html`<form class="space-y-3" novalidate>${input({ name: 'reject_reason', label: 'Reason (mandatory, kept in the file)', kind: 'textarea', required: true })}${formError()}
    <div class="flex justify-end gap-2">${btn('Cancel', 'type="button" data-close', 'secondary')}${btn('Reject', 'type="submit"', 'danger')}</div></form>`);
  const f = m.el.querySelector('form');
  f.addEventListener('submit', async (e) => {
    e.preventDefault();
    clearErrors(f);
    const reason = f.reject_reason.value.trim();
    if (!reason) return showErrors(f, { reject_reason: 'A rejection reason is mandatory' });
    try { await api.action('application', appId, 'reject', { reject_reason: reason }); toast('Application rejected'); m.close(); done(); } catch (err) { showErrors(f, err.fields, err.message); }
  });
}

