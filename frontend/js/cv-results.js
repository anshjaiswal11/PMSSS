/* CV Results Viewer JS */

document.addEventListener('DOMContentLoaded', async () => {
  if (!Auth.requireAuth()) return;
  initSidebar();

  const params = new URLSearchParams(location.search);
  const appId = params.get('id');
  if (!appId) { Toast.error('No application ID'); return; }

  await loadVerificationResults(appId);
});

async function loadVerificationResults(appId) {
  try {
    Loader.show('Loading CV results...');
    const isAdmin = Auth.isAdmin();
    const res = isAdmin ? await api.admin.getApp(appId) : await api.applications.get(appId);
    const app = res.data;
    renderAppHeader(app);
    renderDocumentResults(app.documents || []);
    if (isAdmin) renderAdminActions(app);
  } catch (err) {
    Toast.error(err.message);
  } finally {
    Loader.hide();
  }
}

function renderAppHeader(app) {
  const pi = app.personal_info || {};
  setEl('applicantName', app.student_name || pi.full_name || '—');
  setEl('applicantEmail', app.student_email || '—');
  setEl('appStatus', fmt.status(app.status));
  setEl('appCategory', (pi.category || '—').toUpperCase());
  setEl('appState', pi.state || '—');
  setEl('appPercentage', app.academic_info?.percentage ? app.academic_info.percentage + '%' : '—');
  setEl('scholarshipAmount', fmt.currency(app.scholarship_amount));
  if (app.submitted_at) setEl('submittedAt', fmt.datetime(app.submitted_at));
  if (app.reviewed_at)  setEl('reviewedAt', fmt.datetime(app.reviewed_at));
  if (app.remarks) {
    const el = document.getElementById('remarksSection');
    if (el) { el.style.display = 'block'; setEl('remarks', app.remarks); }
  }
}

function renderDocumentResults(docs) {
  const container = document.getElementById('cvResultsGrid');
  if (!container) return;

  if (!docs.length) {
    container.innerHTML = `<div class="empty-state"><div class="empty-state-icon">📂</div><h3>No documents uploaded</h3></div>`;
    return;
  }

  const icons = { photo:'🖼️', aadhaar:'🪪', income_certificate:'📄', marksheet:'📝', bank_passbook:'🏦' };

  container.innerHTML = docs.map(doc => {
    const cv = doc.cv_results || {};
    const issues = cv.issues || [];
    const checks = cv.checks || {};
    const confidence = cv.confidence || 0;
    const statusColor = {
      passed: 'var(--color-success)',
      failed: 'var(--color-danger)',
      manual_review: 'var(--color-warning)',
      pending: 'var(--text-muted)',
    }[doc.cv_status] || 'var(--text-muted)';

    return `
      <div class="glass-card animate-slide-up" style="padding:24px">
        <div style="display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:20px">
          <div style="display:flex;align-items:center;gap:12px">
            <div style="font-size:2rem">${icons[doc.doc_type] || '📎'}</div>
            <div>
              <div style="font-weight:700;color:var(--text-primary)">${doc.doc_label || doc.doc_type}</div>
              <div style="font-size:0.75rem;color:var(--text-muted)">${doc.original_filename || ''}</div>
            </div>
          </div>
          <span class="badge badge-${doc.cv_status}">${(doc.cv_status||'pending').replace(/_/g,' ')}</span>
        </div>

        <!-- Confidence Meter -->
        <div style="margin-bottom:20px">
          <div style="display:flex;justify-content:space-between;margin-bottom:6px">
            <span style="font-size:0.78rem;color:var(--text-muted)">Confidence Score</span>
            <span style="font-size:1.1rem;font-weight:800;color:${statusColor}">${Math.round(confidence)}%</span>
          </div>
          <div class="progress-bar">
            <div class="progress-bar-fill" style="width:${confidence}%;background:${statusColor}"></div>
          </div>
        </div>

        <!-- Check Results Grid -->
        <div class="cv-checks-grid">
          ${renderCheckCard('🔍 OCR Extraction', checks.ocr, doc.doc_type)}
          ${renderCheckCard('📐 Alignment', checks.alignment)}
          ${renderCheckCard('🛡️ Tamper Detection', checks.tamper)}
          ${renderCheckCard('✅ Validation', checks.validation)}
          ${doc.doc_type === 'photo' ? renderCheckCard('👤 Face Detection', checks.face) : ''}
          ${checks.face_match ? renderCheckCard('🤝 Face Match', checks.face_match) : ''}
        </div>

        <!-- Issues -->
        ${issues.length ? `
          <div style="margin-top:16px;padding:12px;background:var(--color-warning-bg);border:1px solid rgba(245,158,11,0.3);border-radius:var(--radius-md)">
            <div style="font-size:0.78rem;font-weight:700;color:var(--color-warning);margin-bottom:8px">⚠ Issues Found</div>
            ${issues.map(i => `<div style="font-size:0.78rem;color:#fcd34d;margin-bottom:4px">• ${i}</div>`).join('')}
          </div>` : `
          <div style="margin-top:16px;padding:10px 12px;background:var(--color-success-bg);border:1px solid rgba(16,185,129,0.3);border-radius:var(--radius-md);font-size:0.78rem;color:var(--color-success)">
            ✓ All checks passed — no issues detected
          </div>`}

        <!-- OCR Data -->
        ${renderOCRData(cv.ocr_data, doc.doc_type)}
      </div>`;
  }).join('');
}

function renderCheckCard(title, check, docType) {
  if (!check) return '';

  let status = '—';
  let color = 'var(--text-muted)';
  let detail = '';

  if (check.passed !== undefined) {
    status = check.passed ? '✓ Pass' : '✗ Fail';
    color = check.passed ? 'var(--color-success)' : 'var(--color-danger)';
    if (!check.passed && check.issues) {
      detail = check.issues.slice(0,2).join('; ');
    }
  } else if (check.score !== undefined) {
    const s = Math.round(check.score);
    status = `${s}%`;
    color = s >= 75 ? 'var(--color-success)' : s >= 50 ? 'var(--color-warning)' : 'var(--color-danger)';
  } else if (check.extraction_score !== undefined) {
    const s = Math.round(check.extraction_score);
    status = `${s}%`;
    color = s >= 70 ? 'var(--color-success)' : s >= 40 ? 'var(--color-warning)' : 'var(--color-danger)';
    detail = `${(check.fields_extracted || []).length} fields extracted`;
  } else if (check.face_count !== undefined) {
    status = check.face_count > 0 ? `${check.face_count} face(s)` : 'Not detected';
    color = check.face_count === 1 ? 'var(--color-success)' : check.face_count === 0 ? 'var(--color-danger)' : 'var(--color-warning)';
  } else if (check.is_suspicious !== undefined) {
    status = check.is_suspicious ? '⚠ Suspicious' : '✓ Clean';
    color = check.is_suspicious ? 'var(--color-danger)' : 'var(--color-success)';
  } else if (check.compared !== undefined) {
    status = check.similarity_score !== undefined ? `${Math.round(check.similarity_score)}%` : (check.compared ? '—' : 'N/A');
    color = (check.similarity_score || 0) >= 50 ? 'var(--color-success)' : 'var(--color-warning)';
    detail = check.likely_same_person ? 'Likely same person' : 'May not match';
  }

  return `
    <div class="cv-check-item">
      <div class="cv-check-header">
        <span class="cv-check-title">${title}</span>
        <span style="font-size:0.9rem;font-weight:700;color:${color}">${status}</span>
      </div>
      ${detail ? `<div style="font-size:0.73rem;color:var(--text-muted);margin-top:4px">${detail}</div>` : ''}
    </div>`;
}

function renderOCRData(ocr, docType) {
  if (!ocr || docType === 'photo') return '';
  const fields = ['aadhaar_number','name','dob','gender','annual_income','issue_date','percentage','year','board','account_number','ifsc_code','bank_name'];
  const found = fields.filter(f => ocr[f]);
  if (!found.length) return '';

  return `
    <div style="margin-top:16px">
      <div style="font-size:0.78rem;font-weight:700;color:var(--text-secondary);margin-bottom:10px;text-transform:uppercase;letter-spacing:0.06em">📋 Extracted Data</div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px">
        ${found.map(f => `
          <div style="background:var(--color-surface-2);padding:8px 12px;border-radius:var(--radius-sm);border:1px solid var(--color-border)">
            <div style="font-size:0.68rem;color:var(--text-muted);text-transform:uppercase">${f.replace(/_/g,' ')}</div>
            <div style="font-size:0.82rem;color:var(--text-primary);font-weight:600;margin-top:2px">${ocr[f]}</div>
          </div>`).join('')}
      </div>
    </div>`;
}

function renderAdminActions(app) {
  const container = document.getElementById('adminActions');
  if (!container) return;
  container.style.display = 'block';

  const canReview   = ['submitted','under_review'].includes(app.status);
  const canDisburse = app.status === 'approved';

  container.innerHTML = `
    <div class="glass-card" style="padding:24px">
      <h4 style="margin-bottom:20px">⚙️ Admin Actions</h4>
      <div style="display:flex;flex-wrap:wrap;gap:12px">
        ${canReview ? `
          <button class="btn btn-success" onclick="approveApp('${app.id}')">✅ Approve</button>
          <button class="btn btn-danger" onclick="rejectApp('${app.id}')">❌ Reject</button>
          ${app.status === 'submitted' ? `<button class="btn btn-warning" onclick="setUnderReview('${app.id}')">🔍 Mark Under Review</button>` : ''}
        ` : ''}
        ${canDisburse ? `<button class="btn btn-primary btn-lg" onclick="disburseApp('${app.id}')">💰 Disburse Scholarship</button>` : ''}
        ${!canReview && !canDisburse ? `<p style="color:var(--text-muted);font-size:0.875rem">No actions available for status: ${app.status}</p>` : ''}
      </div>
    </div>`;
}

async function approveApp(id) {
  const remarks = prompt('Add remarks (optional):') || 'Application approved after document verification.';
  try {
    Loader.show('Approving...');
    await api.admin.review(id, { status: 'approved', remarks });
    Toast.success('Application approved!');
    setTimeout(() => location.reload(), 1500);
  } catch (err) { Toast.error(err.message); }
  finally { Loader.hide(); }
}

async function rejectApp(id) {
  const remarks = prompt('Reason for rejection (required):');
  if (!remarks) return;
  try {
    Loader.show('Rejecting...');
    await api.admin.review(id, { status: 'rejected', remarks });
    Toast.success('Application rejected');
    setTimeout(() => location.reload(), 1500);
  } catch (err) { Toast.error(err.message); }
  finally { Loader.hide(); }
}

async function setUnderReview(id) {
  try {
    Loader.show('Updating...');
    await api.admin.setStatus(id, 'under_review');
    Toast.success('Marked as under review');
    setTimeout(() => location.reload(), 1200);
  } catch (err) { Toast.error(err.message); }
  finally { Loader.hide(); }
}

async function disburseApp(id) {
  if (!confirm('Disburse scholarship to this applicant? This action cannot be undone.')) return;
  try {
    Loader.show('Processing disbursement...');
    const res = await api.admin.disburse(id);
    Toast.success(`Scholarship disbursed! Ref: ${res.data?.transaction_ref}`);
    setTimeout(() => location.reload(), 2000);
  } catch (err) { Toast.error(err.message); }
  finally { Loader.hide(); }
}

function setEl(id, html) {
  const el = document.getElementById(id);
  if (el) el.innerHTML = html;
}

window.approveApp  = approveApp;
window.rejectApp   = rejectApp;
window.setUnderReview = setUnderReview;
window.disburseApp = disburseApp;
