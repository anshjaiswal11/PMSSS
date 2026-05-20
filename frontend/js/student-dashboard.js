/* Student Dashboard JS */
document.addEventListener('DOMContentLoaded', async () => {
  if (!Auth.requireAuth('student')) return;
  initSidebar();
  await loadDashboard();
});

async function loadDashboard() {
  try {
    Loader.show('Loading your dashboard...');
    const res = await api.dashboard.student();
    const data = res.data;
    renderDashboard(data);
  } catch (err) {
    Toast.error(err.message);
  } finally {
    Loader.hide();
  }
}

function renderDashboard(data) {
  const user = Auth.getUser();

  // Greeting
  const greetEl = document.getElementById('greetName');
  if (greetEl) greetEl.textContent = user?.name?.split(' ')[0] || 'Student';

  if (!data.has_application) {
    showNoApplication();
    return;
  }

  const app = data.application;
  const docs = data.documents || [];
  const disb = data.disbursement;

  // Status card
  updateEl('appStatus', fmt.status(app.status));
  updateEl('appId', `#${app.id?.slice(-8).toUpperCase()}`);
  updateEl('submittedDate', app.submitted_at ? fmt.date(app.submitted_at) : 'Not submitted');
  updateEl('scholarshipAmount', app.scholarship_amount ? fmt.currency(app.scholarship_amount) : '—');

  // Progress bar
  const steps = ['draft','submitted','under_review','approved','disbursed'];
  const idx = steps.indexOf(app.status);
  const pct = Math.round(((idx + 1) / steps.length) * 100);
  const bar = document.getElementById('progressBar');
  if (bar) bar.style.width = `${pct}%`;
  const pctEl = document.getElementById('progressPct');
  if (pctEl) pctEl.textContent = `${pct}%`;

  // Documents
  renderDocSummary(docs);

  // Disbursement
  if (disb) {
    const disbSec = document.getElementById('disbursementSection');
    if (disbSec) {
      disbSec.classList.remove('hidden');
      updateEl('disbAmount', fmt.currency(disb.amount));
      updateEl('disbDate', fmt.date(disb.disbursed_at));
      updateEl('disbRef', disb.transaction_ref || '—');
    }
  }

  // Alerts
  renderAlerts(app, data.all_docs_uploaded);
}

function renderDocSummary(docs) {
  const container = document.getElementById('docSummary');
  if (!container) return;

  const icons = { photo:'🖼️', aadhaar:'🪪', income_certificate:'📄', marksheet:'📝', bank_passbook:'🏦' };
  const statusColors = {
    passed: 'var(--color-success)',
    failed: 'var(--color-danger)',
    processing: 'var(--color-warning)',
    pending: 'var(--text-muted)',
    manual_review: 'var(--color-warning)',
  };

  container.innerHTML = docs.map(d => {
    const color = statusColors[d.cv_status] || 'var(--text-muted)';
    const icon = d.uploaded ? icons[d.doc_type] || '📎' : '➕';
    const statusText = d.cv_status ? d.cv_status.replace(/_/g,' ') : 'Not uploaded';
    return `
      <div class="doc-card glass-card animate-slide-up" style="cursor:${d.uploaded?'pointer':'default'}"
           onclick="${d.document_id ? `viewDocument('${d.document_id}')` : 'window.location.href=\"documents.html\"'}">
        <div class="doc-card-icon" style="background:rgba(37,99,235,0.1);">${icon}</div>
        <div class="doc-card-info">
          <div class="doc-card-title">${d.label}</div>
          <div class="doc-card-meta" style="color:${color}">
            ${d.uploaded ? '✓ Uploaded · ' + statusText : '⚠ Not uploaded yet'}
          </div>
        </div>
        ${d.uploaded
          ? `<span class="badge badge-${d.cv_status || 'pending'}">${statusText}</span>`
          : `<a href="documents.html" class="btn btn-sm btn-primary">Upload</a>`}
      </div>`;
  }).join('');
}

function renderAlerts(app, allDocsUploaded) {
  const container = document.getElementById('alertsSection');
  if (!container) return;

  const alerts = [];

  if (app.status === 'draft') {
    if (!allDocsUploaded) {
      alerts.push({ type: 'warning', msg: '⚠️ Upload all required documents to submit your application.' });
    } else {
      alerts.push({ type: 'info', msg: '📋 All documents uploaded! You can now submit your application.' });
    }
  }

  if (app.status === 'rejected' && app.remarks) {
    alerts.push({ type: 'danger', msg: `❌ Application rejected: ${app.remarks}` });
  }

  if (app.status === 'approved') {
    alerts.push({ type: 'success', msg: '🎉 Congratulations! Your application is approved. Disbursement pending.' });
  }

  if (app.status === 'disbursed') {
    alerts.push({ type: 'success', msg: '💰 Scholarship has been disbursed to your bank account!' });
  }

  container.innerHTML = alerts.map(a =>
    `<div class="alert alert-${a.type}" style="margin-bottom:12px">${a.msg}</div>`
  ).join('');
}

function showNoApplication() {
  const container = document.getElementById('mainContent');
  if (!container) return;
  container.innerHTML = `
    <div class="empty-state animate-slide-up">
      <div class="empty-state-icon">📝</div>
      <h3>No Application Yet</h3>
      <p style="margin-bottom:24px">Start your PMSSS scholarship journey by creating your application.</p>
      <a href="apply.html" class="btn btn-primary btn-lg">🚀 Start Application</a>
    </div>`;
}

function updateEl(id, html) {
  const el = document.getElementById(id);
  if (el) el.innerHTML = html;
}

async function viewDocument(docId) {
  window.location.href = `documents.html?highlight=${docId}`;
}

async function submitApplication() {
  try {
    const res = await api.dashboard.student();
    const app = res.data?.application;
    if (!app) return Toast.error('No application found');

    if (!confirm('Are you sure you want to submit your application? You cannot edit it after submission.')) return;

    Loader.show('Submitting application...');
    const submitRes = await api.applications.submit(app.id);
    if (submitRes.data?.status === 'approved') {
      Toast.success('Application submitted and accepted by AI verification.');
    } else if (submitRes.data?.status === 'rejected') {
      Toast.error(submitRes.data?.remarks || 'Application rejected by AI verification.');
    } else {
      Toast.success('Application submitted successfully!');
    }
    setTimeout(() => location.reload(), 1500);
  } catch (err) {
    Toast.error(err.message);
  } finally {
    Loader.hide();
  }
}

window.submitApplication = submitApplication;
window.viewDocument = viewDocument;
