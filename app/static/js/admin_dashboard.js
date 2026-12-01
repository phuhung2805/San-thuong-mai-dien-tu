// Admin Security Radar & Control Center Logic
let ADMIN_TOKEN = localStorage.getItem('admin_token');
let revenueChartInstance = null;
let statusChartInstance = null;

document.addEventListener('DOMContentLoaded', async () => {
  if (!ADMIN_TOKEN) {
    window.location.href = '/admin/login';
    return;
  }
  if (window.lucide) lucide.createIcons();

  const userJson = localStorage.getItem('admin_user');
  if (userJson) {
    try {
      const u = JSON.parse(userJson);
      document.getElementById('admin-name-display').innerText = u.full_name;
    } catch(e) {}
  }

  await loadAdminData();
});

function handleAdminLogout() {
  localStorage.removeItem('admin_token');
  localStorage.removeItem('admin_user');
  document.cookie = "access_token=; path=/; expires=Thu, 01 Jan 1970 00:00:00 GMT";
  window.location.href = '/admin/login';
}

function showToast(msg, type = 'info') {
  const toast = document.getElementById('toast');
  const msgEl = document.getElementById('toast-msg');
  const iconEl = document.getElementById('toast-icon');
  if (!toast) return;

  msgEl.innerText = msg;
  if (type === 'success') iconEl.innerText = '✅';
  else if (type === 'error') iconEl.innerText = '❌';
  else iconEl.innerText = 'ℹ️';

  toast.classList.remove('-translate-y-20', 'opacity-0');
  setTimeout(() => {
    toast.classList.add('-translate-y-20', 'opacity-0');
  }, 3500);
}

function formatCurrency(val) {
  if (isNaN(val)) return '0 đ';
  return new Intl.NumberFormat('vi-VN', { style: 'currency', currency: 'VND' }).format(val);
}

// Details are stored as JSON; show them as text rather than escaped JSON.
function readableAuditDetails(details) {
  if (!details) return '';
  let text = details;
  try {
    const parsed = JSON.parse(details);
    if (parsed && typeof parsed === 'object') {
      text = Object.entries(parsed).filter(([, v]) => v !== null).map(([k, v]) => `${k}: ${v}`).join(' • ');
    }
  } catch (e) {
    // Not JSON: show it as written.
  }
  const div = document.createElement('div');
  div.textContent = text;
  return div.innerHTML;
}

async function loadAdminData() {
  try {
    const res = await fetch('/api/admin/metrics', {
      headers: { 'Authorization': `Bearer ${ADMIN_TOKEN}` }
    });
    if (!res.ok) {
      if (res.status === 401 || res.status === 403) {
        handleAdminLogout();
        return;
      }
      throw new Error("Không thể tải số liệu Admin");
    }
    const data = await res.json();
    document.getElementById('admin-gmv').innerText = formatCurrency(data.total_gmv);
    document.getElementById('admin-commission').innerText = formatCurrency(data.total_commission);
    document.getElementById('admin-dispute-count').innerText = data.open_dispute_count;
    document.getElementById('admin-safe-rate').innerText = `${data.safe_delivery_rate}%`;

    renderAdminCharts(data);
    await loadAdminDisputes();
    await loadAdminAuditLogs();
    await loadAdminFraudScores();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

function renderAdminCharts(data) {
  // 1. Revenue distribution chart
  const ctxRev = document.getElementById('revenueChart');
  if (ctxRev) {
    if (revenueChartInstance) revenueChartInstance.destroy();
    revenueChartInstance = new Chart(ctxRev, {
      type: 'bar',
      data: {
        labels: ['Tổng GMV', 'Ký Quỹ Tạm Giữ', 'Đã Giải Ngân Cho Shop', 'Hoa Hồng Sàn (5%)'],
        datasets: [{
          label: 'Giá trị (VND)',
          data: [
            data.total_gmv,
            data.total_escrow_holding,
            data.net_seller_payout,
            data.total_commission
          ],
          backgroundColor: [
            'rgba(15, 23, 42, 0.85)',
            'rgba(99, 102, 241, 0.85)',
            'rgba(16, 185, 129, 0.85)',
            'rgba(244, 63, 94, 0.85)'
          ],
          borderRadius: 8
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          y: {
            ticks: {
              callback: function(val) { return (val / 1000000) + 'M đ'; }
            }
          }
        }
      }
    });
  }

  // 2. Order status breakdown
  const ctxStatus = document.getElementById('statusChart');
  if (ctxStatus) {
    if (statusChartInstance) statusChartInstance.destroy();
    const brk = data.status_distribution || {};
    statusChartInstance = new Chart(ctxStatus, {
      type: 'doughnut',
      data: {
        labels: ['Đang Chờ / Ký Quỹ', 'Đã Đóng Gói Tem QR', 'Đang Giao Hàng', 'Giao Hoàn Tất QR', 'Bị Khiếu Nại'],
        datasets: [{
          data: [
            (brk.PENDING || 0) + (brk.PAID_ESCROW || 0),
            brk.PACKED || 0,
            brk.IN_TRANSIT || 0,
            brk.DELIVERED_VERIFIED || 0,
            brk.DISPUTED || 0
          ],
          backgroundColor: [
            '#f59e0b',
            '#6366f1',
            '#3b82f6',
            '#10b981',
            '#f43f5e'
          ]
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { position: 'bottom', labels: { boxWidth: 12, font: { size: 10 } } }
        }
      }
    });
  }
}

async function loadAdminDisputes() {
  const container = document.getElementById('admin-disputes-list');
  try {
    const res = await fetch('/api/disputes', {
      headers: { 'Authorization': `Bearer ${ADMIN_TOKEN}` }
    });
    if (!res.ok) throw new Error("Không thể tải khiếu nại");
    const disputes = await res.json();
    container.innerHTML = '';

    if (disputes.length === 0) {
      container.innerHTML = `<div class="p-6 text-center text-slate-400 bg-slate-50 rounded-xl text-xs">Hiện tại không có tranh chấp hoặc khiếu nại mở nào.</div>`;
      return;
    }

    disputes.forEach(d => {
      const card = document.createElement('div');
      card.className = "p-3.5 bg-slate-50 rounded-xl border border-slate-200 space-y-2 text-xs";
      const isResolved = !['OPEN', 'INVESTIGATING'].includes(d.status);

      card.innerHTML = `
        <div class="flex items-center justify-between">
          <div class="flex items-center gap-2">
            <span class="font-bold text-rose-700 bg-rose-100 px-2 py-0.5 rounded text-[10px]">Khiếu nại #${d.id}</span>
            <span class="font-extrabold text-slate-900">Đơn hàng #${d.order_id}</span>
            <span class="text-slate-400 text-[10px]">${new Date(d.created_at).toLocaleString('vi-VN')}</span>
          </div>
          <span class="font-bold text-[10px] ${isResolved ? 'text-slate-500 bg-slate-200' : 'text-amber-800 bg-amber-100'} px-2 py-0.5 rounded">
            ${escapeText(d.status)}
          </span>
        </div>
        <div class="text-slate-700">Lý do: <b>${escapeText(d.reason)}</b></div>
        ${d.notes ? `<div class="text-slate-500 text-[11px]">Chi tiết: <i>${escapeText(d.notes)}</i></div>` : ''}

        ${!isResolved ? `
          <div class="pt-2 border-t flex items-center justify-end gap-2">
            <button onclick="resolveDisputeAdmin(${d.id}, 'REJECT_DISPUTE')" class="px-3 py-1.5 bg-slate-200 hover:bg-slate-300 text-slate-700 rounded-lg font-bold">
              Bác Khiếu Nại
            </button>
            <button onclick="resolveDisputeAdmin(${d.id}, 'FLAG_FRAUD')" class="px-3 py-1.5 bg-amber-500 hover:bg-amber-600 text-white rounded-lg font-bold">
              Gian Lận (Hoàn Tiền + Gắn Cờ Shop)
            </button>
            <button onclick="resolveDisputeAdmin(${d.id}, 'REFUND_BUYER')" class="px-3 py-1.5 bg-rose-600 hover:bg-rose-700 text-white rounded-lg font-bold shadow">
              Chấp Nhận (Hoàn 100% Cho Khách)
            </button>
          </div>
        ` : `
          <div class="text-[11px] text-emerald-700 font-semibold pt-1">
            ✓ Đã xử lý giải quyết tranh chấp ký quỹ
          </div>
        `}
      `;
      container.appendChild(card);
    });
  } catch (err) {
    showToast(err.message, 'error');
  }
}

async function resolveDisputeAdmin(disputeId, decision) {
  const notes = prompt("Nhập biên bản kết luận xử lý tranh chấp của Admin:", "Đã xác minh bằng chứng kiện hàng và tem QR niêm phong.");
  if (notes === null) return;

  try {
    const res = await fetch(`/api/disputes/${disputeId}/resolve`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${ADMIN_TOKEN}`
      },
      body: JSON.stringify({
        action: decision,
        admin_notes: notes
      })
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || "Xử lý thất bại");
    }

    showToast("Đã phân xử khiếu nại & thực thi dòng tiền Escrow!", "success");
    await loadAdminData();
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function loadAdminAuditLogs() {
  const container = document.getElementById('admin-audit-logs');
  try {
    const res = await fetch('/api/admin/audit-logs', {
      headers: { 'Authorization': `Bearer ${ADMIN_TOKEN}` }
    });
    if (!res.ok) return;
    const logs = await res.json();
    container.innerHTML = '';

    logs.forEach(l => {
      const row = document.createElement('div');
      row.className = "p-2 bg-slate-50 border border-slate-100 rounded-lg flex items-center justify-between text-[11px]";
      row.innerHTML = `
        <div class="flex items-center gap-2">
          <span class="font-mono text-indigo-700 font-bold bg-indigo-50 px-1.5 py-0.2 rounded">${escapeText(l.event_type)}</span>
          <span class="text-slate-600 truncate max-w-[400px]">${readableAuditDetails(l.details)}</span>
        </div>
        <span class="text-slate-400 font-mono text-[10px] shrink-0">${new Date(l.created_at).toLocaleTimeString('vi-VN')}</span>
      `;
      container.appendChild(row);
    });
  } catch(e) {}
}

async function loadAdminFraudScores() {
  const container = document.getElementById('admin-fraud-list');
  try {
    const res = await fetch('/api/admin/flagged-users', {
      headers: { 'Authorization': `Bearer ${ADMIN_TOKEN}` }
    });
    if (!res.ok) return;
    const users = await res.json();
    container.innerHTML = '';

    users.forEach(u => {
      const row = document.createElement('div');
      const isHighRisk = u.fraud_score >= 50;
      row.className = `p-3 rounded-xl border flex items-center justify-between text-xs ${isHighRisk ? 'bg-rose-50 border-rose-200 text-rose-900' : 'bg-slate-50 border-slate-200'}`;
      row.innerHTML = `
        <div>
          <div class="font-bold">${escapeText(u.full_name)} <span class="font-normal text-slate-500">(${escapeText(u.email)})</span></div>
          <div class="text-[11px] text-slate-500">Vai trò: <b>${escapeText(u.role)}</b></div>
        </div>
        <div class="text-right">
          <span class="px-2.5 py-1 rounded-full text-xs font-extrabold ${isHighRisk ? 'bg-rose-600 text-white' : 'bg-slate-200 text-slate-700'}">
            Điểm rủi ro: ${u.fraud_score}/100
          </span>
        </div>
      `;
      container.appendChild(row);
    });
  } catch(e) {}
}

async function triggerRecalculateFraudScores() {
  try {
    showToast("Đang chạy lại thuật toán phân tích hành vi gian lận...", "info");
    const res = await fetch('/api/admin/fraud-scores/recalculate', {
      method: 'POST',
      headers: { 'Authorization': `Bearer ${ADMIN_TOKEN}` }
    });
    if (!res.ok) throw new Error("Tính toán thất bại");
    showToast("Đã cập nhật lại toàn bộ Fraud Scores cho hệ thống!", "success");
    await loadAdminFraudScores();
  } catch (err) {
    showToast(err.message, "error");
  }
}

function switchAdminTab(tab) {
  ['disputes', 'audit', 'fraud', 'moderation', 'shops'].forEach(t => {
    const btn = document.getElementById(`tab-admin-${t}`);
    const sec = document.getElementById(`admin-tab-${t}`);
    if (t === tab) {
      sec.classList.remove('hidden');
      btn.className = "px-4 py-2 font-bold rounded-xl bg-rose-600 text-white shadow";
    } else {
      sec.classList.add('hidden');
      btn.className = "px-4 py-2 font-semibold rounded-xl text-slate-600 hover:bg-slate-100";
    }
  });
  if (tab === 'moderation') loadModeration();
  if (tab === 'shops') loadAdminShops();
}

async function loadAdminShops() {
  const select = document.getElementById('admin-shop-status');
  const status = select.value;
  const container = document.getElementById('admin-shop-list');
  container.textContent = 'Đang tải gian hàng…';
  const actions = {
    PENDING: [['approve', 'Duyệt'], ['reject', 'Từ chối']],
    ACTIVE: [['suspend', 'Tạm ngưng']],
    SUSPENDED: [['reactivate', 'Kích hoạt lại']],
    REJECTED: [],
  };
  try {
    const rows = await featureRequest(`/api/admin/shops?status=${status}`, {token: ADMIN_TOKEN});
    if (select.value !== status) return;
    container.innerHTML = rows.map(shop => `
      <article class="border rounded-xl p-3 text-sm space-y-2">
        <h3 class="font-bold">${escapeText(shop.shop_name)}</h3>
        <p class="text-slate-600">${escapeText(shop.address)}${shop.phone ? ` · ${escapeText(shop.phone)}` : ''}</p>
        ${shop.description ? `<p class="whitespace-pre-wrap">${escapeText(shop.description)}</p>` : ''}
        ${shop.reject_reason ? `<p class="text-rose-700">Lý do: ${escapeText(shop.reject_reason)}</p>` : ''}
        <div class="flex gap-2">${actions[status].map(([action, label]) =>
          `<button class="border rounded-lg px-3 py-1 font-semibold" data-shop="${Number(shop.id)}" data-action="${action}">${label}</button>`).join('')}</div>
      </article>`).join('') || '<p class="text-sm text-slate-500">Không có gian hàng trong mục này.</p>';
    for (const button of container.querySelectorAll('button')) {
      button.onclick = () => moderateShop(button);
    }
  } catch (err) {
    if (select.value === status) container.textContent = err.message;
  }
}

async function moderateShop(button) {
  const {shop, action} = button.dataset;
  let body;
  if (action === 'reject' || action === 'suspend') {
    const label = action === 'reject' ? 'từ chối' : 'tạm ngưng';
    const reason = window.prompt(`Lý do ${label} gian hàng`);
    if (reason === null) return;
    if (!reason.trim() || reason.trim().length > 1000) {
      showToast(`Vui lòng nhập lý do ${label} (tối đa 1000 ký tự).`, 'error');
      return;
    }
    body = {reason: reason.trim()};
  }
  button.disabled = true;
  try {
    await featureRequest(`/api/admin/shops/${shop}/${action}`, {token: ADMIN_TOKEN, method: 'POST', body});
    showToast('Đã cập nhật trạng thái gian hàng.', 'success');
    await Promise.all([loadAdminShops(), loadAdminAuditLogs()]);
  } catch (err) {
    showToast(err.message, 'error');
    button.disabled = false;
  }
}

async function loadModeration() {
  const container = document.getElementById('admin-tab-moderation');
  const labels = {PUBLIC: 'Công khai', PENDING: 'Chờ duyệt', HIDDEN: 'Đã ẩn'};
  try {
    const rows = await featureRequest('/api/admin/moderation', {token: ADMIN_TOKEN});
    container.innerHTML = rows.map(row => `<article class="border rounded p-3 text-sm space-y-2">
      <h3 class="font-semibold">${row.type === 'review' ? 'Đánh giá' : 'Câu hỏi'} · Sản phẩm #${Number(row.product_id)} · ${labels[row.status]}</h3>
      <p>${escapeText(row.text || '')}</p>
      ${row.answer ? `<p>Trả lời: ${escapeText(row.answer)}</p>` : ''}
      ${row.reports.map(report => `<p class="text-slate-600">Báo cáo${report.resolved ? ' (đã xử lý)' : ''}: ${escapeText(report.reason)}</p>`).join('')}
      <button class="border rounded px-2 py-1" data-type="${row.type}" data-id="${Number(row.id)}" data-hidden="true">Ẩn</button>
      <button class="border rounded px-2 py-1" data-type="${row.type}" data-id="${Number(row.id)}" data-hidden="false">${row.status === 'PUBLIC' ? 'Giữ công khai' : 'Duyệt / Bỏ ẩn'}</button>
    </article>`).join('') || '<p class="text-sm text-slate-500">Chưa có báo cáo hoặc nội dung chờ duyệt.</p>';
    for (const button of container.querySelectorAll('button')) {
      button.onclick = async () => {
        button.disabled = true;
        try {
          const {type, id, hidden} = button.dataset;
          await featureRequest(`/api/admin/moderation/${type}/${id}`, {
            token: ADMIN_TOKEN, method: 'PUT', body: {hidden: hidden === 'true'}
          });
          await loadModeration();
        } catch (err) {
          showToast(err.message, 'error');
          button.disabled = false;
        }
      };
    }
  } catch (err) {
    container.textContent = err.message;
  }
}

// Text from users (names, reasons, addresses) must never be parsed as HTML.
function escapeText(value) {
  const div = document.createElement('div');
  div.textContent = value == null ? '' : String(value);
  return div.innerHTML.replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}
