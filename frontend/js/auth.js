/* ============================================================
   Auth — State management, guards, toast notifications
   ============================================================ */

const Auth = {
  TOKEN_KEY:  'pmsss_token',
  USER_KEY:   'pmsss_user',

  getToken() { return localStorage.getItem(this.TOKEN_KEY); },
  getUser()  {
    try { return JSON.parse(localStorage.getItem(this.USER_KEY)); }
    catch { return null; }
  },
  isLoggedIn() { return !!this.getToken() && !!this.getUser(); },
  isAdmin()    { return this.getUser()?.role === 'admin'; },
  isStudent()  { return this.getUser()?.role === 'student'; },

  save(token, user) {
    localStorage.setItem(this.TOKEN_KEY, token);
    localStorage.setItem(this.USER_KEY, JSON.stringify(user));
  },

  logout() {
    localStorage.removeItem(this.TOKEN_KEY);
    localStorage.removeItem(this.USER_KEY);
    window.location.href = '/frontend/login.html';
  },

  // Guard: redirect if not logged in
  requireAuth(role = null) {
    if (!this.isLoggedIn()) {
      window.location.href = '/frontend/login.html';
      return false;
    }
    if (role === 'admin' && !this.isAdmin()) {
      window.location.href = '/frontend/student/dashboard.html';
      return false;
    }
    if (role === 'student' && !this.isStudent()) {
      window.location.href = '/frontend/admin/dashboard.html';
      return false;
    }
    return true;
  },

  redirectIfLoggedIn() {
    if (this.isLoggedIn()) {
      window.location.href = this.isAdmin()
        ? '/frontend/admin/dashboard.html'
        : '/frontend/student/dashboard.html';
    }
  },

  fillUserUI() {
    const user = this.getUser();
    if (!user) return;
    document.querySelectorAll('[data-user-name]').forEach(el => el.textContent = user.name);
    document.querySelectorAll('[data-user-email]').forEach(el => el.textContent = user.email);
    document.querySelectorAll('[data-user-role]').forEach(el => el.textContent = user.role);
    document.querySelectorAll('[data-user-avatar]').forEach(el => {
      el.textContent = user.name?.charAt(0).toUpperCase() || '?';
    });
  },
};

/* ── Toast Notifications ───────────────────────────────────── */
const Toast = {
  container: null,

  init() {
    if (!this.container) {
      this.container = document.createElement('div');
      this.container.className = 'toast-container';
      document.body.appendChild(this.container);
    }
  },

  show(message, type = 'info', duration = 4000) {
    this.init();
    const icons = { success: '✅', error: '❌', info: 'ℹ️', warning: '⚠️' };
    const el = document.createElement('div');
    el.className = `toast toast-${type}`;
    el.innerHTML = `<span>${icons[type] || '📢'}</span><span>${message}</span>`;
    this.container.appendChild(el);
    setTimeout(() => el.remove(), duration);
  },

  success: (msg) => Toast.show(msg, 'success'),
  error:   (msg) => Toast.show(msg, 'error'),
  info:    (msg) => Toast.show(msg, 'info'),
  warning: (msg) => Toast.show(msg, 'warning'),
};

/* ── Loading Overlay ───────────────────────────────────────── */
const Loader = {
  show(text = 'Processing...') {
    let el = document.getElementById('loadingOverlay');
    if (!el) {
      el = document.createElement('div');
      el.id = 'loadingOverlay';
      el.className = 'loading-overlay';
      el.innerHTML = `<div style="text-align:center">
        <div class="spinner" style="margin:0 auto 16px"></div>
        <p style="color:var(--text-secondary);font-size:0.9rem" id="loaderText">${text}</p>
      </div>`;
      document.body.appendChild(el);
    }
    document.getElementById('loaderText').textContent = text;
    el.classList.add('active');
  },
  hide() {
    const el = document.getElementById('loadingOverlay');
    if (el) el.classList.remove('active');
  },
};

/* ── Modal Helper ──────────────────────────────────────────── */
const Modal = {
  open(id)  { document.getElementById(id)?.classList.add('active'); },
  close(id) { document.getElementById(id)?.classList.remove('active'); },
  closeAll() { document.querySelectorAll('.modal-overlay').forEach(m => m.classList.remove('active')); },
};

/* ── Format Helpers ────────────────────────────────────────── */
const fmt = {
  currency: (n) => `₹${Number(n || 0).toLocaleString('en-IN')}`,
  date: (d) => d ? new Date(d).toLocaleDateString('en-IN', { day:'2-digit', month:'short', year:'numeric' }) : '—',
  datetime: (d) => d ? new Date(d).toLocaleString('en-IN') : '—',
  status: (s) => `<span class="badge badge-${s}">${(s || '—').replace(/_/g, ' ')}</span>`,
  score: (n) => {
    const v = Math.round(n || 0);
    const cls = v >= 75 ? 'good' : v >= 50 ? 'warn' : 'bad';
    return `<span class="cv-score ${cls}">${v}%</span>`;
  },
  fileSize: (bytes) => {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024*1024) return `${(bytes/1024).toFixed(1)} KB`;
    return `${(bytes/1024/1024).toFixed(1)} MB`;
  },
};

/* ── Sidebar / Nav Helpers ─────────────────────────────────── */
function initSidebar() {
  Auth.fillUserUI();

  // Logout buttons
  document.querySelectorAll('[data-logout]').forEach(btn => {
    btn.addEventListener('click', () => Auth.logout());
  });

  // Mobile toggle
  const toggle = document.getElementById('sidebarToggle');
  const sidebar = document.querySelector('.sidebar');
  if (toggle && sidebar) {
    toggle.addEventListener('click', () => sidebar.classList.toggle('open'));
  }

  // Close sidebar on outside click (mobile)
  document.addEventListener('click', (e) => {
    const sidebar = document.querySelector('.sidebar');
    const toggle  = document.getElementById('sidebarToggle');
    if (sidebar && toggle && !sidebar.contains(e.target) && !toggle.contains(e.target)) {
      sidebar.classList.remove('open');
    }
  });

  // Active nav link
  const path = window.location.pathname;
  document.querySelectorAll('.nav-link').forEach(link => {
    if (link.getAttribute('href') && path.includes(link.getAttribute('href').split('/').pop().replace('.html',''))) {
      link.classList.add('active');
    }
  });
}

window.Auth  = Auth;
window.Toast = Toast;
window.Loader = Loader;
window.Modal = Modal;
window.fmt   = fmt;
window.initSidebar = initSidebar;
