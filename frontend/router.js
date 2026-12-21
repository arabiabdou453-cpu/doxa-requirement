// Hash router: '#/hr/requests/12' -> { view, params: { id: '12' } }. Routes are role-scoped.
const routes = [];

export function route(pattern, role, loader) {
  const keys = [];
  const re = new RegExp('^' + pattern.replace(/:(\w+)/g, (_, k) => { keys.push(k); return '([^/]+)'; }) + '/?$');
  routes.push({ re, keys, role, loader });
}

export function match(hash, role) {
  const path = (hash || '').replace(/^#/, '').split('?')[0] || '/';
  for (const r of routes) {
    const m = path.match(r.re);
    if (m && (!r.role || r.role === role)) {
      return { loader: r.loader, params: Object.fromEntries(r.keys.map((k, i) => [k, decodeURIComponent(m[i + 1])])) };
    }
  }
  return null;
}

export function query() {
  const q = (location.hash.split('?')[1] || '');
  return Object.fromEntries(new URLSearchParams(q));
}

export const go = (hash) => { location.hash = hash; };
