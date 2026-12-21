// Audit log: every action (who, what, when), including AI tool calls and confirmed AI proposals.
import { api } from '../../api.js';
import { dataTable } from '../../components/table.js';
import { describe } from '../../components/timeline.js';
import { fmtDateTime, html, mount, pageHeader, ROLE_LABELS } from '../../components/ui.js';

const ENTITIES = ['request', 'posting', 'strategy', 'application', 'interview', 'evaluation', 'decision', 'ai'];

export async function render(el) {
  mount(el, html`${pageHeader('Audit log', 'Append-only record of every action. Purple rows were performed through the AI assistant (after human confirmation).')}<div data-t></div>`);
  dataTable(el.querySelector('[data-t]'), {
    fetch: (q) => api.get('/audit', q), size: 20, sort: '-ts',
    columns: [
      { key: 'ts', label: 'When', sort: 'ts', render: (e) => html`<span class="whitespace-nowrap">${fmtDateTime(e.ts)}</span>` },
      { key: 'actor', label: 'Who', sort: 'actor', render: (e) => html`${e.actor}<div class="text-xs text-slate-500">${ROLE_LABELS[e.actor_role] || e.actor_role || ''}</div>` },
      { key: 'action', label: 'Action', sort: 'action', render: (e) => {
        const d = describe(e);
        const ai = e.payload?.via === 'ai' || e.action.startsWith('ai.');
        return html`<code class="rounded px-1.5 py-0.5 text-xs ${ai ? 'bg-violet-100 text-violet-800' : 'bg-slate-100'}">${e.action}</code>${typeof d === 'object' && d.detail ? html`<div class="mt-1 max-w-md text-xs text-slate-600">${d.detail}</div>` : ''}`;
      } },
      { key: 'entity', label: 'Entity', sort: 'entity', render: (e) => html`${e.entity} #${e.entity_id ?? '—'}` },
      { key: 'rec', label: 'Recruitment', render: (e) => (e.request_id ? html`<a class="text-brand-700 hover:underline" href="#/hr/recruitments/${e.request_id}">#${e.request_id}</a>` : '—') },
    ],
    filters: [{ name: 'entity', label: 'Entity', options: ENTITIES.map((x) => ({ value: x, label: x })) }],
    search: 'Search action, person…', emptyTitle: 'No audit entry',
  });
}
