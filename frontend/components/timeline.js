// History timeline (who / what / when). Works on /entities/{t}/{id}/timeline and /recruitments/{id}/timeline rows.
import { badge, empty, fmtDateTime, html, ROLE_LABELS } from './ui.js';

const VERBS = {
  create: 'created', submit: 'submitted to HR', resubmit: 'resubmitted', approve: 'approved', needs_info: 'asked for more info',
  reject: 'rejected', submit_hr: 'submitted to HR', send_back: 'sent back', publish: 'published', revise: 'created a new version',
  propose: 'proposed the strategy', repropose: 'proposed the strategy again', shortlist: 'shortlisted', schedule: 'scheduled an interview',
  evaluate: 'completed the evaluations', send_to_hr: 'sent the summary to HR', request_extra: 'requested an extra evaluation',
  decide: 'recorded a verdict', confirm: 'confirmed the interview', request_alternative: 'asked for another date',
  reschedule: 'rescheduled', cancel: 'cancelled', withdraw: 'withdrew', complete: 'completed the interview', received: 'application received',
  submit_ev: 'submitted an evaluation', manager_opinion: 'gave an opinion', questions_generated: 'generated interview questions',
  download: 'downloaded the resume', search: 'ran an AI resume search',
};

export function describe(e) {
  const [ent, act] = e.action.split('.');
  if (ent === 'ai') return `AI assistant: ${e.action.replace('ai.', '').replace('tool.', 'tool ')}`;
  const verb = VERBS[act === 'submit' && ent === 'evaluation' ? 'submit_ev' : act] || act;
  const p = e.payload || {};
  let detail = '';
  if (p.comment) detail = `“${p.comment}”`;
  if (p.reject_reason) detail = `Reason: ${p.reject_reason}`;
  if (p.verdict) detail = `Verdict: ${p.verdict}${p.comment ? ` — “${p.comment}”` : ''}`;
  if (p.summary) detail = p.summary;
  if (p.change_note) detail = p.change_note;
  if (ent === 'interview' && p.slot_start) detail = `${p.evaluator ? p.evaluator + ', ' : ''}${fmtDateTime(p.slot_start)}${p.posting_version ? ` · posting v${p.posting_version}` : ''}`;
  if (ent === 'evaluation') detail = `overall ${p.overall}/5 · posting v${p.posting_version}`;
  return { ent, verb, detail, version: p.version };
}

export function timeline(events, { showEntity = false } = {}) {
  if (!events?.length) return empty('No history yet');
  return html`<ol class="relative space-y-4 border-l border-slate-200 pl-5">${events.map((e) => {
    if (e.label) { // candidate (sanitized) view
      return html`<li class="relative"><span class="absolute -left-[26px] top-1 h-3 w-3 rounded-full border-2 border-white bg-brand-500"></span>
        <p class="text-sm font-medium">${e.label}</p><p class="text-xs text-slate-500">${fmtDateTime(e.ts)}</p></li>`;
    }
    const d = describe(e);
    const ai = e.payload?.via === 'ai' || e.action.startsWith('ai.');
    return html`<li class="relative"><span class="absolute -left-[26px] top-1 h-3 w-3 rounded-full border-2 border-white ${ai ? 'bg-violet-500' : 'bg-brand-500'}"></span>
      <div class="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm">
        ${showEntity && d.ent ? html`<span class="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-slate-600">${d.ent} #${e.entity_id}${d.version ? ` v${d.version}` : ''}</span>` : ''}
        <span class="font-medium">${e.actor}</span><span class="text-slate-600">${typeof d === 'string' ? d : d.verb}</span>
        ${e.to || e.payload?.to ? badge(e.to || e.payload.to) : ''}${ai ? html`<span class="rounded bg-violet-50 px-1.5 text-[11px] text-violet-700 ring-1 ring-violet-200">via AI</span>` : ''}</div>
      ${d.detail ? html`<p class="mt-0.5 text-sm text-slate-600">${d.detail}</p>` : ''}
      <p class="text-xs text-slate-400">${fmtDateTime(e.ts)}${e.actor_role ? ` · ${ROLE_LABELS[e.actor_role] || e.actor_role}` : ''}</p></li>`;
  })}</ol>`;
}
