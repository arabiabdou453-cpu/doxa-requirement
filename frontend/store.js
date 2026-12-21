// Minimal app state with subscribers. Persists the session in localStorage.
const listeners = new Set();

export const store = {
  token: localStorage.getItem('doxa_token'),
  user: JSON.parse(localStorage.getItem('doxa_user') || 'null'),
  unread: 0,
  login(token, user) {
    this.token = token; this.user = user;
    localStorage.setItem('doxa_token', token);
    localStorage.setItem('doxa_user', JSON.stringify(user));
    emit();
  },
  logout() {
    this.token = null; this.user = null;
    localStorage.removeItem('doxa_token'); localStorage.removeItem('doxa_user');
    location.hash = '#/login';
    emit();
  },
  set(patch) { Object.assign(this, patch); emit(); },
  subscribe(fn) { listeners.add(fn); return () => listeners.delete(fn); },
};

function emit() { listeners.forEach((fn) => fn(store)); }
