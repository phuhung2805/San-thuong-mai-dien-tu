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
    cachedPackages = await res.json();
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
        btn.className = "px-3 py-1.5 rounded-xl font-bold bg-emerald-600 text-white shadow";
      } else {
        btn.className = "px-3 py-1.5 rounded-xl font-semibold bg-white border text-slate-700 hover:bg-slate-100";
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

    card.innerHTML = `
      <div class="space-y-1">
        <div class="flex items-center gap-2">
          <span class="font-extrabold text-slate-900 text-sm">Kiện #${p.id} (Đơn #${p.order_id})</span>
          ${badge}
        </div>
        <div class="text-slate-600">Kho xuất: <b>${p.shop_address || 'Kho Shop'}</b></div>
        <div class="text-slate-600">Địa chỉ giao: <b>${p.shipping_address || 'Địa chỉ khách'}</b> (SĐT: <b class="font-mono text-indigo-700">${p.buyer_phone || ''}</b>)</div>
        <div class="text-slate-500 text-[11px]">Tiền thu COD: <b class="text-rose-600 font-bold">${formatCurrency(p.cod_amount || 0)}</b></div>
      </div>

      <div class="flex items-center gap-2 shrink-0">
        ${p.status === 'READY_PICKUP' ? `
          <button onclick="openShipperScannerModal()" class="px-3.5 py-2 bg-emerald-600 hover:bg-emerald-700 text-white font-bold rounded-xl shadow flex items-center gap-1.5 transition">
            <i data-lucide="scan" class="w-3.5 h-3.5"></i> Quét Lấy Hàng (Handshake 1)
          </button>
        ` : ''}

        ${p.status === 'IN_TRANSIT' ? `
          <button onclick="openFailDeliveryModal(${p.id})" class="px-3 py-2 bg-rose-50 hover:bg-rose-100 text-rose-700 font-bold rounded-xl border border-rose-200 transition">
            Báo Thất Bại
          </button>
          <div class="p-2 bg-indigo-50 border border-indigo-200 rounded-xl text-[11px] text-indigo-800 font-semibold">
            Chờ khách quét QR nhận hàng
          </div>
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
    html5QrScanner.stop().catch(() => {});
    html5QrScanner = null;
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
    const res = await fetch(`/api/shipper/packages/${selectedFailPackageId}/fail-delivery`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${SHIPPER_TOKEN}`
      },
      body: JSON.stringify({
        failure_reason: reason,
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
