import { html, mount, pageHeader } from '../../components/ui.js';
import { requestsTable } from '../manager/requests.js';

export async function render(el) {
  mount(el, html`${pageHeader('All recruitment requests', 'Approve, ask for more information (not a rejection) or reject with a reason.')}<div data-t></div>`);
  requestsTable(el.querySelector('[data-t]'), '#/hr/requests');
}
