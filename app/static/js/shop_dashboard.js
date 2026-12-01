// Shop Management Dashboard Logic
let SHOP_TOKEN = localStorage.getItem('shop_token');
let shopProfile;
let orderGroup = '';
let orderRequest = 0;
const orderLabels = {
  '': 'Tất cả',
  awaiting_confirmation: 'Chờ xác nhận',
  awaiting_packing: 'Chờ đóng gói',
  shipping: 'Đang giao',
  completed: 'Hoàn thành',
  cancelled: 'Đã hủy/Trả hàng',
};

document.addEventListener('DOMContentLoaded', async () => {
  if (!SHOP_TOKEN) {
    window.location.href = '/shop/login';
    return;
  }
  if (window.lucide) lucide.createIcons();
  await loadShopProfile();
  await Promise.all([loadShopOrders(), loadShopProducts(), loadShopStats()]);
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
    shopProfile = data;
    document.getElementById('shop-name-display').innerText = data.shop_name;
    document.getElementById('shop-address-display').innerText = data.address;
    document.getElementById('shop-commission-rate').innerText = `${Math.round(data.commission_rate * 100)}%`;
    document.getElementById('shop-owner-name').innerText = data.shop_name;
    const status = document.getElementById('shop-status-banner');
    const messages = {
      PENDING: 'Gian hàng đang chờ duyệt. Bạn có thể cập nhật hồ sơ và chuẩn bị sản phẩm. Gian hàng hiện chưa nhận đơn.',
      REJECTED: 'Hồ sơ gian hàng đã bị từ chối.',
      SUSPENDED: 'Gian hàng đã bị tạm ngưng.',
    };
    status.classList.toggle('hidden', !messages[data.status]);
    document.getElementById('shop-status-message').textContent =
      [messages[data.status], data.reject_reason].filter(Boolean).join(' ');
    document.getElementById('shop-resubmit').classList.toggle('hidden', data.status !== 'REJECTED');
    const logo = document.getElementById('shop-logo-display');
    logo.classList.toggle('hidden', !data.logo);
    logo.parentElement.querySelector('svg, i').classList.toggle('hidden', !!data.logo);
    if (data.logo) logo.src = data.logo;
  } catch (err) {
    showToast(err.message, 'error');
  }
}

function shopRequest(path, options = {}) {
  return featureRequest(`/api/shop${path}`, {token: SHOP_TOKEN, ...options});
}

async function resubmitShopProfile(button) {
  button.disabled = true;
  try {
    await shopRequest('/profile/resubmit', {method: 'POST'});
    await loadShopProfile();
    showToast('Đã gửi lại hồ sơ gian hàng.', 'success');
  } catch (err) {
    showToast(err.message, 'error');
  } finally {
    button.disabled = false;
  }
}

async function loadShopStats() {
  const container = document.getElementById('shop-stats');
  try {
    const stats = await shopRequest('/stats');
    document.getElementById('shop-released-revenue').textContent = formatCurrency(stats.released_revenue);
    const ceiling = Math.max(1, ...stats.orders_last_7_days.map(day => day.count));
    const card = 'bg-white rounded-2xl p-4 border border-slate-200 space-y-2 text-sm';
    container.innerHTML = `
      <article class="${card}"><h2 class="font-bold">Tiền đang giữ trong ký quỹ</h2>
        <p class="text-xl font-extrabold text-indigo-700">${formatCurrency(stats.held_escrow)}</p>
        <dl class="space-y-1">${Object.entries(stats.order_groups).map(([key, count]) =>
          `<div class="flex justify-between gap-2"><dt>${orderLabels[key]}</dt><dd>${Number(count)}</dd></div>`).join('')}</dl>
      </article>
      <article class="${card}"><h2 class="font-bold">Đơn hàng 7 ngày gần nhất</h2>
        <div class="grid grid-cols-7 gap-2">${stats.orders_last_7_days.map(day =>
          `<div class="text-center text-xs"><div class="h-24 flex flex-col justify-end">
            <span>${Number(day.count)}</span><div class="bg-indigo-500 rounded-t" style="height:${day.count / ceiling * 75}%"></div>
          </div><time datetime="${escapeText(day.date)}">${escapeText(day.date.slice(5).split('-').reverse().join('/'))}</time></div>`).join('')}</div>
      </article>
      <article class="${card}"><h2 class="font-bold">5 sản phẩm bán chạy</h2>
        <ol class="space-y-1">${stats.top_products.map(row =>
          `<li class="flex justify-between gap-2"><span>${escapeText(row.name)}</span><b>${Number(row.quantity)}</b></li>`).join('') ||
          '<li class="text-slate-500">Chưa có sản phẩm từ đơn hoàn thành.</li>'}</ol>
      </article>`;
  } catch (err) {
    container.textContent = err.message;
  }
}

function shopForm(title, fields, submit) {
  const content = featureDialog(title);
  content.innerHTML = `<form class="space-y-3">${fields}
    <button class="rounded-lg bg-indigo-600 text-white px-4 py-2">Lưu</button>
    <p role="status" class="text-sm text-rose-700"></p>
  </form>`;
  const form = content.querySelector('form');
  form.onsubmit = async event => {
    event.preventDefault();
    const button = form.querySelector('button');
    button.disabled = true;
    try {
      await submit(form.elements);
      content.closest('dialog').close();
    } catch (err) {
      form.querySelector('[role=status]').textContent = err.message;
    } finally {
      button.disabled = false;
    }
  };
  return form;
}

function openShopProfile() {
  if (!shopProfile) return;
  const input = 'block w-full border rounded p-2';
  const form = shopForm('Sửa hồ sơ gian hàng', `
    <label class="block">Tên gian hàng <input class="${input}" name="shop_name" maxlength="255" required></label>
    <label class="block">Địa chỉ <input class="${input}" name="address" maxlength="255" required></label>
    <label class="block">Điện thoại <input class="${input}" name="phone" type="tel" maxlength="50"></label>
    <label class="block">Mô tả <textarea class="${input}" name="description" rows="3" maxlength="5000"></textarea></label>
    <label class="block">Logo <input class="${input}" name="logo_file" type="file" accept="image/png,image/jpeg,image/webp"></label>
    ${shopProfile.logo ? '<label class="block"><input type="checkbox" name="remove_logo"> Gỡ logo hiện tại</label>' : ''}
  `, async fields => {
    const body = Object.fromEntries(['shop_name', 'address', 'description', 'phone'].map(
      key => [key, fields[key].value.trim()]));
    if (fields.remove_logo?.checked) body.logo = null;
    if (fields.logo_file.files.length) {
      const upload = new FormData();
      upload.append('file', fields.logo_file.files[0]);
      body.logo = (await shopRequest('/profile/logo', {method: 'POST', body: upload})).url;
    }
    await shopRequest('/profile', {method: 'PUT', body});
    showToast('Đã lưu hồ sơ gian hàng.', 'success');
    await loadShopProfile();
  });
  for (const key of ['shop_name', 'description', 'address', 'phone']) form.elements[key].value = shopProfile[key] || '';
}

async function loadShopOrders() {
  const request = ++orderRequest;
  const container = document.getElementById('shop-orders-list');
  const filters = document.getElementById('shop-order-filters');
  filters.replaceChildren(...Object.entries(orderLabels).map(([key, label]) => {
    const button = document.createElement('button');
    button.className = `rounded-lg border px-3 py-1.5 text-xs ${key === orderGroup ? 'bg-indigo-600 text-white' : 'bg-white'}`;
    button.setAttribute('aria-pressed', key === orderGroup);
    button.textContent = label;
    button.onclick = () => {
      orderGroup = key;
      loadShopOrders();
    };
    return button;
  }));
  container.textContent = 'Đang tải đơn hàng…';
  try {
    const orders = await shopRequest(`/orders${orderGroup ? `?status=${orderGroup}` : ''}`);
    if (request !== orderRequest) return;
    container.innerHTML = '';

    if (orders.length === 0) {
      container.innerHTML = `<div class="p-8 text-center text-slate-500 bg-white rounded-2xl border text-xs">Không có đơn hàng trong mục này.</div>`;
      return;
    }

    orders.forEach(o => {
      const card = document.createElement('div');
      card.className = "p-4 bg-white rounded-2xl border border-slate-200 shadow-sm flex flex-col md:flex-row items-start md:items-center justify-between gap-3 text-xs";
      
      const unpacked = o.status === 'PAID_ESCROW' || o.status === 'PENDING';
      let statusBadge = `<span class="px-2 py-0.5 rounded text-[10px] font-bold bg-amber-100 text-amber-800">${o.confirmed_at ? 'Chờ đóng gói' : 'Chờ xác nhận'}</span>`;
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

      const itemsText = o.items ? o.items.map(it => `${escapeText(it.product_name || 'SP')}${it.variant_name ? ` · ${escapeText(it.variant_name)}` : ''} x${it.quantity}`).join(', ') : 'Sản phẩm';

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
          ${unpacked && !o.confirmed_at ? `
            <button onclick="confirmShopOrder(${o.id}, this)" class="px-3 py-2 bg-indigo-600 text-white rounded-xl font-bold">Xác nhận đơn</button>
          ` : unpacked ? `
            <button onclick="packShopOrder(${o.id})" class="px-3 py-2 bg-indigo-600 hover:bg-indigo-700 text-white font-bold rounded-xl shadow flex items-center gap-1.5 transition">
              <i data-lucide="package" class="w-3.5 h-3.5"></i> Đóng Gói & Xuất QR
            </button>
          ` : o.package ? `
            <button onclick="viewWaybill(${o.id})" class="px-3 py-2 bg-slate-100 hover:bg-slate-200 text-slate-700 font-bold rounded-xl flex items-center gap-1.5 transition border">
              <i data-lucide="printer" class="w-3.5 h-3.5"></i> In Tem Vận Đơn
            </button>
          ` : ''}
          ${unpacked ? `<button onclick="rejectShopOrder(${o.id})" class="px-3 py-2 border rounded-xl text-rose-700 font-bold">Từ chối</button>` : ''}
        </div>
      `;
      container.appendChild(card);
    });

    if (window.lucide) lucide.createIcons();
  } catch (err) {
    if (request === orderRequest) container.textContent = err.message;
  }
}

async function confirmShopOrder(id, button) {
  button.disabled = true;
  try {
    await shopRequest(`/orders/${id}/confirm`, {method: 'POST'});
    showToast('Đã xác nhận đơn hàng.', 'success');
    await Promise.all([loadShopOrders(), loadShopStats()]);
  } catch (err) {
    showToast(err.message, 'error');
    button.disabled = false;
  }
}

function rejectShopOrder(id) {
  shopForm(`Từ chối đơn #${id}`, '<label>Lý do từ chối <textarea class="block w-full border rounded p-2" name="reason" required maxlength="1000"></textarea></label>', async fields => {
    await shopRequest(`/orders/${id}/reject`, {method: 'POST', body: {reason: fields.reason.value.trim()}});
    showToast('Đã từ chối đơn hàng.', 'success');
    await Promise.all([loadShopOrders(), loadShopStats(), loadShopProducts()]);
  });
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
    await Promise.all([loadShopOrders(), loadShopStats()]);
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
          <p class="mt-1 text-slate-600">${p.is_visible ? 'Đang hiển thị' : 'Đang ẩn'}</p>
        </div>
        <div class="pt-2 border-t flex items-center justify-between">
          <span class="text-[11px] text-slate-500">Đã bán: <b>${p.sold_count || 0}</b></span>
          <span class="font-bold text-xs ${isLow ? 'text-rose-600 bg-rose-50 px-2 py-0.5 rounded border border-rose-200' : 'text-slate-800'}">
            Tồn: ${p.stock_quantity} ${isLow ? '⚠️' : ''}
          </span>
        </div>
      `;
      const actions = document.createElement('div');
      actions.className = 'flex flex-wrap gap-2';
      for (const [label, run] of [
        ['Sửa', () => openEditProduct(p)],
        [p.is_visible ? 'Ẩn' : 'Hiện', () => toggleProduct(p, filterLowStock)],
        ['Tồn kho', () => openStockEditor(p, filterLowStock)],
        [`Phân loại (${p.variants.length})`, () => openProductVariants(p)],
        ['Xóa', () => deleteShopProduct(p, filterLowStock)],
      ]) {
        const button = document.createElement('button');
        button.className = 'border rounded px-3 py-1';
        button.textContent = label;
        button.onclick = run;
        actions.append(button);
      }
      card.append(actions);
      container.appendChild(card);
    });
  } catch (err) {
    showToast(err.message, "error");
  }
}

function openEditProduct(product) {
  const input = 'block w-full border rounded p-2';
  const form = shopForm('Sửa sản phẩm', `
    <label class="block">Tên sản phẩm <input class="${input}" name="name" maxlength="255" required></label>
    <label class="block">Mô tả <textarea class="${input}" name="description" rows="3"></textarea></label>
    <div class="grid grid-cols-2 gap-2">
      <label>Giá bán (₫) <input class="${input}" name="price" type="number" min="0.01" step="any" required></label>
      <label>Giá gốc (₫) <input class="${input}" name="original_price" type="number" min="0.01" step="any"></label>
    </div>
    <label class="block">Danh mục <select class="${input}" name="category" required></select></label>
    <label class="block">Danh mục con <select class="${input}" name="category_id"></select></label>
    <label class="block">Đường dẫn ảnh (mỗi dòng một ảnh) <textarea class="${input}" name="images" rows="3"></textarea></label>
  `, async fields => {
    await shopRequest(`/products/${product.id}`, {method: 'PUT', body: {
      name: fields.name.value.trim(),
      description: fields.description.value.trim(),
      price: Number(fields.price.value),
      original_price: fields.original_price.value ? Number(fields.original_price.value) : null,
      category: fields.category.value.trim(),
      category_id: fields.category_id.value ? Number(fields.category_id.value) : null,
      images: fields.images.value.split(/\r?\n/).map(value => value.trim()).filter(Boolean),
    }});
    await loadShopProducts();
    showToast('Đã lưu sản phẩm.', 'success');
  });
  const fields = form.elements;
  for (const key of ['name', 'description', 'price', 'original_price']) {
    fields[key].value = product[key] ?? '';
  }
  fields.images.value = product.images_list.join('\n');
  loadProductCategories(fields.category, fields.category_id, product.category, product.category_id)
    .catch(err => form.querySelector('[role=status]').textContent = err.message);
}

async function toggleProduct(product, lowStock) {
  try {
    await shopRequest(`/products/${product.id}/visibility`, {
      method: 'PATCH', body: {is_visible: !product.is_visible},
    });
    await loadShopProducts(lowStock);
  } catch (err) {
    showToast(err.message, 'error');
  }
}

function openStockEditor(product, lowStock) {
  const input = 'block w-full border rounded p-2';
  const form = shopForm(`Tồn kho · ${product.name}`, `
    ${product.variants.length ? `<label>Phân loại <select class="${input}" name="variant_id"></select></label>` : ''}
    <label class="block">Cách cập nhật <select class="${input}" name="operation">
      <option value="delta">Tăng/giảm (ví dụ -2)</option><option value="stock_quantity">Đặt số lượng mới</option>
    </select></label>
    <label class="block">Số lượng <input class="${input}" name="quantity" type="number" step="1" required></label>
    <label class="block">Lý do <input class="${input}" name="reason" maxlength="1000"></label>
    <div data-history class="text-sm text-slate-600"></div>
  `, async fields => {
    const body = {[fields.operation.value]: Number(fields.quantity.value), reason: fields.reason.value.trim() || null};
    if (fields.variant_id) body.variant_id = Number(fields.variant_id.value);
    await shopRequest(`/products/${product.id}/stock`, {method: 'PATCH', body});
    await loadShopProducts(lowStock);
    showToast('Đã cập nhật tồn kho.', 'success');
  });
  const fields = form.elements;
  fields.variant_id?.replaceChildren(...product.variants.map(v => new Option(`${v.name} · còn ${v.stock}`, v.id)));
  fields.operation.onchange = () => fields.quantity.min = fields.operation.value === 'delta' ? '-2147483647' : '0';
  fields.operation.onchange();
  const history = form.querySelector('[data-history]');
  shopRequest(`/products/${product.id}/stock-history`).then(rows => {
    if (!rows.length) return;
    history.innerHTML = `<strong>Lịch sử điều chỉnh gần đây</strong><ul>${rows.slice(0, 5).map(row =>
      `<li>${row.delta > 0 ? '+' : ''}${Number(row.delta)} · ${escapeText(product.variants.find(v => v.id === row.variant_id)?.name || product.name)} ·
        ${new Date(row.created_at + 'Z').toLocaleString('vi-VN')} ${row.reason ? `· ${escapeText(row.reason)}` : ''}</li>`).join('')}</ul>`;
  }).catch(err => history.textContent = err.message);
}

async function deleteShopProduct(product, lowStock) {
  if (!window.confirm(`Xóa sản phẩm “${product.name}”?`)) return;
  try {
    await shopRequest(`/products/${product.id}`, {method: 'DELETE'});
    await loadShopProducts(lowStock);
    showToast('Đã xóa sản phẩm.', 'success');
  } catch (err) {
    showToast(err.message, 'error');
  }
}

function filterShopLowStock() {
  switchShopTab('products');
  loadShopProducts(true);
}

function switchShopTab(tab) {
  for (const key of ['orders', 'products', 'questions']) {
    document.getElementById(`shop-${key}-section`).classList.toggle('hidden', tab !== key);
    const style = tab === key ? 'bg-indigo-600 text-white shadow' : 'text-slate-600 hover:bg-slate-100';
    document.getElementById(`tab-shop-${key}`).className = `px-4 py-2 font-semibold text-xs rounded-xl ${style}`;
  }
  if (tab === 'orders') loadShopOrders();
  if (tab === 'products') loadShopProducts();
  if (tab === 'questions') loadShopQuestions();
}

async function loadProductCategories(parent, child, selectedParent, selectedChild) {
  const tree = await featureRequest('/api/discovery/category-tree');
  parent.replaceChildren(new Option('Chọn danh mục', ''), ...tree.map(row => new Option(row.name, row.name)));
  if (tree.some(row => row.name === selectedParent)) parent.value = selectedParent;
  const updateChildren = (selected) => {
    const children = tree.find(row => row.name === parent.value)?.children || [];
    child.replaceChildren(new Option('Tự chọn theo tên sản phẩm', ''), ...children.map(row => new Option(row.name, row.id)));
    if (children.some(row => String(row.id) === selected)) child.value = selected;
    child.hidden = !children.length;
  };
  parent.onchange = () => updateChildren('');
  updateChildren(String(selectedChild));
}

async function openAddProductModal() {
  document.getElementById('add-product-modal').classList.remove('hidden');
  const parent = document.getElementById('ap-category');
  const child = document.getElementById('ap-category-child');
  try {
    await loadProductCategories(parent, child, parent.value, child.value);
  } catch (err) {
    showToast(err.message, 'error');
  }
}
function closeAddProductModal() {
  document.getElementById('add-product-modal').classList.add('hidden');
}

async function submitCreateProduct() {
  const name = document.getElementById('ap-name').value.trim();
  const cat = document.getElementById('ap-category').value;
  const child = document.getElementById('ap-category-child').value;
  const price = parseFloat(document.getElementById('ap-price').value);
  const stock = parseInt(document.getElementById('ap-stock').value, 10);
  const desc = document.getElementById('ap-desc').value.trim();
  const imgs = document.getElementById('ap-images').value.trim();

  if (!name || !cat || isNaN(price) || isNaN(stock)) {
    showToast("Vui lòng điền đủ tên, danh mục, giá và tồn kho.", "error");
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
        category_id: child ? Number(child) : null,
        price,
        stock_quantity: stock,
        is_visible: document.getElementById('ap-visible').checked,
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

function openProductVariants(product) {
  const content = featureDialog(`Phân loại · ${product.name}`);
  content.innerHTML = `
    <label class="block text-sm mb-3">Phân loại <select class="border rounded p-1"></select></label>
    <form class="space-y-2">
      <label class="block text-sm">Tên phân loại <input name="name" required maxlength="120" class="w-full border rounded p-1"></label>
      <label class="block text-sm">SKU <input name="sku" required maxlength="80" class="w-full border rounded p-1"></label>
      <label class="block text-sm">Giá (₫) <input name="price" type="number" required min="1" step="any" class="w-full border rounded p-1"></label>
      <label class="block text-sm">Tồn kho <input name="stock" type="number" required min="0" class="w-full border rounded p-1"></label>
      <button class="border rounded bg-slate-100 px-3 py-1">Lưu phân loại</button>
      <p role="status" class="text-sm"></p>
    </form>`;
  const select = content.querySelector('select');
  const form = content.querySelector('form');
  const status = content.querySelector('[role=status]');
  const rows = [...(product.variants || [])];
  const render = (id = '') => {
    select.replaceChildren(new Option('Thêm phân loại', ''), ...rows.map(row => new Option(row.name, row.id)));
    select.value = id;
    select.onchange();
  };
  select.onchange = () => {
    const variant = rows.find(row => String(row.id) === select.value);
    for (const [key, value] of Object.entries(variant || {name: '', sku: '', price: product.price, stock: 0})) {
      const field = form.elements.namedItem(key);
      if (field) field.value = value;
    }
  };
  render();
  form.onsubmit = async event => {
    event.preventDefault();
    const id = select.value;
    const button = form.querySelector('button');
    button.disabled = true;
    const body = Object.fromEntries(new FormData(form));
    body.price = Number(body.price);
    body.stock = Number(body.stock);
    if (id) body.expected_stock = rows.find(row => String(row.id) === id).stock;
    try {
      const row = await featureRequest(`/api/shop/products/${product.id}/variants${id ? '/' + id : ''}`, {
        token: SHOP_TOKEN, method: id ? 'PUT' : 'POST', body
      });
      const index = rows.findIndex(variant => variant.id === row.id);
      if (index < 0) rows.push(row);
      else rows[index] = row;
      render(row.id);
      status.textContent = 'Đã lưu phân loại.';
      loadShopProducts();
    } catch (err) {
      status.textContent = err.message;
    } finally {
      button.disabled = false;
    }
  };
}

async function loadShopQuestions() {
  const container = document.getElementById('shop-questions-section');
  try {
    const questions = await featureRequest('/api/shop/questions', {token: SHOP_TOKEN});
    const labels = {PUBLIC: 'Đã duyệt', PENDING: 'Chờ duyệt', HIDDEN: 'Đã ẩn'};
    container.innerHTML = questions.map(q => `<form class="bg-white rounded-xl border p-3 space-y-2 text-sm" data-id="${Number(q.id)}">
      <p class="font-semibold">${escapeText(q.product_name)}</p>
      <p>${escapeText(q.question)}</p>
      <p class="text-xs text-slate-500">${labels[q.moderation_status] || ''}</p>
      <label class="block">Trả lời<textarea name="answer" required maxlength="2000" class="block w-full border rounded p-2">${escapeText(q.answer || '')}</textarea></label>
      <button class="border rounded px-3 py-1">Lưu câu trả lời</button>
    </form>`).join('') || '<p class="text-sm text-slate-500">Chưa có câu hỏi cho gian hàng.</p>';
    for (const form of container.querySelectorAll('form')) {
      form.onsubmit = async event => {
        event.preventDefault();
        const button = form.querySelector('button');
        button.disabled = true;
        try {
          await featureRequest(`/api/shop/questions/${form.dataset.id}/answer`, {
            token: SHOP_TOKEN, method: 'PUT', body: Object.fromEntries(new FormData(form))
          });
          showToast('Đã lưu câu trả lời.', 'success');
          await loadShopQuestions();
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
