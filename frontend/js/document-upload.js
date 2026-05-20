/* Document Upload JS with drag-drop, CV status polling */

const DOC_TYPES = [
  { type: 'photo',               label: 'Passport Photo',      icon: '🖼️', accept: '.jpg,.jpeg,.png' },
  { type: 'aadhaar',             label: 'Aadhaar Card',        icon: '🪪', accept: '.jpg,.jpeg,.png,.pdf' },
  { type: 'income_certificate',  label: 'Income Certificate',  icon: '📄', accept: '.jpg,.jpeg,.png,.pdf' },
  { type: 'marksheet',           label: '10th/12th Marksheet', icon: '📝', accept: '.jpg,.jpeg,.png,.pdf' },
  { type: 'bank_passbook',       label: 'Bank Passbook',       icon: '🏦', accept: '.jpg,.jpeg,.png,.pdf' },
];

let applicationId = null;
let documents = {};
let pollTimers = {};

document.addEventListener('DOMContentLoaded', async () => {
  if (!Auth.requireAuth('student')) return;
  initSidebar();

  // Get application ID
  const params = new URLSearchParams(location.search);
  applicationId = params.get('app_id');

  if (!applicationId) {
    // Try to get from existing application
    try {
      const res = await api.applications.list();
      const active = (res.data || []).find(a => !['rejected'].includes(a.status));
      if (active) applicationId = active.id;
    } catch {}
  }

  if (!applicationId) {
    Toast.warning('No application found. Please create one first.');
    setTimeout(() => window.location.href = 'apply.html', 2000);
    return;
  }

  renderUploadCards();
  await loadDocuments();
});

function renderUploadCards() {
  const container = document.getElementById('uploadGrid');
  if (!container) return;

  container.innerHTML = DOC_TYPES.map(dt => `
    <div class="glass-card doc-upload-card animate-slide-up" id="card-${dt.type}">
      <div class="doc-upload-header">
        <span class="doc-type-icon">${dt.icon}</span>
        <div>
          <div class="doc-card-title">${dt.label}</div>
          <div id="status-${dt.type}" class="doc-card-meta">Not uploaded</div>
        </div>
        <span id="badge-${dt.type}" class="badge badge-pending">Pending</span>
      </div>

      <div id="preview-${dt.type}" class="doc-preview" style="display:none">
        <img id="img-${dt.type}" src="" alt="Preview" style="max-height:120px;border-radius:8px;object-fit:cover">
        <span id="filename-${dt.type}" style="font-size:0.75rem;color:var(--text-muted);margin-top:6px"></span>
      </div>

      <div id="zone-${dt.type}" class="upload-zone" onclick="triggerUpload('${dt.type}')">
        <div class="upload-zone-icon">☁️</div>
        <h4>Drop file here or click to upload</h4>
        <p>Accepts ${dt.accept.replace(/\./g, '').toUpperCase()} · Max 10MB</p>
      </div>

      <input type="file" id="file-${dt.type}" accept="${dt.accept}"
             style="display:none" onchange="handleFileSelect(event, '${dt.type}')">

      <div id="cv-result-${dt.type}" class="cv-mini-result" style="display:none"></div>

      <div class="doc-card-actions" style="margin-top:12px;gap:8px;display:flex">
        <button class="btn btn-sm btn-primary" onclick="triggerUpload('${dt.type}')">
          📤 Upload
        </button>
        <button id="reprocess-${dt.type}" class="btn btn-sm btn-ghost" style="display:none"
                onclick="reprocessDoc('${dt.type}')">🔄 Re-analyze</button>
      </div>
    </div>`).join('');

  // Drag and drop
  DOC_TYPES.forEach(dt => {
    const zone = document.getElementById(`zone-${dt.type}`);
    if (!zone) return;
    zone.addEventListener('dragover', e => { e.preventDefault(); zone.classList.add('dragover'); });
    zone.addEventListener('dragleave', () => zone.classList.remove('dragover'));
    zone.addEventListener('drop', e => {
      e.preventDefault();
      zone.classList.remove('dragover');
      const file = e.dataTransfer.files[0];
      if (file) uploadFile(dt.type, file);
    });
  });
}

async function loadDocuments() {
  if (!applicationId) return;
  try {
    const res = await api.documents.list(applicationId);
    const docs = res.data?.documents || [];
    docs.forEach(doc => {
      documents[doc.doc_type] = doc;
      updateCardState(doc.doc_type, doc);
      if (doc.cv_status === 'processing' || doc.cv_status === 'pending') {
        startPolling(doc.doc_type, doc.id);
      } else if (doc.cv_results) {
        showCVMiniResult(doc.doc_type, doc);
      }
    });
    updateSubmitButton(res.data?.all_uploaded);
  } catch (err) {
    Toast.error('Could not load documents: ' + err.message);
  }
}

function triggerUpload(docType) {
  document.getElementById(`file-${docType}`)?.click();
}

function handleFileSelect(event, docType) {
  const file = event.target.files[0];
  if (file) uploadFile(docType, file);
}

async function uploadFile(docType, file) {
  const maxSize = 10 * 1024 * 1024;
  if (file.size > maxSize) { Toast.error('File too large. Maximum 10MB allowed.'); return; }

  // Show preview for images
  if (file.type.startsWith('image/')) {
    const reader = new FileReader();
    reader.onload = e => {
      const img = document.getElementById(`img-${docType}`);
      const prev = document.getElementById(`preview-${docType}`);
      if (img) { img.src = e.target.result; }
      if (prev) prev.style.display = 'flex';
    };
    reader.readAsDataURL(file);
  }
  document.getElementById(`filename-${docType}`).textContent = file.name;

  const formData = new FormData();
  formData.append('application_id', applicationId);
  formData.append('doc_type', docType);
  formData.append('file', file);

  updateBadge(docType, 'processing', 'Uploading...');

  try {
    const res = await api.documents.upload(formData);
    const docId = res.data?.document_id;
    documents[docType] = { ...documents[docType], id: docId, cv_status: 'pending' };

    Toast.success(`${getLabelFor(docType)} uploaded! CV analysis started...`);
    updateBadge(docType, 'pending', 'Analyzing...');
    document.getElementById(`reprocess-${docType}`).style.display = 'block';

    // Start polling for CV results
    startPolling(docType, docId);
  } catch (err) {
    Toast.error(err.message);
    updateBadge(docType, 'failed', 'Upload failed');
  }
}

function startPolling(docType, docId) {
  if (pollTimers[docType]) clearInterval(pollTimers[docType]);
  let attempts = 0;

  pollTimers[docType] = setInterval(async () => {
    attempts++;
    if (attempts > 30) { clearInterval(pollTimers[docType]); return; }

    try {
      const res = await api.documents.get(docId);
      const doc = res.data;
      if (doc.cv_status !== 'pending' && doc.cv_status !== 'processing') {
        clearInterval(pollTimers[docType]);
        documents[docType] = doc;
        updateCardState(docType, doc);
        showCVMiniResult(docType, doc);
        Toast.info(`CV analysis complete for ${getLabelFor(docType)}`);
        await checkAllDone();
      } else {
        updateBadge(docType, 'processing', `Analyzing... (${attempts}s)`);
      }
    } catch {}
  }, 3000);
}

function updateCardState(docType, doc) {
  updateBadge(docType, doc.cv_status, getStatusLabel(doc.cv_status));
  const zone = document.getElementById(`zone-${docType}`);
  if (zone && doc.file_path) {
    zone.querySelector('h4').textContent = 'File uploaded — click to replace';
  }
  document.getElementById(`reprocess-${docType}`).style.display = 'block';
}

function updateBadge(docType, status, label) {
  const badge = document.getElementById(`badge-${docType}`);
  const statusEl = document.getElementById(`status-${docType}`);
  if (badge) { badge.className = `badge badge-${status}`; badge.textContent = label || status; }
  if (statusEl) statusEl.textContent = label || getStatusLabel(status);
}

function showCVMiniResult(docType, doc) {
  const container = document.getElementById(`cv-result-${docType}`);
  if (!container) return;

  const results = doc.cv_results || {};
  const issues = results.issues || [];
  const confidence = results.confidence || 0;
  const statusColor = { passed:'var(--color-success)', failed:'var(--color-danger)', manual_review:'var(--color-warning)' };
  const color = statusColor[doc.cv_status] || 'var(--text-muted)';

  container.style.display = 'block';
  container.innerHTML = `
    <div style="background:var(--color-surface-2);border-radius:var(--radius-md);padding:12px;margin-top:8px;border:1px solid var(--color-border)">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
        <span style="font-size:0.78rem;color:var(--text-muted);font-weight:600">CV ANALYSIS</span>
        <span style="font-size:0.78rem;font-weight:700;color:${color}">${Math.round(confidence)}% confidence</span>
      </div>
      <div class="progress-bar" style="margin-bottom:8px">
        <div class="progress-bar-fill" style="width:${confidence}%;background:${color}"></div>
      </div>
      ${issues.length ? `<div style="font-size:0.75rem;color:var(--color-warning)">
        ${issues.slice(0,3).map(i => `⚠ ${i}`).join('<br>')}
      </div>` : `<div style="font-size:0.75rem;color:var(--color-success)">✓ No issues detected</div>`}
    </div>`;
}

async function reprocessDoc(docType) {
  const doc = documents[docType];
  if (!doc?.id) { Toast.error('No document found'); return; }
  try {
    await api.documents.reprocess(doc.id);
    Toast.info('Re-analysis started...');
    updateBadge(docType, 'processing', 'Re-analyzing...');
    startPolling(docType, doc.id);
  } catch (err) {
    Toast.error(err.message);
  }
}

async function checkAllDone() {
  try {
    const res = await api.documents.list(applicationId);
    updateSubmitButton(res.data?.all_uploaded);
  } catch {}
}

function updateSubmitButton(allUploaded) {
  const btn = document.getElementById('submitAppBtn');
  if (!btn) return;
  btn.disabled = !allUploaded;
  btn.textContent = allUploaded ? '🚀 Submit Application' : '⚠ Upload All Documents First';
}

async function submitApplication() {
  if (!applicationId) return;
  if (!confirm('Submit your application for review? You cannot edit documents after submission.')) return;
  try {
    Loader.show('Submitting...');
    const res = await api.applications.submit(applicationId);
    const status = res.data?.status;
    const remarks = res.data?.remarks;
    if (status === 'approved') {
      Toast.success('Application submitted and accepted by AI verification.');
    } else if (status === 'rejected') {
      Toast.error(remarks || 'Application rejected by AI verification.');
    } else {
      Toast.info(res.message || 'Application submitted.');
    }
    setTimeout(() => window.location.href = 'status.html', 2000);
  } catch (err) {
    Toast.error(err.message);
  } finally {
    Loader.hide();
  }
}

function getLabelFor(type) { return DOC_TYPES.find(d => d.type === type)?.label || type; }
function getStatusLabel(s) { return (s || 'pending').replace(/_/g, ' '); }

window.triggerUpload = triggerUpload;
window.handleFileSelect = handleFileSelect;
window.reprocessDoc = reprocessDoc;
window.submitApplication = submitApplication;
