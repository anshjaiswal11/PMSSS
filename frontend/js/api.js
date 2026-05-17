/* ============================================================
   API Client — Centralized fetch wrapper for PMSSS backend
   ============================================================ */

const API_BASE = 'http://localhost:8000/api';

const api = {
  _getHeaders(isFormData = false) {
    const token = localStorage.getItem('pmsss_token');
    const headers = {};
    if (token) headers['Authorization'] = `Bearer ${token}`;
    if (!isFormData) headers['Content-Type'] = 'application/json';
    return headers;
  },

  async _request(method, path, body = null, isFormData = false) {
    const opts = {
      method,
      headers: this._getHeaders(isFormData),
    };
    if (body) opts.body = isFormData ? body : JSON.stringify(body);

    try {
      const res = await fetch(`${API_BASE}${path}`, opts);
      const data = await res.json();
      if (!res.ok) {
        const msg = data.detail || data.message || `HTTP ${res.status}`;
        throw new Error(typeof msg === 'object' ? JSON.stringify(msg) : msg);
      }
      return data;
    } catch (err) {
      if (err.message.includes('Failed to fetch')) {
        throw new Error('Cannot connect to server. Please ensure the backend is running.');
      }
      throw err;
    }
  },

  get:    (path)         => api._request('GET',    path),
  post:   (path, body)   => api._request('POST',   path, body),
  put:    (path, body)   => api._request('PUT',    path, body),
  delete: (path)         => api._request('DELETE', path),
  upload: (path, formData) => api._request('POST', path, formData, true),

  // ── Auth ──────────────────────────────────────────────────
  auth: {
    login:    (email, password) => api.post('/auth/login', { email, password }),
    register: (data)            => api.post('/auth/register', data),
    me:       ()                => api.get('/auth/me'),
  },

  // ── Applications ──────────────────────────────────────────
  applications: {
    create: (data)   => api.post('/applications/', data),
    list:   ()       => api.get('/applications/my'),
    get:    (id)     => api.get(`/applications/${id}`),
    update: (id, d)  => api.put(`/applications/${id}`, d),
    submit: (id)     => api.post(`/applications/${id}/submit`, {}),
  },

  // ── Documents ─────────────────────────────────────────────
  documents: {
    upload: (formData)     => api.upload('/documents/upload', formData),
    list:   (appId)        => api.get(`/documents/application/${appId}`),
    get:    (docId)        => api.get(`/documents/${docId}`),
    reprocess: (docId)     => api.post(`/documents/${docId}/reprocess`, {}),
  },

  // ── Dashboard ─────────────────────────────────────────────
  dashboard: {
    admin:   () => api.get('/dashboard/admin/stats'),
    student: () => api.get('/dashboard/student/stats'),
  },

  // ── Admin ─────────────────────────────────────────────────
  admin: {
    listApps:    (params = {}) => {
      const qs = new URLSearchParams(params).toString();
      return api.get(`/admin/applications${qs ? '?' + qs : ''}`);
    },
    getApp:      (id)    => api.get(`/admin/applications/${id}`),
    review:      (id, d) => api.put(`/admin/applications/${id}/review`, d),
    disburse:    (id)    => api.post(`/admin/applications/${id}/disburse`, {}),
    setStatus:   (id, s) => api.put(`/admin/applications/${id}/status?new_status=${s}`, {}),
    disbursements: (p)   => api.get(`/admin/disbursements?page=${p || 1}`),
    auditLogs:   ()      => api.get('/admin/audit-logs'),
    users:       (p)     => api.get(`/admin/users?page=${p || 1}`),
  },
};

window.api = api;
