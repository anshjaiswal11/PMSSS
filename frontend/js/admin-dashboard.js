/* Admin Dashboard JS with Chart.js analytics */

document.addEventListener('DOMContentLoaded', async () => {
  if (!Auth.requireAuth('admin')) return;
  initSidebar();
  await Promise.all([loadStats(), loadRecentApplications()]);
});

async function loadStats() {
  try {
    const res = await api.dashboard.admin();
    const d = res.data;
    renderStatCards(d);
    renderCharts(d);
  } catch (err) {
    Toast.error('Failed to load stats: ' + err.message);
  }
}

function renderStatCards(d) {
  const apps = d.applications || {};
  setEl('statTotal',     apps.total || 0);
  setEl('statSubmitted', apps.submitted || 0);
  setEl('statApproved',  apps.approved || 0);
  setEl('statDisbursed', apps.disbursed || 0);
  setEl('statStudents',  d.students || 0);
  setEl('statDocuments', d.documents || 0);
  setEl('statDisbAmount', fmt.currency(d.disbursement?.total_amount || 0));
  setEl('statCvPassed',   d.cv_stats?.passed || 0);
}

function renderCharts(d) {
  const apps = d.applications || {};

  // Status Doughnut
  const statusCtx = document.getElementById('statusChart')?.getContext('2d');
  if (statusCtx) {
    new Chart(statusCtx, {
      type: 'doughnut',
      data: {
        labels: ['Draft', 'Submitted', 'Under Review', 'Approved', 'Rejected', 'Disbursed'],
        datasets: [{
          data: [apps.draft||0, apps.submitted||0, apps.under_review||0, apps.approved||0, apps.rejected||0, apps.disbursed||0],
          backgroundColor: ['#475569','#06b6d4','#f59e0b','#10b981','#ef4444','#7c3aed'],
          borderWidth: 0,
          hoverOffset: 8,
        }],
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        plugins: {
          legend: { position: 'bottom', labels: { color: '#94a3b8', font: { size: 11 }, padding: 16 } },
        },
        cutout: '65%',
      },
    });
  }

  // Monthly Applications Line Chart
  const monthlyCtx = document.getElementById('monthlyChart')?.getContext('2d');
  if (monthlyCtx && d.monthly_applications?.length) {
    const months = d.monthly_applications.map(m => m.month);
    const counts = d.monthly_applications.map(m => m.count);
    new Chart(monthlyCtx, {
      type: 'line',
      data: {
        labels: months,
        datasets: [{
          label: 'Applications',
          data: counts,
          borderColor: '#3b82f6',
          backgroundColor: 'rgba(59,130,246,0.1)',
          fill: true,
          tension: 0.4,
          pointBackgroundColor: '#3b82f6',
          pointRadius: 5,
        }],
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          x: { ticks: { color: '#64748b' }, grid: { color: 'rgba(255,255,255,0.04)' } },
          y: { ticks: { color: '#64748b' }, grid: { color: 'rgba(255,255,255,0.04)' }, beginAtZero: true },
        },
      },
    });
  }

  // Category Bar Chart
  const catCtx = document.getElementById('categoryChart')?.getContext('2d');
  if (catCtx && d.by_category) {
    const cats = Object.keys(d.by_category);
    const vals = Object.values(d.by_category);
    new Chart(catCtx, {
      type: 'bar',
      data: {
        labels: cats.map(c => c.toUpperCase()),
        datasets: [{
          label: 'Applications',
          data: vals,
          backgroundColor: ['#3b82f6','#10b981','#f59e0b','#7c3aed','#06b6d4'],
          borderRadius: 8,
        }],
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          x: { ticks: { color: '#64748b' }, grid: { display: false } },
          y: { ticks: { color: '#64748b' }, grid: { color: 'rgba(255,255,255,0.04)' }, beginAtZero: true },
        },
      },
    });
  }

  // CV Stats
  const cvCtx = document.getElementById('cvChart')?.getContext('2d');
  if (cvCtx) {
    const cv = d.cv_stats || {};
    new Chart(cvCtx, {
      type: 'doughnut',
      data: {
        labels: ['Passed', 'Failed', 'Manual Review', 'Pending'],
        datasets: [{
          data: [cv.passed||0, cv.failed||0, cv.manual_review||0, cv.pending||0],
          backgroundColor: ['#10b981','#ef4444','#f59e0b','#475569'],
          borderWidth: 0,
        }],
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        plugins: { legend: { position: 'bottom', labels: { color: '#94a3b8', font:{size:11}, padding:12 } } },
        cutout: '60%',
      },
    });
  }

  // Top States
  const stateContainer = document.getElementById('stateList');
  if (stateContainer && d.by_state) {
    const maxCount = Math.max(...d.by_state.map(s => s.count), 1);
    stateContainer.innerHTML = d.by_state.slice(0, 8).map(s => `
      <div style="margin-bottom:14px">
        <div style="display:flex;justify-content:space-between;font-size:0.8rem;margin-bottom:4px">
          <span style="color:var(--text-secondary)">${s.state}</span>
          <span style="color:var(--text-primary);font-weight:600">${s.count}</span>
        </div>
        <div class="progress-bar">
          <div class="progress-bar-fill" style="width:${(s.count/maxCount*100).toFixed(1)}%"></div>
        </div>
      </div>`).join('');
  }
}

async function loadRecentApplications() {
  try {
    const res = await api.admin.listApps({ limit: 10 });
    const apps = res.data || [];
    renderApplicationsTable(apps);
  } catch (err) {
    Toast.error('Failed to load applications: ' + err.message);
  }
}

function renderApplicationsTable(apps) {
  const tbody = document.getElementById('appTableBody');
  if (!tbody) return;

  if (!apps.length) {
    tbody.innerHTML = `<tr><td colspan="7" class="text-center" style="padding:40px;color:var(--text-muted)">No applications found</td></tr>`;
    return;
  }

  tbody.innerHTML = apps.map(a => `
    <tr>
      <td>
        <div style="font-weight:600;color:var(--text-primary)">${a.student_name || '—'}</div>
        <div style="font-size:0.72rem;color:var(--text-muted)">${a.student_email || ''}</div>
      </td>
      <td>${a.personal_info?.state || '—'}</td>
      <td>${(a.personal_info?.category || '—').toUpperCase()}</td>
      <td>${a.academic_info?.percentage ? a.academic_info.percentage + '%' : '—'}</td>
      <td>
        <div style="display:flex;align-items:center;gap:6px">
          <span style="font-size:0.75rem;color:var(--text-muted)">${a.cv_passed_count||0}/${a.documents_count||0} ✓</span>
        </div>
      </td>
      <td>${fmt.status(a.status)}</td>
      <td>
        <a href="applications.html?id=${a.id}" class="btn btn-sm btn-ghost">View →</a>
      </td>
    </tr>`).join('');
}

function setEl(id, val) {
  const el = document.getElementById(id);
  if (el) el.textContent = val;
}

window.loadStats = loadStats;
window.loadRecentApplications = loadRecentApplications;
