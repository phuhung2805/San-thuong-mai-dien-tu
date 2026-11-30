// Shipper Dispatch Terminal Logic
let SHIPPER_TOKEN = localStorage.getItem('shipper_token');
let html5QrScanner = null;
let scannerCameras = [];
let currentCameraIndex = 0;
let isTorchOn = false;
let currentFilterStatus = 'ALL';
let cachedPackages = [];
let selectedFailPackageId = null;

function playSuccessBeep() {
  try {
    const AudioContext = window.AudioContext || window.webkitAudioContext;
    if (!AudioContext) return;
    const ctx = new AudioContext();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();

    osc.type = "sine";
    osc.frequency.setValueAtTime(880, ctx.currentTime);
    gain.gain.setValueAtTime(0.2, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.15);

    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start();
    osc.stop(ctx.currentTime + 0.15);
  } catch (e) {}
}

document.addEventListener('DOMContentLoaded', async () => {
  if (!SHIPPER_TOKEN) {
    window.location.href = '/shipper/login';
    return;
  }
  if (window.lucide) lucide.createIcons();

  const userJson = localStorage.getItem('shipper_user');
  if (userJson) {
    try {
      const u = JSON.parse(userJson);
      document.getElementById('shipper-name-display').innerText = u.full_name;
    } catch(e) {}
  }

  await loadShipperPackages();
});

function handleShipperLogout() {
  localStorage.removeItem('shipper_token');
  localStorage.removeItem('shipper_user');
  document.cookie = "access_token=; path=/; expires=Thu, 01 Jan 1970 00:00:00 GMT";
  window.location.href = '/shipper/login';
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

const PACKAGE_STATUS_TO_FILTER = {
  CREATED: 'READY_PICKUP',
  PICKED_UP: 'IN_TRANSIT',
  DELIVERED: 'DELIVERED',
  DELIVERY_FAILED: 'FAILED'
};

function toPackageView(p) {
  return {
    id: p.package_id,
    order_id: p.order_id,
    status: PACKAGE_STATUS_TO_FILTER[p.package_status] || p.package_status,
    shop_name: p.shop_name,
    shop_address: p.shop_address,
    shipping_address: p.delivery_address,
    masked_phone: p.masked_phone,
    failed_reason: p.failed_reason,
    cod_amount: p.payment_method === 'COD' ? p.final_amount : 0
  };
}

function escapeText(value) {
  const div = document.createElement('div');
  div.textContent = value == null ? '' : String(value);
  return div.innerHTML.replace(/"/g, '&quot;');
}

function directionsUrl(address) {
  return `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(address || '')}`;
}

async function loadShipperPackages() {
  try {
    const res = await fetch('/api/shipper/packages', {
      headers: { 'Authorization': `Bearer ${SHIPPER_TOKEN}` }
    });
    if (!res.ok) {
      if (res.status === 401 || res.status === 403) {
        handleShipperLogout();
        return;
      }
      throw new Error("Không thể tải danh sách vận đơn");
    }
    cachedPackages = (await res.json()).map(toPackageView);
    renderShipperPackages();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

function filterShipperStatus(status) {
  currentFilterStatus = status;
  ['ALL', 'READY_PICKUP', 'IN_TRANSIT', 'DELIVERED', 'FAILED'].forEach(s => {
    const btn = document.getElementById(`shipper-filter-${s}`);
    if (btn) {
      if (s === status) {
        btn.className = "shrink-0 whitespace-nowrap px-3 py-1.5 rounded-xl font-bold bg-emerald-600 text-white shadow";
      } else {
        btn.className = "shrink-0 whitespace-nowrap px-3 py-1.5 rounded-xl font-semibold bg-white border text-slate-700 hover:bg-slate-100";
      }
    }
  });
  renderShipperPackages();
}

function renderShipperPackages() {
  const container = document.getElementById('shipper-packages-list');
  container.innerHTML = '';

  let list = cachedPackages;
  if (currentFilterStatus !== 'ALL') {
    list = list.filter(p => p.status === currentFilterStatus);
  }

  if (list.length === 0) {
    container.innerHTML = `<div class="p-8 text-center text-slate-400 bg-white rounded-2xl border text-xs">Không có vận đơn nào ở trạng thái này.</div>`;
    return;
  }

  list.forEach(p => {
    const card = document.createElement('div');
    card.className = "p-4 bg-white rounded-2xl border border-slate-200 shadow-sm flex flex-col md:flex-row items-start md:items-center justify-between gap-3 text-xs";

    let badge = `<span class="px-2 py-0.5 rounded text-[10px] font-bold bg-slate-100 text-slate-700">${p.status}</span>`;
    if (p.status === 'READY_PICKUP') {
      badge = `<span class="px-2 py-0.5 rounded text-[10px] font-bold bg-amber-100 text-amber-800">📦 Chờ Lấy Kho Shop</span>`;
    } else if (p.status === 'IN_TRANSIT') {
      badge = `<span class="px-2 py-0.5 rounded text-[10px] font-bold bg-blue-100 text-blue-800">🚚 Đang Vận Chuyển</span>`;
    } else if (p.status === 'DELIVERED') {
      badge = `<span class="px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-100 text-emerald-800">✅ Đã Giao Thành Công</span>`;
    } else if (p.status === 'FAILED') {
      badge = `<span class="px-2 py-0.5 rounded text-[10px] font-bold bg-rose-100 text-rose-800">❌ Giao Thất Bại</span>`;
    }

    const destination = p.status === 'READY_PICKUP' ? p.shop_address : p.shipping_address;
    card.innerHTML = `
      <div class="space-y-1 w-full">
        <div class="flex items-center justify-between gap-2">
          <span class="font-extrabold text-slate-900 text-sm">Kiện #${p.id} (Đơn #${p.order_id})</span>
          ${badge}
        </div>
        <div class="text-slate-600">Lấy tại: <b>${escapeText(p.shop_name)}</b> • ${escapeText(p.shop_address)}</div>
        <div class="text-slate-600">Giao đến: <b>${escapeText(p.shipping_address)}</b> (SĐT: <b class="font-mono">${escapeText(p.masked_phone)}</b>)</div>
        <div class="text-slate-500">${p.cod_amount ? `Thu hộ COD: <b class="text-rose-600">${formatCurrency(p.cod_amount)}</b>` : 'Đã thanh toán qua ký quỹ, không thu tiền'}</div>
        ${p.failed_reason ? `<div class="text-rose-600 font-semibold">Lý do thất bại: ${escapeText(p.failed_reason)}</div>` : ''}
      </div>

      <div class="grid grid-cols-2 md:flex items-center gap-2 w-full md:w-auto shrink-0">
        ${['READY_PICKUP', 'IN_TRANSIT'].includes(p.status) ? `
          <a href="${directionsUrl(destination)}" target="_blank" rel="noopener" class="px-3.5 py-3 md:py-2 bg-slate-100 hover:bg-slate-200 text-slate-800 font-bold rounded-xl flex items-center justify-center gap-1.5">
            <i data-lucide="navigation" class="w-3.5 h-3.5"></i> Chỉ đường
          </a>
        ` : ''}
        ${p.status === 'READY_PICKUP' ? `
          <button onclick="openShipperScannerModal()" class="px-3.5 py-3 md:py-2 bg-emerald-600 hover:bg-emerald-700 text-white font-bold rounded-xl flex items-center justify-center gap-1.5">
            <i data-lucide="scan" class="w-3.5 h-3.5"></i> Quét lấy hàng
          </button>
        ` : ''}
        ${p.status === 'IN_TRANSIT' ? `
          <button onclick="openFailDeliveryModal(${p.id})" class="px-3.5 py-3 md:py-2 bg-rose-50 hover:bg-rose-100 text-rose-700 font-bold rounded-xl border border-rose-200">
            Báo thất bại
          </button>
          <div class="col-span-2 p-2 bg-emerald-50 border border-emerald-200 rounded-xl text-[11px] text-emerald-800 font-semibold text-center">
            Chờ khách quét tem nhận hàng
          </div>
        ` : ''}
        ${p.status === 'FAILED' ? `
          <button onclick="reattemptDelivery(${p.id})" class="col-span-2 px-3.5 py-3 md:py-2 bg-blue-600 hover:bg-blue-700 text-white font-bold rounded-xl">
            Giao lại
          </button>
        ` : ''}
      </div>
    `;
    container.appendChild(card);
  });

  if (window.lucide) lucide.createIcons();
}

// ----------------- CAMERA QR SCANNER -----------------
async function openShipperScannerModal() {
  document.getElementById('scanner-modal').classList.remove('hidden');
  await initScanner();
}

function closeScannerModal() {
  stopScanner();
  document.getElementById('scanner-modal').classList.add('hidden');
}

async function initScanner() {
  try {
    const devices = await Html5Qrcode.getCameras();
    if (devices && devices.length > 0) {
      scannerCameras = devices;
      currentCameraIndex = devices.length - 1; // Default to rear camera
      startScannerWithCamera(devices[currentCameraIndex].id);
    } else {
      showToast("Không tìm thấy camera trên thiết bị", "error");
    }
  } catch (err) {
    showToast("Không thể khởi động camera: " + err.message, "error");
  }
}

function startScannerWithCamera(cameraId) {
  if (html5QrScanner) {
    html5QrScanner.stop().then(() => {
      startNewScannerInstance(cameraId);
    }).catch(() => {
      startNewScannerInstance(cameraId);
    });
  } else {
    startNewScannerInstance(cameraId);
  }
}

function startNewScannerInstance(cameraId) {
  html5QrScanner = new Html5Qrcode("qr-reader");
  html5QrScanner.start(
    cameraId,
    { fps: 10, qrbox: { width: 220, height: 220 } },
    (decodedText) => {
      handleQrScannedSuccess(decodedText);
    },
    () => {}
  ).catch(err => {
    console.error("Scanner start error:", err);
  });
}

function stopScanner() {
  if (html5QrScanner) {
    const scanner = html5QrScanner;
    html5QrScanner = null;
    try {
      scanner.stop().catch(() => {});
    } catch (e) {
      // stop() throws synchronously if the camera never started.
    }
  }
  isTorchOn = false;
}

function switchScannerCamera() {
  if (scannerCameras.length <= 1) {
    showToast("Thiết bị chỉ có 1 camera");
    return;
  }
  currentCameraIndex = (currentCameraIndex + 1) % scannerCameras.length;
  startScannerWithCamera(scannerCameras[currentCameraIndex].id);
  showToast(`Đã đổi sang: ${scannerCameras[currentCameraIndex].label}`);
}

async function toggleScannerTorch() {
  if (!html5QrScanner) return;
  try {
    isTorchOn = !isTorchOn;
    await html5QrScanner.applyVideoConstraints({
      advanced: [{ torch: isTorchOn }]
    });
    const btn = document.getElementById('btn-torch');
    btn.innerHTML = `<i data-lucide="zap" class="w-3.5 h-3.5"></i> ${isTorchOn ? 'Tắt Đèn Flash' : 'Bật Đèn Flash'}`;
    if (window.lucide) lucide.createIcons();
  } catch(e) {
    showToast("Thiết bị không hỗ trợ bật đèn Flash", "info");
  }
}

async function handleQrScannedSuccess(token) {
  playSuccessBeep();
  closeScannerModal();
  showToast("Quét thành công mã QR! Đang xác thực...", "info");
  await processHandshakePickup(token);
}

function submitManualQr() {
  const token = document.getElementById('manual-qr-token').value.trim();
  if (!token) {
    showToast("Vui lòng nhập mã token", "error");
    return;
  }
  closeScannerModal();
  processHandshakePickup(token);
}

async function processHandshakePickup(qrToken) {
  try {
    const res = await fetch('/api/shipper/handshake-pickup', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${SHIPPER_TOKEN}`
      },
      body: JSON.stringify({ qr_token: qrToken })
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || "Xác thực nhận kiện thất bại");
    }

    const data = await res.json();
    showToast(`✓ Đã xác thực Handshake 1 thành công! Kiện #${data.package_id} đã chuyển sang trạng thái: ĐANG GIAO`, "success");
    await loadShipperPackages();
  } catch (err) {
    showToast(err.message, "error");
  }
}

// ----------------- DELIVERY FAILURE -----------------
function openFailDeliveryModal(pkgId) {
  selectedFailPackageId = pkgId;
  document.getElementById('fail-delivery-modal').classList.remove('hidden');
}
function closeFailDeliveryModal() {
  document.getElementById('fail-delivery-modal').classList.add('hidden');
  selectedFailPackageId = null;
}

async function submitFailDelivery() {
  if (!selectedFailPackageId) return;
  const reason = document.getElementById('fail-reason-select').value;
  const notes = document.getElementById('fail-notes').value.trim();

  try {
    const res = await fetch('/api/shipper/delivery-failed', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${SHIPPER_TOKEN}`
      },
      body: JSON.stringify({
        package_id: selectedFailPackageId,
        reason: reason,
        notes: notes
      })
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || "Không thể báo thất bại");
    }

    showToast("Đã ghi nhận giao hàng thất bại & cập nhật trạng thái đơn!", "info");
    closeFailDeliveryModal();
    await loadShipperPackages();
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function reattemptDelivery(pkgId) {
  try {
    const res = await fetch(`/api/shipper/packages/${pkgId}/reattempt`, {
      method: 'POST',
      headers: { 'Authorization': `Bearer ${SHIPPER_TOKEN}` }
    });
    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || "Không thể giao lại");
    }
    showToast("Kiện hàng đã chuyển lại sang Đang Vận Chuyển", "success");
    await loadShipperPackages();
  } catch (err) {
    showToast(err.message, "error");
  }
}

if ('serviceWorker' in navigator) {
  navigator.serviceWorker.register('/shipper-sw.js', { scope: '/shipper' }).catch(() => {});
}
