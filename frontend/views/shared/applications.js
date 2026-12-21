// Applications list: HR decisions (final review), manager candidates (shortlisted+), recruiter all.
import { api } from '../../api.js';
import { dataTable } from '../../components/table.js';
import { badge, fmtDate, html, mount, pageHeader } from '../../components/ui.js';
import { store } from '../../store.js';

const STATUSES = ['RECEIVED', 'SHORTLISTED', 'REJECTED', 'INTERVIEW_SCHEDULED', 'EVALUATED', 'SENT_TO_HR', 'DECIDED'];
const DSTATES = [['PENDING_BOTH', 'Waiting HR + manager'], ['PENDING_HR', 'Waiting HR'], ['PENDING_MANAGER', 'Waiting manager'], ['CONFLICT', 'Disagreement'], ['FINAL', 'Final']];

const CONF = {
  hr: { title: 'Final decisions', sub: 'Files sent to HR. A decision is final only when you and the manager agree.', initial: { status: 'SENT_TO_HR' }, statuses: ['SENT_TO_HR', 'DECIDED', 'EVALUATED', 'INTERVIEW_SCHEDULED', 'SHORTLISTED'] },
  manager: { title: 'Candidates', sub: 'Shortlisted candidates for your requests: give your opinion and take part in the final decision.', initial: {}, statuses: STATUSES.filter((s) => !['RECEIVED', 'REJECTED'].includes(s)) },
  recruiter: { title: 'Applications', sub: 'All applications received on your postings.', initial: {}, statuses: STATUSES },
};

export async function render(el) {
  const role = store.user.role;
  const c = CONF[role];
  mount(el, html`${pageHeader(c.title, c.sub)}<div data-t></div>`);
  const filters = [{ name: 'status', label: 'Status', options: c.statuses.map((s) => ({ value: s, label: s.replace(/_/g, ' ').toLowerCase() })) }];
  if (role !== 'recruiter') filters.push({ name: 'decision_state', label: 'Decision', options: DSTATES.map(([value, label]) => ({ value, label })) });
  dataTable(el.querySelector('[data-t]'), {
    fetch: (q) => api.get('/applications', q),
    initial: c.initial, sort: '-id',
    columns: [
      { key: 'candidate', label: 'Candidate', sort: 'candidate.name', render: (a) => html`<span class="font-medium">${a.candidate.name}</span> <span class="text-xs text-slate-400">#${a.id}</span>` },
      { key: 'posting', label: 'Posting', sort: 'posting.title', render: (a) => html`${a.posting.title} <span class="text-xs text-slate-500">v${a.posting.version}</span>` },
      { key: 'status', label: 'Status', sort: 'status', render: (a) => badge(a.status) },
      { key: 'decision', label: 'Decision', render: (a) => (a.decision_state === 'NOT_READY' ? html`<span class="text-xs text-slate-400">—</span>` : badge(a.decision_state, { decision: true })) },
      { key: 'interviews', label: 'Interviews', render: (a) => a.interview_count },
      { key: 'created_at', label: 'Received', sort: 'created_at', render: (a) => fmtDate(a.created_at) },
    ],
    filters, search: 'Search candidate or posting…', rowHref: (a) => `#/${role}/applications/${a.id}`,
    emptyTitle: role === 'hr' ? 'No file waiting for a decision' : 'No application',
  });
}
