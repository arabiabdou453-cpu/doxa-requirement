// Recruitment request detail (manager / HR / recruiter). Manager can edit + resubmit when HR asks for info.
import { api } from '../../api.js';
import { renderActions } from '../../components/actions.js';
import { timeline } from '../../components/timeline.js';
import { toast } from '../../components/toast.js';
import { badge, btn, card, errorBox, field, html, loading, mount, pageHeader, stepper, tags } from '../../components/ui.js';
import { store } from '../../store.js';
import { requestForm } from '../manager/request_form.js';

export async function render(el, { id }) {
  mount(el, loading());
  let r;
  try { r = await api.get(`/requests/${id}`); } catch (e) { mount(el, errorBox(e, false)); return; }
  const role = store.user.role;
  const banner = r.status === 'NEEDS_INFO'
    ? html`<div class="mb-4 rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900"><p class="font-semibold">HR needs more information — this request is NOT rejected.</p><p class="mt-1">“${r.info_request}”</p>${role === 'manager' ? html`<p class="mt-1 text-amber-800">Complete the request below and resubmit it.</p>` : ''}</div>`
    : r.status === 'REJECTED' ? html`<div class="mb-4 rounded-lg border border-rose-300 bg-rose-50 p-4 text-sm text-rose-900"><p class="font-semibold">Rejected by HR</p><p class="mt-1">Reason: ${r.reject_reason}</p></div>` : '';
  const canEdit = role === 'manager' && ['DRAFT', 'NEEDS_INFO'].includes(r.status);
  const postingLink = r.posting ? html`<a class="text-brand-700 underline" href="#/${role}/postings/${r.posting.id}">Posting v${r.posting.version}</a> ${badge(r.posting.status)}` : '';
  mount(el, html`${pageHeader(r.title, `Request #${r.id} · by ${r.manager.name}`, html`${badge(r.status)}${role === 'hr' ? html`<a href="#/hr/recruitments/${r.id}" class="rounded-md px-3 py-1.5 text-sm text-brand-700 ring-1 ring-brand-200 hover:bg-brand-50">Full history</a>` : ''}`)}
    ${banner}
    <div class="mb-4 rounded-xl border border-slate-200 bg-white p-4">${stepper('request', r.status)}</div>
    <div class="grid gap-6 lg:grid-cols-3">
      <div class="space-y-6 lg:col-span-2">
        ${canEdit ? card(r.status === 'DRAFT' ? 'Complete and submit' : 'Complete and resubmit', html`<div data-edit></div>`) : card('Request', html`<dl class="grid gap-4 sm:grid-cols-2">
          ${field('Positions', r.headcount)}${field('Location', r.location)}
          <div class="sm:col-span-2">${field('Why this hire', r.reason)}</div>
          <div class="sm:col-span-2">${field('Responsibilities', r.responsibilities)}</div>
          ${field('Must have on arrival', tags(r.must_have, 'bg-rose-50 text-rose-700'))}${field('Nice to have (can be learned)', tags(r.nice_to_have, 'bg-emerald-50 text-emerald-700'))}
          ${r.posting ? field('Job posting', postingLink) : ''}</dl>`)}
        ${card('History', html`<div data-tl>${loading()}</div>`)}
      </div>
      <div class="space-y-6">
        ${card('Actions', html`<div data-actions></div>${role === 'recruiter' && r.status === 'APPROVED' && !r.posting ? html`<div class="mt-3">${btn('Create the job posting', 'data-create-posting')}</div>` : ''}`)}
        ${card('Status', html`<dl class="space-y-3">${field('Created', new Date(r.created_at).toLocaleString())}${field('Last update', new Date(r.updated_at).toLocaleString())}</dl>`)}
      </div></div>`);
  const refresh = () => render(el, { id });
  renderActions(el.querySelector('[data-actions]'), 'request', r.id, r.actions, { onDone: refresh });
  if (canEdit) {
    requestForm(el.querySelector('[data-edit]'), r, {
      submitLabel: r.status === 'DRAFT' ? 'Submit to HR' : 'Resubmit to HR',
      onSubmit: async (data, submit) => {
        if (r.status === 'NEEDS_INFO' && submit) await api.action('request', r.id, 'resubmit', data);
        else {
          await api.patch(`/requests/${r.id}`, data);
          if (submit) await api.action('request', r.id, 'submit');
        }
        toast(submit ? 'Sent to HR' : 'Saved');
        refresh();
      },
    });
  }
  el.querySelector('[data-create-posting]')?.addEventListener('click', async () => {
    try {
      const p = await api.post('/postings', { request_id: r.id });
      toast('Posting v1 created from the approved request');
      location.hash = `#/recruiter/postings/${p.id}`;
    } catch (e) { toast(e.message, 'error'); }
  });
  try { mount(el.querySelector('[data-tl]'), timeline(await api.get(`/entities/request/${r.id}/timeline`))); } catch (e) { mount(el.querySelector('[data-tl]'), errorBox(e, false)); }
}
