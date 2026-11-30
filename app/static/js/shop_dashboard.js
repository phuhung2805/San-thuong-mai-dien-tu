// Shop Management Dashboard Logic
let SHOP_TOKEN = localStorage.getItem('shop_token');

document.addEventListener('DOMContentLoaded', async () => {
  if (!SHOP_TOKEN) {
    window.location.href = '/shop/login';
    return;
  }
  if (window.lucide) lucide.createIcons();
  await loadShopProfile();
  await loadShopOrders();
  await loadShopProducts();
});

function handleShopLogout() {
  localStorage.removeItem('shop_token');
  localStorage.removeItem('shop_user');
  document.cookie = "access_token=; path=/; expires=Thu, 01 Jan 1970 00:00:00 GMT";
  window.location.href = '/shop/login';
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

async function loadShopProfile() {
  try {
    const res = await fetch('/api/shop/profile', {
      headers: { 'Authorization': `Bearer ${SHOP_TOKEN}` }
    });
    if (!res.ok) {
      if (res.status === 401 || res.status === 403) {
        handleShopLogout();
        return;
      }
      throw new Error("Không thể tải thông tin gian hàng");
    }
    const data = await res.json();
    document.getElementById('shop-name-display').innerText = data.shop_name;
    document.getElementById('shop-address-display').innerText = data.address;
    document.getElementById('shop-wallet-balance').innerText = formatCurrency(data.wallet_balance);
    document.getElementById('shop-commission-rate').innerText = `${Math.round(data.commission_rate * 100)}%`;
    document.getElementById('shop-owner-name').innerText = data.shop_name;
  } catch (err) {
    showToast(err.message, 'error');
  }
}

async function loadShopOrders() {
  const container = document.getElementById('shop-orders-list');
  try {
    const res = await fetch('/api/shop/orders', {
      headers: { 'Authorization': `Bearer ${SHOP_TOKEN}` }
    });
    if (!res.ok) throw new Error("Không thể tải đơn hàng");
    const orders = await res.json();
    container.innerHTML = '';

    if (orders.length === 0) {
      container.innerHTML = `<div class="p-8 text-center text-slate-400 bg-white rounded-2xl border text-xs">Hiện tại chưa có đơn hàng nào cần đóng gói.</div>`;
      return;
    }

    orders.forEach(o => {
      const card = document.createElement('div');
      card.className = "p-4 bg-white rounded-2xl border border-slate-200 shadow-sm flex flex-col md:flex-row items-start md:items-center justify-between gap-3 text-xs";
      
      let statusBadge = `<span class="px-2 py-0.5 rounded text-[10px] font-bold bg-amber-100 text-amber-800">⏳ Chờ đóng gói</span>`;
      if (o.status === 'PACKED') {
        statusBadge = `<span class="px-2 py-0.5 rounded text-[10px] font-bold bg-indigo-100 text-indigo-800">📦 Đã tạo tem QR</span>`;
      } else if (o.status === 'IN_TRANSIT') {
        statusBadge = `<span class="px-2 py-0.5 rounded text-[10px] font-bold bg-blue-100 text-blue-800">🚚 Đang vận chuyển</span>`;
      } else if (o.status === 'DELIVERED_VERIFIED') {
        statusBadge = `<span class="px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-100 text-emerald-800">📬 Khách đã nhận • Chờ hết hạn kiểm tra</span>`;
      } else if (o.status === 'COMPLETED') {
        statusBadge = `<span class="px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-100 text-emerald-800">✅ Hoàn thành & Đã giải ngân</span>`;
      } else if (o.status === 'DISPUTED') {
        statusBadge = `<span class="px-2 py-0.5 rounded text-[10px] font-bold bg-rose-100 text-rose-800">⚠️ Đang khiếu nại</span>`;
      } else if (o.status === 'CANCELLED') {
        statusBadge = `<span class="px-2 py-0.5 rounded text-[10px] font-bold bg-slate-100 text-slate-600">Đã hủy</span>`;
      } else if (o.status === 'DELIVERY_FAILED') {
        statusBadge = `<span class="px-2 py-0.5 rounded text-[10px] font-bold bg-rose-100 text-rose-800">❌ Giao thất bại</span>`;
      }

      const itemsText = o.items ? o.items.map(it => `${escapeText(it.product_name || 'SP')} x${it.quantity}`).join(', ') : 'Sản phẩm';

      card.innerHTML = `
        <div class="space-y-1">
          <div class="flex items-center gap-2">
            <span class="font-extrabold text-slate-900 text-sm">Đơn #${o.id}</span>
            ${statusBadge}
            <span class="text-slate-400 text-[10px]">${new Date(o.created_at).toLocaleString('vi-VN')}</span>
          </div>
          <div class="text-slate-600">Sản phẩm: <b>${itemsText}</b></div>
          <div class="text-slate-500 text-[11px]">Người nhận: <b>${escapeText(o.shipping_address)}</b> • Phương thức: <b>${escapeText(o.payment_method)}</b></div>
        </div>

        <div class="flex items-center gap-2 shrink-0">
          <div class="text-right mr-2">
            <div class="text-[10px] text-slate-400 uppercase font-semibold">Tổng tiền</div>
            <div class="font-extrabold text-indigo-600 text-sm">${formatCurrency(o.final_amount)}</div>
          </div>
          ${o.status === 'PAID_ESCROW' || o.status === 'PENDING' ? `
            <button onclick="packShopOrder(${o.id})" class="px-3 py-2 bg-indigo-600 hover:bg-indigo-700 text-white font-bold rounded-xl shadow flex items-center gap-1.5 transition">
              <i data-lucide="package" class="w-3.5 h-3.5"></i> Đóng Gói & Xuất QR
            </button>
          ` : `
            <button onclick="viewWaybill(${o.id})" class="px-3 py-2 bg-slate-100 hover:bg-slate-200 text-slate-700 font-bold rounded-xl flex items-center gap-1.5 transition border">
              <i data-lucide="printer" class="w-3.5 h-3.5"></i> In Tem Vận Đơn
            </button>
          `}
        </div>
      `;
      container.appendChild(card);
    });

    if (window.lucide) lucide.createIcons();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

async function packShopOrder(orderId) {
  try {
    const res = await fetch(`/api/shop/orders/${orderId}/pack`, {
      method: 'POST',
      headers: { 'Authorization': `Bearer ${SHOP_TOKEN}` }
    });
    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || "Đóng gói thất bại");
    }
    showToast("Đã đóng gói & tạo tem QR bảo mật HMAC-SHA256 thành công!", "success");
    await loadShopOrders();
    viewWaybill(orderId);
  } catch (err) {
    showToast(err.message, "error");
  }
}

let currentWaybillToken = null;

// For trying the flow without a camera: paste this into the shipper or buyer scanner.
async function copyWaybillToken() {
  if (!currentWaybillToken) return showToast("Đơn này chưa có mã QR", "error");
  try {
    await navigator.clipboard.writeText(currentWaybillToken);
    showToast("Đã sao chép mã token trên tem", "success");
  } catch (err) {
    showToast("Không sao chép được mã token", "error");
  }
}

async function viewWaybill(orderId) {
  try {
    const res = await fetch(`/api/discovery/waybill/${orderId}`, {
      headers: { 'Authorization': `Bearer ${SHOP_TOKEN}` }
    });
    if (!res.ok) throw new Error("Không thể tải tem vận đơn");
    const data = await res.json();

    document.getElementById('wb-id').innerText = data.waybill_id;
    document.getElementById('wb-time').innerText = data.created_at;
    document.getElementById('wb-shop-name').innerText = data.sender.shop_name;
    document.getElementById('wb-shop-addr').innerText = data.sender.address;
    document.getElementById('wb-buyer-name').innerText = data.recipient.name;
    document.getElementById('wb-buyer-phone').innerText = data.recipient.masked_phone;
    document.getElementById('wb-buyer-addr').innerText = data.recipient.masked_address;
    // Only cash-on-delivery orders have anything for the shipper to collect.
    document.getElementById('wb-amount').innerText = formatCurrency(data.is_cod ? data.final_amount : 0);
    
    currentWaybillToken = data.anti_tamper_qr ? data.anti_tamper_qr.qr_token : null;
    if (data.anti_tamper_qr && data.anti_tamper_qr.qr_image_base64) {
      document.getElementById('wb-qr-img').src = data.anti_tamper_qr.qr_image_base64;
      document.getElementById('wb-hash').innerText = `HMAC Hash: ${data.anti_tamper_qr.security_hash || 'SHA256'}`;
    }

    document.getElementById('waybill-modal').classList.remove('hidden');
    if (window.lucide) lucide.createIcons();
  } catch (err) {
    showToast(err.message, "error");
  }
}

function closeWaybillModal() {
  document.getElementById('waybill-modal').classList.add('hidden');
}

async function loadShopProducts(filterLowStock = false) {
  const container = document.getElementById('shop-products-list');
  const banner = document.getElementById('shop-low-stock-banner');
  try {
    const res = await fetch('/api/shop/products', {
      headers: { 'Authorization': `Bearer ${SHOP_TOKEN}` }
    });
    if (!res.ok) throw new Error("Không thể tải danh sách sản phẩm");
    let prods = await res.json();
    
    const hasLowStock = prods.some(p => p.stock_quantity <= 5);
    if (banner) {
      if (hasLowStock) banner.classList.remove('hidden');
      else banner.classList.add('hidden');
    }

    if (filterLowStock) {
      prods = prods.filter(p => p.stock_quantity <= 5);
    }

    container.innerHTML = '';
    if (prods.length === 0) {
      container.innerHTML = `<div class="col-span-full p-8 text-center text-slate-400 bg-white rounded-2xl border text-xs">Không có sản phẩm nào.</div>`;
      return;
    }

    prods.forEach(p => {
      const card = document.createElement('div');
      card.className = "p-4 bg-white rounded-2xl border border-slate-200 shadow-sm space-y-2 text-xs flex flex-col justify-between";
      const isLow = p.stock_quantity <= 5;
      card.innerHTML = `
        <div>
          <div class="flex items-center justify-between">
            <span class="text-[10px] font-semibold text-indigo-600 bg-indigo-50 px-2 py-0.5 rounded">${escapeText(p.category)}</span>
            <span class="font-extrabold text-sm text-slate-900">${formatCurrency(p.price)}</span>
          </div>
          <h4 class="font-bold text-slate-800 text-xs mt-1.5 line-clamp-2">${escapeText(p.name)}</h4>
          <p class="text-slate-500 text-[11px] line-clamp-2 mt-1">${escapeText(p.description || '')}</p>
        </div>
        <div class="pt-2 border-t flex items-center justify-between">
          <span class="text-[11px] text-slate-500">Đã bán: <b>${p.sold_count || 0}</b></span>
          <span class="font-bold text-xs ${isLow ? 'text-rose-600 bg-rose-50 px-2 py-0.5 rounded border border-rose-200' : 'text-slate-800'}">
            Tồn: ${p.stock_quantity} ${isLow ? '⚠️' : ''}
          </span>
        </div>
      `;
      container.appendChild(card);
    });
  } catch (err) {
    showToast(err.message, "error");
  }
}

function filterShopLowStock() {
  switchShopTab('products');
  loadShopProducts(true);
}

function switchShopTab(tab) {
  const oSec = document.getElementById('shop-orders-section');
  const pSec = document.getElementById('shop-products-section');
  const oBtn = document.getElementById('tab-shop-orders');
  const pBtn = document.getElementById('tab-shop-products');

  if (tab === 'orders') {
    oSec.classList.remove('hidden');
    pSec.classList.add('hidden');
    oBtn.className = "px-4 py-2 font-bold text-xs rounded-xl bg-indigo-600 text-white shadow";
    pBtn.className = "px-4 py-2 font-semibold text-xs rounded-xl text-slate-600 hover:bg-slate-100";
    loadShopOrders();
  } else {
    pSec.classList.remove('hidden');
    oSec.classList.add('hidden');
    pBtn.className = "px-4 py-2 font-bold text-xs rounded-xl bg-indigo-600 text-white shadow";
    oBtn.className = "px-4 py-2 font-semibold text-xs rounded-xl text-slate-600 hover:bg-slate-100";
    loadShopProducts();
  }
}

function openAddProductModal() {
  document.getElementById('add-product-modal').classList.remove('hidden');
}
function closeAddProductModal() {
  document.getElementById('add-product-modal').classList.add('hidden');
}

async function submitCreateProduct() {
  const name = document.getElementById('ap-name').value.trim();
  const cat = document.getElementById('ap-category').value;
  const price = parseFloat(document.getElementById('ap-price').value);
  const stock = parseInt(document.getElementById('ap-stock').value, 10);
  const desc = document.getElementById('ap-desc').value.trim();
  const imgs = document.getElementById('ap-images').value.trim();

  if (!name || isNaN(price) || isNaN(stock)) {
    showToast("Vui lòng điền đủ Tên, Giá và Tồn kho", "error");
    return;
  }

  try {
    const res = await fetch('/api/shop/products', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${SHOP_TOKEN}`
      },
      body: JSON.stringify({
        name,
        category: cat,
        price,
        stock_quantity: stock,
        description: desc,
        images: imgs ? JSON.stringify(imgs.split(',').map(s => s.trim())) : null
      })
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || "Không thể lưu sản phẩm");
    }

    showToast("Thêm sản phẩm thành công!", "success");
    closeAddProductModal();
    loadShopProducts();
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function openWalletLedgerModal() {
  const modal = document.getElementById('wallet-ledger-modal');
  const container = document.getElementById('wallet-ledger-list');
  modal.classList.remove('hidden');
  container.innerHTML = `<div class="p-4 text-center text-slate-400">Đang tải lịch sử...</div>`;

  try {
    const res = await fetch('/api/shop/wallet/transactions', {
      headers: { 'Authorization': `Bearer ${SHOP_TOKEN}` }
    });
    if (!res.ok) throw new Error("Không thể tải sổ biến động ví");
    const list = await res.json();
    container.innerHTML = '';

    if (list.length === 0) {
      container.innerHTML = `<div class="p-6 text-center text-slate-400">Chưa có giao dịch biến động ví nào.</div>`;
      return;
    }

    list.forEach(tx => {
      const item = document.createElement('div');
      item.className = "p-3 bg-slate-50 rounded-xl border border-slate-200 flex items-center justify-between";
      const isCredit = tx.amount >= 0;
      item.innerHTML = `
        <div>
          <div class="font-bold text-slate-800">${escapeText(tx.description || tx.reason || 'Biến động số dư')}</div>
          <div class="text-[10px] text-slate-400">${new Date(tx.created_at).toLocaleString('vi-VN')}</div>
        </div>
        <div class="text-right">
          <div class="font-extrabold text-xs ${isCredit ? 'text-emerald-600' : 'text-rose-600'}">
            ${isCredit ? '+' : ''}${formatCurrency(tx.amount)}
          </div>
          <div class="text-[10px] text-slate-500">Số dư sau: ${formatCurrency(tx.balance_after)}</div>
        </div>
      `;
      container.appendChild(item);
    });
  } catch (err) {
    showToast(err.message, "error");
  }
}

function closeWalletLedgerModal() {
  document.getElementById('wallet-ledger-modal').classList.add('hidden');
}

// Text from users (names, reasons, addresses) must never be parsed as HTML.
function escapeText(value) {
  const div = document.createElement('div');
  div.textContent = value == null ? '' : String(value);
  return div.innerHTML.replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}
