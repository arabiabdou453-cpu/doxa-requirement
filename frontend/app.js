// App shell: role navigation, notifications bell, assistant, routing.
import { api } from './api.js';
import { mountChat } from './components/chat.js';
import { ago, errorBox, html, mount, ROLE_LABELS } from './components/ui.js';
import { match, route } from './router.js';
import { store } from './store.js';

const v = (path) => () => import(path);

route('/login', null, v('./views/login.js'));
// manager
route('/manager', 'manager', v('./views/manager/requests.js'));
route('/manager/new', 'manager', v('./views/manager/request_form.js'));
route('/manager/requests/:id', 'manager', v('./views/shared/request.js'));
route('/manager/postings/:id', 'manager', v('./views/shared/posting.js'));
route('/manager/candidates', 'manager', v('./views/shared/applications.js'));
route('/manager/applications/:id', 'manager', v('./views/shared/application.js'));
// hr
route('/hr', 'hr', v('./views/hr/inbox.js'));
route('/hr/requests', 'hr', v('./views/hr/requests.js'));
route('/hr/requests/:id', 'hr', v('./views/shared/request.js'));
route('/hr/postings', 'hr', v('./views/shared/postings.js'));
route('/hr/postings/:id', 'hr', v('./views/shared/posting.js'));
route('/hr/strategies', 'hr', v('./views/hr/strategies.js'));
route('/hr/decisions', 'hr', v('./views/shared/applications.js'));
route('/hr/applications/:id', 'hr', v('./views/shared/application.js'));
route('/hr/audit', 'hr', v('./views/hr/audit.js'));
route('/hr/recruitments/:id', 'hr', v('./views/hr/recruitment.js'));
// recruiter
route('/recruiter', 'recruiter', v('./views/shared/postings.js'));
route('/recruiter/requests/:id', 'recruiter', v('./views/shared/request.js'));
route('/recruiter/postings/:id', 'recruiter', v('./views/shared/posting.js'));
route('/recruiter/applications', 'recruiter', v('./views/shared/applications.js'));
route('/recruiter/applications/:id', 'recruiter', v('./views/shared/application.js'));
// evaluation coordinator
route('/internal_evaluator', 'internal_evaluator', v('./views/internal_evaluator/scheduling.js'));
route('/internal_evaluator/interviews', 'internal_evaluator', v('./views/internal_evaluator/interviews.js'));
route('/internal_evaluator/interviews/:id', 'internal_evaluator', v('./views/shared/interview.js'));
route('/internal_evaluator/applications/:id', 'internal_evaluator', v('./views/shared/application.js'));
// operational evaluator
route('/external_evaluator', 'external_evaluator', v('./views/external_evaluator/interviews.js'));
route('/external_evaluator/interviews/:id', 'external_evaluator', v('./views/shared/interview.js'));
route('/external_evaluator/applications/:id', 'external_evaluator', v('./views/shared/application.js'));
// candidate
route('/candidate', 'candidate', v('./views/candidate/home.js'));

const NAV = {
  manager: [['#/manager', 'My requests'], ['#/manager/new', 'New request'], ['#/manager/candidates', 'Candidates']],
  hr: [['#/hr', 'Inbox'], ['#/hr/requests', 'Requests'], ['#/hr/postings', 'Postings'], ['#/hr/strategies', 'Strategies'], ['#/hr/decisions', 'Decisions'], ['#/hr/audit', 'Audit log']],
  recruiter: [['#/recruiter', 'Postings'], ['#/recruiter/applications', 'Applications']],
  internal_evaluator: [['#/internal_evaluator', 'Scheduling'], ['#/internal_evaluator/interviews', 'All interviews']],
  external_evaluator: [['#/external_evaluator', 'My interviews']],
  candidate: [['#/candidate', 'My applications']],
};

let shellFor = null;
let pollTimer = null;

function renderShell() {
  const u = store.user;
  const app = document.getElementById('app');
  mount(app, html`<header class="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur">
      <div class="mx-auto flex max-w-7xl items-center gap-4 px-4 py-2.5">
        <a href="#/${u.role}" class="flex items-center gap-2 font-semibold text-brand-900"><span class="grid h-7 w-7 place-items-center rounded-md bg-brand-600 text-sm text-white">D</span><span class="hidden sm:inline">Doxa Recruitment</span></a>
        <nav data-nav class="flex flex-1 gap-1 overflow-x-auto text-sm scroll-thin" aria-label="Main">${NAV[u.role].map(([href, label]) => html`<a href="${href}" class="whitespace-nowrap rounded-md px-3 py-1.5 text-slate-600 hover:bg-slate-100">${label}</a>`)}</nav>
        <div class="relative"><button data-bell aria-label="Notifications" class="relative rounded-full p-2 text-slate-500 hover:bg-slate-100">🔔<span data-unread hidden class="absolute -right-0.5 -top-0.5 grid h-5 min-w-5 place-items-center rounded-full bg-rose-600 px-1 text-[11px] font-semibold text-white"></span></button>
          <div data-notifs hidden class="absolute right-0 mt-2 w-[22rem] max-w-[calc(100vw-2rem)] rounded-xl border border-slate-200 bg-white shadow-xl"></div></div>
        <div class="hidden text-right text-xs leading-tight md:block"><div class="font-medium text-slate-800">${u.name}</div><div class="text-slate-500">${ROLE_LABELS[u.role]}</div></div>
        <button data-logout class="rounded-md px-2 py-1 text-xs text-slate-500 ring-1 ring-slate-200 hover:bg-slate-50">Switch user</button>
      </div></header>
    <main id="view" class="mx-auto max-w-7xl px-4 py-6"></main>`);
  app.querySelector('[data-logout]').addEventListener('click', () => store.logout());
  const bell = app.querySelector('[data-bell]');
  const panel = app.querySelector('[data-notifs]');
  bell.addEventListener('click', async () => { panel.hidden = !panel.hidden; if (!panel.hidden) await loadNotifications(panel); });
  document.addEventListener('click', (e) => { if (!e.target.closest('[data-notifs]') && !e.target.closest('[data-bell]')) panel.hidden = true; });
  panel.addEventListener('click', async (e) => {
    const all = e.target.closest('[data-readall]');
    if (all) { await api.post('/notifications/read-all'); await loadNotifications(panel); return poll(); }
    const n = e.target.closest('[data-notif]');
    if (n) { await api.post(`/notifications/${n.dataset.notif}/read`); panel.hidden = true; if (n.dataset.link) location.hash = n.dataset.link; poll(); }
  });
  mountChat(app);
  clearInterval(pollTimer);
  poll();
  pollTimer = setInterval(poll, 20000);
  shellFor = u.id;
}

async function poll() {
  if (!store.token) return;
  try {
    const r = await api.get('/notifications', { unread: true });
    const badge = document.querySelector('[data-unread]');
    if (badge) { badge.hidden = !r.unread; badge.textContent = r.unread; }
  } catch { /* offline: keep the last count */ }
}

async function loadNotifications(panel) {
  try {
    const r = await api.get('/notifications');
    mount(panel, html`<div class="flex items-center justify-between border-b border-slate-100 px-4 py-2"><p class="text-sm font-semibold">Notifications</p>
      <button data-readall class="text-xs text-brand-700 hover:underline">Mark all read</button></div>
      <ul class="max-h-96 divide-y divide-slate-100 overflow-y-auto scroll-thin">${r.items.length ? r.items.map((n) => html`<li><button data-notif="${n.id}" data-link="${n.link || ''}" class="block w-full px-4 py-2.5 text-left hover:bg-slate-50 ${n.read ? 'opacity-60' : ''}">
        <p class="text-sm ${n.read ? '' : 'font-medium'}">${n.read ? '' : '● '}${n.message}</p><p class="text-xs text-slate-400">${ago(n.ts)}</p></button></li>`) : html`<li class="px-4 py-6 text-center text-sm text-slate-500">No notification</li>`}</ul>`);
  } catch (e) { mount(panel, errorBox(e, false)); }
}

async function render() {
  const hash = location.hash || '';
  if (!store.token) {
    shellFor = null;
    clearInterval(pollTimer);
    if (!hash.startsWith('#/login')) { location.hash = '#/login'; return; }
    const mod = await import('./views/login.js');
    return mod.render(document.getElementById('app'));
  }
  const role = store.user.role;
  if (hash === '' || hash === '#/' || hash.startsWith('#/login')) { location.hash = `#/${role}`; return; }
  if (shellFor !== store.user.id) renderShell();
  const el = document.getElementById('view');
  document.querySelectorAll('[data-nav] a').forEach((a) => {
    const active = hash === a.getAttribute('href') || (hash.startsWith(a.getAttribute('href') + '/') && a.getAttribute('href') !== `#/${role}`);
    a.className = `whitespace-nowrap rounded-md px-3 py-1.5 ${active || hash === a.getAttribute('href') ? 'bg-brand-50 font-medium text-brand-700' : 'text-slate-600 hover:bg-slate-100'}`;
  });
  const m = match(hash, role);
  if (!m) { mount(el, html`<div class="py-16 text-center"><p class="text-lg font-semibold">Page not available for your role</p><a class="mt-2 inline-block text-brand-700 underline" href="#/${role}">Back to my space</a></div>`); return; }
  try {
    const mod = await m.loader();
    await mod.render(el, m.params);
  } catch (e) {
    mount(el, errorBox(e, false));
  }
  window.scrollTo(0, 0);
}

window.addEventListener('hashchange', render);
window.addEventListener('doxa:refresh', () => { if (store.token) render(); });
store.subscribe(() => { if (!store.token) render(); });
render();
