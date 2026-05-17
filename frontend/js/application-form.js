/* Multi-Step Application Form JS */

const STEPS = ['personal', 'academic', 'family', 'bank', 'review'];
let currentStep = 0;
let applicationId = null;
let formData = {};

document.addEventListener('DOMContentLoaded', () => {
  if (!Auth.requireAuth('student')) return;
  initSidebar();
  checkExistingApplication();
  initStepButtons();
});

async function checkExistingApplication() {
  try {
    const res = await api.applications.list();
    const apps = res.data || [];
    const active = apps.find(a => a.status !== 'rejected');
    if (active) {
      applicationId = active.id;
      // Pre-fill form from existing data
      if (active.personal_info) formData.personal_info = active.personal_info;
      if (active.academic_info) formData.academic_info = active.academic_info;
      if (active.family_info)   formData.family_info   = active.family_info;
      if (active.bank_info)     formData.bank_info      = active.bank_info;

      if (active.status !== 'draft') {
        showSubmittedState(active);
        return;
      }
      prefillForms();
      showStep(0);
    } else {
      showStep(0);
    }
  } catch (err) {
    showStep(0);
  }
}

function prefillForms() {
  const fill = (prefix, data) => {
    if (!data) return;
    Object.entries(data).forEach(([key, val]) => {
      const el = document.getElementById(`${prefix}_${key}`) || document.querySelector(`[name="${prefix}_${key}"]`);
      if (el) el.value = val || '';
    });
  };
  fill('pi', formData.personal_info);
  fill('ai', formData.academic_info);
  fill('fi', formData.family_info);
  fill('bi', formData.bank_info);
}

function showStep(idx) {
  currentStep = idx;
  STEPS.forEach((s, i) => {
    const el = document.getElementById(`step-${s}`);
    if (el) el.style.display = i === idx ? 'block' : 'none';
  });
  updateStepUI();
  updateNavButtons();
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

function updateStepUI() {
  document.querySelectorAll('.step-item').forEach((el, i) => {
    el.classList.remove('active', 'done');
    if (i < currentStep) el.classList.add('done');
    else if (i === currentStep) el.classList.add('active');
  });
  const pct = Math.round((currentStep / (STEPS.length - 1)) * 100);
  const bar = document.getElementById('formProgress');
  if (bar) bar.style.width = `${pct}%`;
}

function updateNavButtons() {
  const prev = document.getElementById('prevBtn');
  const next = document.getElementById('nextBtn');
  const submit = document.getElementById('submitBtn');
  if (prev) prev.style.display = currentStep === 0 ? 'none' : 'flex';
  if (next) next.style.display = currentStep === STEPS.length - 1 ? 'none' : 'flex';
  if (submit) submit.style.display = currentStep === STEPS.length - 1 ? 'flex' : 'none';
  if (currentStep === STEPS.length - 1) buildReview();
}

function initStepButtons() {
  document.getElementById('prevBtn')?.addEventListener('click', () => {
    if (currentStep > 0) showStep(currentStep - 1);
  });
  document.getElementById('nextBtn')?.addEventListener('click', () => nextStep());
  document.getElementById('submitBtn')?.addEventListener('click', () => finalSubmit());
}

function collectStep(step) {
  const data = {};
  const container = document.getElementById(`step-${STEPS[step]}`);
  if (!container) return data;
  container.querySelectorAll('input, select, textarea').forEach(el => {
    if (el.name || el.id) {
      const key = (el.name || el.id).replace(/^(pi|ai|fi|bi)_/, '');
      data[key] = el.value.trim();
    }
  });
  return data;
}

function validateStep(step) {
  const container = document.getElementById(`step-${STEPS[step]}`);
  if (!container) return true;
  let valid = true;
  container.querySelectorAll('[required]').forEach(el => {
    if (!el.value.trim()) {
      el.style.borderColor = 'var(--color-danger)';
      valid = false;
    } else {
      el.style.borderColor = '';
    }
  });
  if (!valid) Toast.warning('Please fill in all required fields.');
  return valid;
}

function nextStep() {
  if (!validateStep(currentStep)) return;
  const step = STEPS[currentStep];
  const data = collectStep(currentStep);
  const keys = ['personal_info', 'academic_info', 'family_info', 'bank_info'];
  formData[keys[currentStep]] = data;
  showStep(currentStep + 1);
}

function buildReview() {
  const container = document.getElementById('reviewContent');
  if (!container || !formData.personal_info) return;

  const pi = formData.personal_info || {};
  const ai = formData.academic_info || {};
  const fi = formData.family_info   || {};
  const bi = formData.bank_info     || {};

  container.innerHTML = `
    <div class="grid-2 gap-6">
      <div>
        <div class="form-section-title">👤 Personal Information</div>
        ${reviewRow('Name', pi.full_name)}
        ${reviewRow('DOB', pi.dob)}
        ${reviewRow('Gender', pi.gender)}
        ${reviewRow('Category', pi.category?.toUpperCase())}
        ${reviewRow('Phone', pi.phone)}
        ${reviewRow('Aadhaar', pi.aadhaar_number)}
        ${reviewRow('State', pi.state)}
        ${reviewRow('Pincode', pi.pincode)}
      </div>
      <div>
        <div class="form-section-title">🎓 Academic Details</div>
        ${reviewRow('School', ai.school_name)}
        ${reviewRow('Board', ai.board)}
        ${reviewRow('Year', ai.passing_year)}
        ${reviewRow('Percentage', ai.percentage + '%')}
        <div class="form-section-title" style="margin-top:20px">👨‍👩‍👦 Family Info</div>
        ${reviewRow('Father', fi.father_name)}
        ${reviewRow('Annual Income', fi.annual_income ? fmt.currency(fi.annual_income) : '')}
        <div class="form-section-title" style="margin-top:20px">🏦 Bank Details</div>
        ${reviewRow('Account No.', bi.account_number)}
        ${reviewRow('IFSC', bi.ifsc_code)}
        ${reviewRow('Bank', bi.bank_name)}
      </div>
    </div>`;
}

function reviewRow(label, value) {
  return `<div style="display:flex;justify-content:space-between;padding:8px 0;border-bottom:1px solid var(--color-border);font-size:0.85rem">
    <span style="color:var(--text-muted)">${label}</span>
    <span style="color:var(--text-primary);font-weight:500">${value || '—'}</span>
  </div>`;
}

async function finalSubmit() {
  if (!validateAllSteps()) return;

  // Build final payload
  const pi = formData.personal_info || {};
  const ai = formData.academic_info || {};
  const fi = formData.family_info   || {};
  const bi = formData.bank_info     || {};

  const payload = {
    personal_info: {
      full_name: pi.full_name, dob: pi.dob, gender: pi.gender,
      category: pi.category, phone: pi.phone, address: pi.address,
      city: pi.city, state: pi.state, pincode: pi.pincode,
      aadhaar_number: pi.aadhaar_number,
    },
    academic_info: {
      school_name: ai.school_name, board: ai.board,
      passing_year: parseInt(ai.passing_year) || 2024,
      percentage: parseFloat(ai.percentage) || 0,
      stream: ai.stream,
    },
    family_info: {
      father_name: fi.father_name, mother_name: fi.mother_name,
      annual_income: parseFloat(fi.annual_income) || 0,
      occupation: fi.occupation,
      siblings_count: parseInt(fi.siblings_count) || 0,
      family_size: parseInt(fi.family_size) || 4,
    },
    bank_info: {
      account_holder: bi.account_holder, account_number: bi.account_number,
      ifsc_code: bi.ifsc_code, bank_name: bi.bank_name, branch: bi.branch,
    },
  };

  try {
    Loader.show('Saving your application...');

    if (applicationId) {
      await api.applications.update(applicationId, payload);
    } else {
      const res = await api.applications.create(payload);
      applicationId = res.data?.application_id;
    }

    Toast.success('Application saved! Redirecting to document upload...');
    setTimeout(() => {
      window.location.href = `documents.html?app_id=${applicationId}`;
    }, 1500);
  } catch (err) {
    Toast.error(err.message);
  } finally {
    Loader.hide();
  }
}

function validateAllSteps() {
  // Validate personal info at minimum
  const pi = formData.personal_info;
  if (!pi || !pi.full_name || !pi.aadhaar_number) {
    Toast.error('Please complete all required sections');
    showStep(0);
    return false;
  }
  return true;
}

function showSubmittedState(app) {
  const container = document.getElementById('formContainer');
  if (!container) return;
  container.innerHTML = `
    <div class="empty-state animate-slide-up">
      <div class="empty-state-icon">${app.status === 'disbursed' ? '💰' : '✅'}</div>
      <h3>Application ${app.status === 'draft' ? 'In Progress' : 'Already Submitted'}</h3>
      <p style="margin-bottom:24px">
        Status: ${fmt.status(app.status)}<br><br>
        ${app.remarks ? `Remarks: ${app.remarks}` : 'Your application is being processed.'}
      </p>
      <a href="dashboard.html" class="btn btn-primary">View Dashboard</a>
    </div>`;
}

window.nextStep = nextStep;
window.showStep = showStep;
