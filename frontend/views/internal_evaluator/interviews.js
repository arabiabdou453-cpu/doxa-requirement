// All interviews (coordinator view) with filters; withdrawn / other-date rows need rescheduling.
import { api } from '../../api.js';
import { dataTable } from '../../components/table.js';
import { badge, fmtDateTime, html, mount, pageHeader, tags } from '../../components/ui.js';

export const IV_STATUS = { name: 'status', label: 'Status', options: [['PROPOSED', 'Proposed'], ['CONFIRMED', 'Confirmed'], ['ALT_REQUESTED', 'Other date asked'], ['WITHDRAWN', 'Evaluator withdrew'], ['COMPLETED', 'Completed'], ['CANCELLED', 'Cancelled']].map(([value, label]) => ({ value, label })) };

export const ivColumns = (who = 'evaluator') => [
  { key: 'slot_start', label: 'Slot', sort: 'slot_start', render: (iv) => html`<span class="whitespace-nowrap">${fmtDateTime(iv.slot_start)}</span>` },
  { key: 'candidate', label: 'Candidate', sort: 'candidate.name', render: (iv) => html`<span class="font-medium">${iv.candidate?.name}</span><div class="text-xs text-slate-500">${iv.posting_title} · v${iv.posting_version}</div>` },
  ...(who === 'evaluator' ? [{ key: 'evaluator', label: 'Evaluator', sort: 'evaluator.name', render: (iv) => iv.evaluator?.name }] : []),
  { key: 'skills', label: 'Skills', render: (iv) => html`${tags(iv.skills)}<div class="text-xs text-slate-500">${iv.kind === 'role_play' ? 'role play' : 'technical'}</div>` },
  { key: 'status', label: 'Status', sort: 'status', render: (iv) => html`${badge(iv.status)}${iv.has_evaluation ? html`<div class="mt-1 text-xs text-teal-700">evaluated ✓</div>` : ''}` },
];

export async function render(el) {
  mount(el, html`${pageHeader('All interviews', 'Withdrawn or “other date” interviews must be rescheduled: open one, or ask the assistant to propose a reschedule.')}<div data-t></div>`);
  dataTable(el.querySelector('[data-t]'), {
    fetch: (q) => api.get('/interviews', q), size: 15,
    columns: ivColumns('evaluator'), filters: [IV_STATUS], search: 'Search candidate, evaluator, posting…',
    rowHref: (iv) => `#/internal_evaluator/interviews/${iv.id}`, emptyTitle: 'No interview',
  });
}
