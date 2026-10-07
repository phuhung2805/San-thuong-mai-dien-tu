// Global Application State
const STATE = {
  activeRole: 'Buyer',
  token: null,
  user: null,
  cart: [],
  currentScannerTarget: null, // 'buyer' or 'shipper'
  html5QrScanner: null,
  scannerCameras: [],
  currentCameraIndex: 0,
  isTorchOn: false,
  selectedReviewOrderId: null,
  selectedReviewProductId: null,
  selectedDisputeOrderId: null,
  selectedFailPackageId: null,
  cachedOrders: [],
  revenueChartInstance: null,
  statusChartInstance: null,
  searchDebounceTimer: null,
  currentPage: 1,
  pageSize: 24,
  totalProducts: 0,
  totalPages: 1,
  isLoadingProducts: false
};

// ----------------- Web Audio API Beep Sound Effect -----------------
function playSuccessBeep() {
  try {
    const AudioContext = window.AudioContext || window.webkitAudioContext;
    if (!AudioContext) return;
    const ctx = new AudioContext();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();

    osc.type = "sine";
    osc.frequency.setValueAtTime(880, ctx.currentTime); // 880 Hz (A5 Note)
    gain.gain.setValueAtTime(0.2, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.15);

    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start();
    osc.stop(ctx.currentTime + 0.15);
  } catch (e) {
    // Audio context may require prior user interaction
  }
}

// ----------------- Initialization & Authentication Guard -----------------
document.addEventListener('DOMContentLoaded', async () => {
  if (window.lucide) lucide.createIcons();
  
  // Load saved cart
  const savedCart = localStorage.getItem('escrow_cart_v2');
  if (savedCart) {
    try { STATE.cart = JSON.parse(savedCart); } catch(e){}
  }
  updateCartBadge();

  // Close search suggestions on clicking outside
  document.addEventListener('click', (e) => {
    if (!e.target.closest('#buyer-search-input') && !e.target.closest('#search-suggestions')) {
      hideSuggestions();
    }
  });

  // Initialize auth state
  await initAuth();

  // Always load products for market browsing (guests can freely explore)
  loadBuyerProducts();
});

async function initAuth() {
  const token = localStorage.getItem('escrow_token');
  const userStr = localStorage.getItem('escrow_user');
  
  if (token && userStr) {
    try {
      STATE.token = token;
      STATE.user = JSON.parse(userStr);
      renderHeaderAuthState(true);
      loadBuyerOrders();
      return;
    } catch (e) {
      console.error("Failed to parse cached user", e);
    }
  }

  // Fallback: Verify with /api/auth/me (in case cookie is present)
  try {
    const res = await fetch('/api/auth/me', {
      headers: token ? { 'Authorization': `Bearer ${token}` } : {}
    });
    if (res.ok) {
      const data = await res.json();
      STATE.user = data;
      STATE.token = token || (document.cookie.split('; ').find(row => row.startsWith('access_token='))?.split('=')[1]?.replace('Bearer%20', '').replace('Bearer ', ''));
      localStorage.setItem('escrow_user', JSON.stringify(data));
      if (STATE.token) localStorage.setItem('escrow_token', STATE.token);
      renderHeaderAuthState(true);
      loadBuyerOrders();
      return;
    }
  } catch (err) {
    // Guest mode
  }

  // If not logged in: Guest state
  STATE.token = null;
  STATE.user = null;
  renderHeaderAuthState(false);
}

function renderHeaderAuthState(isLoggedIn) {
  const guestSec = document.getElementById('nav-guest-section');
  const userSec = document.getElementById('nav-user-section');
  const navName = document.getElementById('nav-user-name');
  const navRole = document.getElementById('nav-user-role');
  const dropName = document.getElementById('dropdown-full-name');
  const dropUser = document.getElementById('dropdown-username');

  if (isLoggedIn && STATE.user) {
    if (guestSec) guestSec.classList.add('hidden');
    if (userSec) userSec.classList.remove('hidden');
    if (navName) navName.innerText = STATE.user.full_name || 'Khách hàng';
    if (navRole) navRole.innerText = `${STATE.user.role || 'Buyer'} • ${STATE.user.email || ''}`;
    if (dropName) dropName.innerText = STATE.user.full_name || 'Khách hàng';
    if (dropUser) dropUser.innerText = `@${(STATE.user.email || 'buyer').split('@')[0]}`;
  } else {
    if (guestSec) guestSec.classList.remove('hidden');
    if (userSec) userSec.classList.add('hidden');
    const ordersBadge = document.getElementById('nav-orders-badge');
    if (ordersBadge) ordersBadge.innerText = '0';
  }
  if (window.lucide) lucide.createIcons();
}

function toggleUserDropdown(forceState) {
  const dropdown = document.getElementById('nav-user-dropdown');
  if (!dropdown) return;
  if (forceState !== undefined) {
    if (forceState) dropdown.classList.remove('hidden');
    else dropdown.classList.add('hidden');
  } else {
    dropdown.classList.toggle('hidden');
  }
}
window.toggleUserDropdown = toggleUserDropdown;

document.addEventListener('click', (e) => {
  const userSec = document.getElementById('nav-user-section');
  if (userSec && !userSec.contains(e.target)) {
    toggleUserDropdown(false);
  }
});

async function handleLogout() {
  try {
    await fetch('/api/auth/logout', { method: 'POST' });
  } catch (e) {}
  localStorage.removeItem('escrow_token');
  localStorage.removeItem('escrow_user');
  document.cookie = "access_token=; expires=Thu, 01 Jan 1970 00:00:00 UTC; path=/;";
  STATE.token = null;
  STATE.user = null;
  showToast("Đã đăng xuất tài khoản thành công!", "info");
  renderHeaderAuthState(false);
  switchBuyerTab('market');
  setTimeout(() => {
    window.location.href = '/';
  }, 400);
}
window.handleLogout = handleLogout;

function requireAuth(actionDesc = "thực hiện giao dịch") {
  if (STATE.user && STATE.token) {
    return true;
  }
  openAuthRequiredModal(actionDesc);
  return false;
}
window.requireAuth = requireAuth;

function openAuthRequiredModal(actionDesc) {
  const modal = document.getElementById('auth-required-modal');
  const actionText = document.getElementById('auth-modal-action-text');
  if (actionText && actionDesc) {
    actionText.innerHTML = `Vui lòng đăng nhập để <b>${actionDesc}</b> và được bảo vệ thanh toán an toàn qua Ký quỹ Escrow.`;
  }
  if (modal) modal.classList.remove('hidden');
  if (window.lucide) lucide.createIcons();
}
window.openAuthRequiredModal = openAuthRequiredModal;

function closeAuthRequiredModal() {
  const modal = document.getElementById('auth-required-modal');
  if (modal) modal.classList.add('hidden');
}
window.closeAuthRequiredModal = closeAuthRequiredModal;

function redirectToLogin() {
  const returnUrl = encodeURIComponent(window.location.pathname + window.location.search);
  window.location.href = `/auth/login?redirect=${returnUrl}`;
}
window.redirectToLogin = redirectToLogin;

function redirectToRegister() {
  window.location.href = `/auth/register`;
}
window.redirectToRegister = redirectToRegister;

function handleNavOrdersClick() {
  if (!requireAuth("xem đơn mua và theo dõi ký quỹ")) return;
  switchBuyerTab('orders');
}
window.handleNavOrdersClick = handleNavOrdersClick;

function handleNavCartClick() {
  openCartModal();
}
window.handleNavCartClick = handleNavCartClick;

// ----------------- MODULE 7: DISCOVERY & AUTOCOMPLETE -----------------
function onSearchInputDebounced(query) {
  clearTimeout(STATE.searchDebounceTimer);
  if (!query || query.trim().length < 1) {
    hideSuggestions();
    return;
  }
  STATE.searchDebounceTimer = setTimeout(() => {
    fetchSuggestions(query.trim());
  }, 250);
}

async function fetchSuggestions(query) {
  try {
    const res = await fetch(`/api/discovery/suggestions?q=${encodeURIComponent(query)}`);
    if (!res.ok) return;
    const items = await res.json();
    const dropdown = document.getElementById('search-suggestions');
    dropdown.innerHTML = '';

    if (items.length === 0) {
      hideSuggestions();
      return;
    }

    items.forEach(it => {
      const row = document.createElement('div');
      row.className = "px-3.5 py-2 hover:bg-slate-50 cursor-pointer flex items-center justify-between";
      let icon = it.type === 'shop' ? '🏪' : (it.type === 'category' ? '🏷️' : '🔍');
      row.innerHTML = `
        <span class="text-slate-800 font-medium">${icon} ${it.text}</span>
        <span class="text-[10px] text-slate-400 capitalize">${it.type}</span>
      `;
      row.onclick = () => {
        document.getElementById('buyer-search-input').value = it.text;
        hideSuggestions();
        loadBuyerProducts();
      };
      dropdown.appendChild(row);
    });

    dropdown.classList.remove('hidden');
  } catch (e) {}
}

function hideSuggestions() {
  const dropdown = document.getElementById('search-suggestions');
  if (dropdown) dropdown.classList.add('hidden');
}

function clearPriceFilter() {
  document.getElementById('buyer-min-price').value = '';
  document.getElementById('buyer-max-price').value = '';
  loadBuyerProducts();
}

function switchBuyerTab(tab) {
  const mBtn = document.getElementById('tab-buyer-market');
  const oBtn = document.getElementById('tab-buyer-orders');
  const mSec = document.getElementById('buyer-tab-market');
  const oSec = document.getElementById('buyer-tab-orders');

  if (tab === 'market') {
    if (mBtn) mBtn.className = "px-3.5 py-2 text-xs font-bold rounded-xl bg-indigo-50 text-indigo-700 border border-indigo-200";
    if (oBtn) oBtn.className = "px-3.5 py-2 text-xs font-semibold rounded-xl text-slate-600 hover:bg-slate-100 relative";
    if (mSec) mSec.classList.remove('hidden');
    if (oSec) oSec.classList.add('hidden');
  } else {
    if (oBtn) oBtn.className = "px-3.5 py-2 text-xs font-bold rounded-xl bg-indigo-50 text-indigo-700 border border-indigo-200 relative";
    if (mBtn) mBtn.className = "px-3.5 py-2 text-xs font-semibold rounded-xl text-slate-600 hover:bg-slate-100";
    if (oSec) oSec.classList.remove('hidden');
    if (mSec) mSec.classList.add('hidden');
    loadBuyerOrders();
  }
}

function changePageSize(newSize) {
  STATE.pageSize = parseInt(newSize, 10) || 24;
  loadBuyerProducts(true);
}

async function loadBuyerProducts(resetPage = false, append = false) {
  if (resetPage) {
    STATE.currentPage = 1;
  }
  if (STATE.isLoadingProducts) return;
  STATE.isLoadingProducts = true;

  const q = document.getElementById('buyer-search-input')?.value.trim() || '';
  const cat = document.getElementById('buyer-category-select')?.value || 'ALL';
  const sort = document.getElementById('buyer-sort-select')?.value || 'distance';
  const minP = document.getElementById('buyer-min-price')?.value || '';
  const maxP = document.getElementById('buyer-max-price')?.value || '';

  let url = `/api/discovery/products?buyer_lat=21.0360&buyer_lon=105.7950&sort_by=${sort}&page=${STATE.currentPage}&limit=${STATE.pageSize}`;
  if (q) url += `&q=${encodeURIComponent(q)}`;
  if (cat && cat !== 'ALL') url += `&category=${encodeURIComponent(cat)}`;
  if (minP) url += `&min_price=${minP}`;
  if (maxP) url += `&max_price=${maxP}`;

  const container = document.getElementById('buyer-products-grid');
  const countBadge = document.getElementById('buyer-product-count-badge');
  const btnLoadMore = document.getElementById('btn-load-more');

  if (!append && container) {
    container.innerHTML = `
      <div class="col-span-full py-16 text-center text-slate-400">
        <div class="inline-block animate-spin w-8 h-8 border-4 border-indigo-600 border-t-transparent rounded-full mb-3"></div>
        <div class="text-xs font-semibold">Đang tải sản phẩm từ sàn TMĐT...</div>
      </div>
    `;
  }

  try {
    const res = await fetch(url);
    if (!res.ok) throw new Error("Không thể tải danh sách sản phẩm");

    const totalCountHeader = res.headers.get('X-Total-Count');
    const totalPagesHeader = res.headers.get('X-Total-Pages');
    const products = await res.json();

    if (totalCountHeader) {
      STATE.totalProducts = parseInt(totalCountHeader, 10);
      STATE.totalPages = totalPagesHeader ? parseInt(totalPagesHeader, 10) : Math.max(1, Math.ceil(STATE.totalProducts / STATE.pageSize));
    } else {
      STATE.totalProducts = products.length;
      STATE.totalPages = 1;
    }

    if (countBadge) {
      countBadge.innerText = `${STATE.totalProducts.toLocaleString()} sản phẩm`;
    }

    if (!append && container) {
      container.innerHTML = '';
    }

    if (products.length === 0 && (!append || STATE.currentPage === 1)) {
      if (container) {
        container.innerHTML = `
          <div class="col-span-full text-center py-16 text-slate-400 bg-white rounded-2xl border border-slate-200 p-8">
            <div class="text-4xl mb-3">🔍</div>
            <div class="text-sm font-bold text-slate-700">Không tìm thấy sản phẩm nào phù hợp</div>
            <p class="text-xs text-slate-400 mt-1">Thử thay đổi từ khóa hoặc khoảng giá lọc</p>
            <button onclick="clearPriceFilter()" class="mt-4 px-4 py-2 bg-indigo-50 text-indigo-600 rounded-xl font-bold text-xs hover:bg-indigo-100 transition">
              Đặt lại bộ lọc
            </button>
          </div>
        `;
      }
      renderPaginationControls();
      return;
    }

    products.forEach(p => {
      const card = createProductCardElement(p);
      if (container) container.appendChild(card);
    });

    renderPaginationControls();

    if (btnLoadMore) {
      if (STATE.currentPage >= STATE.totalPages) {
        btnLoadMore.classList.add('hidden');
      } else {
        btnLoadMore.classList.remove('hidden');
        btnLoadMore.innerHTML = `<i data-lucide="chevrons-down" class="w-3.5 h-3.5"></i> Xem thêm sản phẩm`;
      }
    }

    if (window.lucide) lucide.createIcons();
  } catch (err) {
    showToast("Lỗi tải sản phẩm: " + err.message, "error");
    if (container && !append) {
      container.innerHTML = `<div class="col-span-full text-center py-12 text-rose-500 text-xs">Lỗi kết nối máy chủ: ${err.message}</div>`;
    }
  } finally {
    STATE.isLoadingProducts = false;
  }
}

function createProductCardElement(p) {
  const card = document.createElement('div');
  card.className = "bg-white rounded-2xl border border-slate-200 overflow-hidden shadow-sm hover:shadow-md transition-all flex flex-col justify-between group cursor-pointer";
  card.setAttribute("onclick", `openProductDetail('${p.id}')`);
  card.style.cursor = "pointer";
  const displayImg = (p.images_list && p.images_list.length > 0) ? p.images_list[0] : (p.images || 'https://images.unsplash.com/photo-1505740420928-5e560c06d30e?w=500');

  card.innerHTML = `
    <div onclick="openProductDetail('${p.id}')" class="cursor-pointer">
      <div onclick="openProductDetail('${p.id}')" class="h-44 bg-slate-100 relative overflow-hidden cursor-pointer">
        <img onclick="openProductDetail('${p.id}')" src="${displayImg}" alt="${escapeHtml(p.name)}" class="w-full h-full object-cover group-hover:scale-105 transition duration-300 cursor-pointer"
             onerror="this.onerror=null; this.src='data:image/svg+xml,%3Csvg xmlns=\\'http://www.w3.org/2000/svg\\' width=\\'400\\' height=\\'300\\' viewBox=\\'0 0 400 300\\'%3E%3Crect width=\\'400\\' height=\\'300\\' fill=\\'%23f1f5f9\\'/ %3E%3Ctext x=\\'50%25\\' y=\\'50%25\\' dominant-baseline=\\'middle\\' text-anchor=\\'middle\\' font-family=\\'sans-serif\\' font-size=\\'13\\' fill=\\'%2364748b\\'%3E${encodeURIComponent(p.category)}%3C/text%3E%3C/svg%3E';">
        <span class="absolute top-2.5 right-2.5 bg-slate-900/80 backdrop-blur-md text-white px-2.5 py-0.5 rounded-full text-[10px] font-semibold">
          ${p.category}
        </span>
        ${p.distance_km !== null ? `
          <span class="absolute bottom-2.5 left-2.5 bg-indigo-600/90 text-white px-2 py-0.5 rounded-lg text-[10px] font-semibold flex items-center gap-1 shadow">
            📍 ${p.distance_km} km
          </span>
        ` : ''}
      </div>
      <div class="p-3.5 space-y-1.5">
        <div class="flex items-center justify-between text-[11px] text-slate-500 font-medium">
          <span class="flex items-center gap-1 truncate max-w-[130px]"><i data-lucide="store" class="w-3 h-3 text-indigo-500 shrink-0"></i> <span class="truncate">${escapeHtml(p.shop_name || 'Shop')}</span></span>
          <span class="text-amber-500 font-bold shrink-0">⭐ ${p.avg_rating || '5.0'} (${p.review_count || 0})</span>
        </div>
        <h4 onclick="openProductDetail('${p.id}')" class="font-bold text-slate-900 text-xs sm:text-sm leading-snug line-clamp-2 h-9 group-hover:text-indigo-600 transition cursor-pointer">${escapeHtml(p.name)}</h4>
        <div class="text-[11px] text-slate-500 flex items-center justify-between pt-0.5">
          <span>Đã bán: <b class="text-slate-800">${p.sold_count || 0}</b></span>
          <span>Tồn: <b class="${p.low_stock_warning ? 'text-rose-600 font-bold' : 'text-slate-800'}">${p.stock_quantity}</b></span>
        </div>
        ${p.low_stock_warning ? `<span class="inline-block text-[10px] text-rose-600 bg-rose-50 px-2 py-0.5 rounded border border-rose-200 font-semibold">⚠️ Chỉ còn ${p.stock_quantity} sản phẩm!</span>` : ''}
      </div>
    </div>
    <div class="p-3.5 pt-0 border-t border-slate-100 flex items-center justify-between mt-2">
      <div>
        <div class="text-[9px] text-slate-400 uppercase font-semibold">Giá niêm yết</div>
        <div class="text-sm sm:text-base font-extrabold text-indigo-600">${formatCurrency(p.price)}</div>
      </div>
      <div class="flex items-center gap-1.5">
        <!-- 1. Xem chi tiết (mắt) -->
        <button onclick="event.stopPropagation(); openProductDetail('${p.id}')" 
                class="w-8 h-8 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 flex items-center justify-center transition" title="Xem chi tiết">
          <i data-lucide="eye" class="w-3.5 h-3.5"></i>
        </button>
        <!-- 2. Thêm nhanh vào giỏ hàng (icon giỏ hàng nhỏ gọn) -->
        <button onclick="event.stopPropagation(); quickAddToCart(${p.id}, '${escapeHtml(p.name)}', ${p.price}, ${p.shop_id}, '${escapeHtml(p.shop_name || '')}')" 
                class="w-8 h-8 rounded-xl bg-indigo-50 hover:bg-indigo-100 text-indigo-600 flex items-center justify-center transition border border-indigo-100 shadow-sm" title="Thêm vào giỏ hàng">
          <i data-lucide="shopping-cart" class="w-3.5 h-3.5"></i>
        </button>
        <!-- 3. Mua ngay -->
        <button onclick="event.stopPropagation(); quickBuyNow(${p.id}, '${escapeHtml(p.name)}', ${p.price}, ${p.shop_id}, '${escapeHtml(p.shop_name || '')}')" 
                class="px-3 py-1.5 bg-slate-900 hover:bg-slate-800 text-white rounded-xl text-xs font-semibold flex items-center gap-1 transition shadow">
          <i data-lucide="zap" class="w-3.5 h-3.5"></i> Mua
        </button>
      </div>
    </div>
  `;
  return card;
}

function quickAddToCart(productId, name, price, shopId, shopName) {
  if (!requireAuth("thêm sản phẩm vào giỏ hàng")) return;
  addToCart(productId, name, price, shopId, shopName);
}
window.quickAddToCart = quickAddToCart;

function quickBuyNow(productId, name, price, shopId, shopName) {
  if (!requireAuth("mua sản phẩm ngay")) return;
  addToCart(productId, name, price, shopId, shopName);
  openCartModal();
}
window.quickBuyNow = quickBuyNow;

// ----------------- MODULE 7: PRODUCT DETAIL MODAL CONTROLS -----------------
let CURRENT_MODAL_PRODUCT = null;

window.openProductDetail = async function(productId) {
  console.log("Đang mở chi tiết sản phẩm:", productId);
  const modal = document.getElementById('product-detail-modal');
  if (!modal) {
    console.error("Không tìm thấy phần tử #product-detail-modal");
    return;
  }

  const loading = document.getElementById('pdm-loading');
  const content = document.getElementById('pdm-content');
  if (loading) loading.classList.remove('hidden');
  if (content) content.classList.add('hidden');
  modal.classList.remove('hidden');

  try {
    const res = await fetch(`/api/products/${productId}?buyer_lat=21.0360&buyer_lon=105.7950`);
    if (!res.ok) throw new Error("Không thể tải thông tin sản phẩm (Status: " + res.status + ")");

    const data = await res.json();
    CURRENT_MODAL_PRODUCT = data;

    // Populating required fields
    const titleEl = document.getElementById('modal-title') || document.getElementById('pdm-title');
    if (titleEl) titleEl.textContent = data.name;

    const priceEl = document.getElementById('modal-price') || document.getElementById('pdm-price');
    if (priceEl) priceEl.textContent = formatCurrency(data.price);

    const descEl = document.getElementById('modal-description') || document.getElementById('pdm-desc');
    if (descEl) descEl.textContent = data.description || 'Sản phẩm chính hãng với bảo hiểm ký quỹ sàn 100%.';

    const images = (data.images_list && data.images_list.length > 0) ? data.images_list : (data.images ? [data.images] : ['https://images.unsplash.com/photo-1505740420928-5e560c06d30e?w=500']);
    const mainImg = document.getElementById('modal-main-img') || document.getElementById('pdm-main-img');
    if (mainImg) {
      mainImg.src = images[0];
      mainImg.onerror = () => {
        mainImg.src = `data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='400' height='300' viewBox='0 0 400 300'%3E%3Crect width='400' height='300' fill='%23f1f5f9'/%3E%3Ctext x='50%25\\' y='50%25\\' dominant-baseline='middle' text-anchor='middle' font-family='sans-serif' font-size='13' fill='%2364748b'%3E${encodeURIComponent(data.category)}%3C/text%3E%3C/svg%3E`;
      };
    }

    // Populating thumbnails
    const thumbContainer = document.getElementById('pdm-thumbnails');
    if (thumbContainer) {
      thumbContainer.innerHTML = '';
      images.forEach((url, idx) => {
        const btn = document.createElement('button');
        btn.className = `pdm-thumb-btn w-12 h-12 rounded-xl overflow-hidden border-2 bg-slate-100 shrink-0 transition ${idx === 0 ? 'border-indigo-600 ring-2 ring-indigo-600' : 'border-slate-200 hover:border-slate-400'}`;
        btn.onclick = (e) => {
          e.stopPropagation();
          switchModalMainImage(url, btn);
        };
        btn.innerHTML = `<img src="${url}" class="w-full h-full object-cover">`;
        thumbContainer.appendChild(btn);
      });
    }

    // Category & Distance
    const catEl = document.getElementById('pdm-category');
    if (catEl) catEl.innerText = data.category || 'Chung';

    const distEl = document.getElementById('pdm-distance');
    if (distEl) {
      if (data.distance_km !== null && data.distance_km !== undefined) {
        distEl.innerText = `📍 Cách bạn ${data.distance_km} km`;
        distEl.classList.remove('hidden');
      } else {
        distEl.classList.add('hidden');
      }
    }

    // Shop info
    if (data.shop_info) {
      const shopNameEl = document.getElementById('pdm-shop-name');
      if (shopNameEl) shopNameEl.innerText = data.shop_info.shop_name;
      const shopAddrEl = document.getElementById('pdm-shop-addr');
      if (shopAddrEl) shopAddrEl.innerText = data.shop_info.address;
    }

    // Title & Ratings
    const ratingEl = document.getElementById('pdm-rating');
    if (ratingEl) ratingEl.innerText = data.average_rating || '4.9';

    const reviewCountEl = document.getElementById('pdm-review-count');
    if (reviewCountEl) reviewCountEl.innerText = data.review_count || '12';

    const soldEl = document.getElementById('pdm-sold');
    if (soldEl) soldEl.innerText = data.sold_count || 0;

    const stockEl = document.getElementById('pdm-stock');
    if (stockEl) stockEl.innerText = data.stock_quantity;

    const lowStockBadge = document.getElementById('pdm-low-stock-badge');
    if (lowStockBadge) {
      if (data.low_stock_warning || data.stock_quantity <= 5) {
        lowStockBadge.classList.remove('hidden');
      } else {
        lowStockBadge.classList.add('hidden');
      }
    }

    // Reset qty
    const qtyInput = document.getElementById('pdm-qty');
    if (qtyInput) qtyInput.value = 1;

    // Standalone link
    const standaloneLink = document.getElementById('pdm-standalone-link');
    if (standaloneLink) {
      standaloneLink.href = `/product/${data.id}`;
    }

    // Reviews list
    renderModalReviews(data.reviews, data.average_rating, data.review_count);

    if (loading) loading.classList.add('hidden');
    if (content) content.classList.remove('hidden');
    modal.classList.remove('hidden');
    if (window.lucide) lucide.createIcons();
  } catch (err) {
    console.error("Lỗi khi mở modal:", err);
    showToast("Lỗi tải chi tiết: " + err.message, "error");
    closeProductDetail();
  }
};

window.openProductDetailModal = window.openProductDetail;

window.closeProductDetail = function() {
  const modal = document.getElementById('product-detail-modal');
  if (modal) modal.classList.add('hidden');
  CURRENT_MODAL_PRODUCT = null;
};
window.closeProductDetailModal = window.closeProductDetail;

function switchModalMainImage(url, thumbEl) {
  const mainImg = document.getElementById('modal-main-img') || document.getElementById('pdm-main-img');
  if (mainImg) mainImg.src = url;
  document.querySelectorAll('.pdm-thumb-btn').forEach(b => b.classList.remove('border-indigo-600', 'ring-2', 'ring-indigo-600'));
  if (thumbEl) {
    thumbEl.classList.add('border-indigo-600', 'ring-2', 'ring-indigo-600');
  }
}

function changeModalQty(delta) {
  if (!CURRENT_MODAL_PRODUCT) return;
  const input = document.getElementById('pdm-qty');
  let val = parseInt(input.value, 10) || 1;
  val += delta;
  if (val < 1) val = 1;
  const maxStock = Math.max(1, CURRENT_MODAL_PRODUCT.stock_quantity || 1);
  if (val > maxStock) {
    val = maxStock;
    showToast(`Kho chỉ còn ${maxStock} sản phẩm`);
  }
  input.value = val;
}

function renderModalReviews(reviews, avgRating, reviewCount) {
  const countBadge = document.getElementById('pdm-reviews-count-badge');
  if (countBadge) countBadge.innerText = reviewCount || (reviews ? reviews.length : 0);

  const container = document.getElementById('pdm-reviews-list');
  if (!container) return;
  container.innerHTML = '';

  if (!reviews || reviews.length === 0) {
    container.innerHTML = `
      <div class="p-3 bg-slate-50 rounded-xl text-center text-[11px] text-slate-400">
        Chưa có nhận xét cá nhân. Đánh giá chất lượng: <b>${avgRating || 4.9}⭐</b>
      </div>
    `;
    return;
  }

  reviews.forEach(r => {
    const item = document.createElement('div');
    item.className = "bg-slate-50 p-3 rounded-xl border border-slate-100 space-y-1 text-xs";
    let stars = "⭐".repeat(Math.max(1, Math.min(5, r.rating)));
    item.innerHTML = `
      <div class="flex items-center justify-between">
        <div class="flex items-center gap-1.5">
          <span class="font-bold text-slate-900">${r.buyer_name || 'Khách hàng'}</span>
          <span class="text-emerald-700 bg-emerald-100 text-[9px] px-1.5 py-0.2 rounded font-semibold">✓ Đã quét QR nhận hàng</span>
        </div>
        <span class="text-amber-500 font-bold text-[11px]">${stars}</span>
      </div>
      <p class="text-slate-600 text-[11px]">${r.comment || 'Sản phẩm nguyên vẹn, tem QR niêm phong chuẩn.'}</p>
      ${r.media_urls ? `<div class="pt-1"><img src="${r.media_urls}" class="w-12 h-12 rounded-lg object-cover border"></div>` : ''}
    `;
    container.appendChild(item);
  });
}

function handleAddToCartFromModal() {
  if (!CURRENT_MODAL_PRODUCT) return;
  if (!requireAuth("thêm sản phẩm vào giỏ hàng")) return;
  const qty = parseInt(document.getElementById('pdm-qty').value, 10) || 1;
  const p = CURRENT_MODAL_PRODUCT;

  const existing = STATE.cart.find(it => it.product_id === p.id);
  if (existing) {
    existing.quantity += qty;
  } else {
    STATE.cart.push({
      product_id: p.id,
      name: p.name,
      price: p.price,
      shop_id: p.shop_id,
      shop_name: p.shop_info?.shop_name || 'Shop',
      quantity: qty,
      selected: true
    });
  }
  saveCart();
  updateCartBadge();
  showToast(`Đã thêm ${qty} "${p.name}" vào giỏ hàng`, 'success');
}

function handleBuyNowFromModal() {
  if (!CURRENT_MODAL_PRODUCT) return;
  if (!requireAuth("mua sản phẩm ngay")) return;
  handleAddToCartFromModal();
  closeProductDetailModal();
  openCartModal();
}

function renderPaginationControls() {
  const container = document.getElementById('buyer-pagination-container');
  const info = document.getElementById('buyer-pagination-info');
  const btnContainer = document.getElementById('buyer-pagination-buttons');
  if (!container || !info || !btnContainer) return;

  if (STATE.totalProducts === 0) {
    container.classList.add('hidden');
    return;
  }
  container.classList.remove('hidden');

  const startIdx = (STATE.currentPage - 1) * STATE.pageSize + 1;
  const endIdx = Math.min(STATE.currentPage * STATE.pageSize, STATE.totalProducts);
  info.innerText = `Hiển thị ${startIdx.toLocaleString()} - ${endIdx.toLocaleString()} trên ${STATE.totalProducts.toLocaleString()} SP (Trang ${STATE.currentPage}/${STATE.totalPages})`;

  btnContainer.innerHTML = '';

  // Button First
  const btnFirst = document.createElement('button');
  btnFirst.disabled = STATE.currentPage <= 1;
  btnFirst.className = `px-2 py-1 text-xs rounded-lg border font-semibold ${STATE.currentPage <= 1 ? 'opacity-40 cursor-not-allowed bg-slate-50 text-slate-400' : 'bg-white hover:bg-slate-100 text-slate-700'}`;
  btnFirst.innerText = '« Đầu';
  btnFirst.onclick = () => goToPage(1);
  btnContainer.appendChild(btnFirst);

  // Button Prev
  const btnPrev = document.createElement('button');
  btnPrev.disabled = STATE.currentPage <= 1;
  btnPrev.className = `px-2.5 py-1 text-xs rounded-lg border font-semibold ${STATE.currentPage <= 1 ? 'opacity-40 cursor-not-allowed bg-slate-50 text-slate-400' : 'bg-white hover:bg-slate-100 text-slate-700'}`;
  btnPrev.innerText = '‹ Trước';
  btnPrev.onclick = () => goToPage(STATE.currentPage - 1);
  btnContainer.appendChild(btnPrev);

  // Page Numbers: window around current page
  let startP = Math.max(1, STATE.currentPage - 2);
  let endP = Math.min(STATE.totalPages, STATE.currentPage + 2);
  if (startP > 1) {
    btnContainer.appendChild(createPageNumberBtn(1));
    if (startP > 2) {
      const dots = document.createElement('span');
      dots.className = "text-slate-400 text-xs px-1";
      dots.innerText = '...';
      btnContainer.appendChild(dots);
    }
  }

  for (let p = startP; p <= endP; p++) {
    btnContainer.appendChild(createPageNumberBtn(p));
  }

  if (endP < STATE.totalPages) {
    if (endP < STATE.totalPages - 1) {
      const dots = document.createElement('span');
      dots.className = "text-slate-400 text-xs px-1";
      dots.innerText = '...';
      btnContainer.appendChild(dots);
    }
    btnContainer.appendChild(createPageNumberBtn(STATE.totalPages));
  }

  // Button Next
  const btnNext = document.createElement('button');
  btnNext.disabled = STATE.currentPage >= STATE.totalPages;
  btnNext.className = `px-2.5 py-1 text-xs rounded-lg border font-semibold ${STATE.currentPage >= STATE.totalPages ? 'opacity-40 cursor-not-allowed bg-slate-50 text-slate-400' : 'bg-white hover:bg-slate-100 text-slate-700'}`;
  btnNext.innerText = 'Sau ›';
  btnNext.onclick = () => goToPage(STATE.currentPage + 1);
  btnContainer.appendChild(btnNext);

  // Button Last
  const btnLast = document.createElement('button');
  btnLast.disabled = STATE.currentPage >= STATE.totalPages;
  btnLast.className = `px-2 py-1 text-xs rounded-lg border font-semibold ${STATE.currentPage >= STATE.totalPages ? 'opacity-40 cursor-not-allowed bg-slate-50 text-slate-400' : 'bg-white hover:bg-slate-100 text-slate-700'}`;
  btnLast.innerText = 'Cuối »';
  btnLast.onclick = () => goToPage(STATE.totalPages);
  btnContainer.appendChild(btnLast);
}

function createPageNumberBtn(p) {
  const btn = document.createElement('button');
  const isActive = (p === STATE.currentPage);
  btn.className = `w-7 h-7 flex items-center justify-center text-xs rounded-lg font-bold transition ${isActive ? 'bg-indigo-600 text-white shadow-sm' : 'bg-white hover:bg-slate-100 text-slate-700 border border-slate-200'}`;
  btn.innerText = p;
  btn.onclick = () => goToPage(p);
  return btn;
}

function goToPage(p) {
  if (p < 1 || p > STATE.totalPages || p === STATE.currentPage) return;
  STATE.currentPage = p;
  loadBuyerProducts(false, false);
  const el = document.getElementById('buyer-tab-market');
  if (el) el.scrollIntoView({ behavior: 'smooth' });
}

function loadMoreProducts() {
  if (STATE.currentPage >= STATE.totalPages) return;
  STATE.currentPage += 1;
  loadBuyerProducts(false, true);
}

// ----------------- MODULE 5: CART WITH CHECKBOXES & SHOP SPLIT -----------------
function addToCart(productId, name, price, shopId, shopName) {
  const existing = STATE.cart.find(it => it.product_id === productId);
  if (existing) {
    existing.quantity += 1;
  } else {
    STATE.cart.push({
      product_id: productId,
      name: name,
      price: price,
      shop_id: shopId,
      shop_name: shopName,
      quantity: 1,
      selected: true // Default checked
    });
  }
  saveCart();
  updateCartBadge();
  showToast(`Đã thêm "${name}" vào giỏ hàng`, 'success');
}

function saveCart() {
  localStorage.setItem('escrow_cart_v2', JSON.stringify(STATE.cart));
}

function updateCartBadge() {
  const count = STATE.cart.reduce((sum, it) => sum + it.quantity, 0);
  const badge = document.getElementById('cart-item-count');
  if (badge) badge.innerText = count;
  const navBadge = document.getElementById('nav-cart-badge');
  if (navBadge) navBadge.innerText = count;
  const buyerBadge = document.getElementById('buyer-cart-badge');
  if (buyerBadge) buyerBadge.innerText = count;
}

function openCartModal() {
  const modal = document.getElementById('cart-modal');
  const container = document.getElementById('cart-items-container');
  const breakdownContainer = document.getElementById('cart-shop-breakdown');
  container.innerHTML = '';
  breakdownContainer.innerHTML = '';

  if (STATE.cart.length === 0) {
    container.innerHTML = `<div class="text-center py-6 text-slate-400 text-xs">Giỏ hàng của bạn đang trống</div>`;
    breakdownContainer.innerHTML = `<div>Tổng cộng: <b>0 đ</b></div>`;
    modal.classList.remove('hidden');
    return;
  }

  // Render items with checkboxes
  STATE.cart.forEach((it, idx) => {
    const row = document.createElement('div');
    row.className = "flex items-center gap-3 p-2 bg-slate-50 rounded-xl border border-slate-200 text-xs";
    row.innerHTML = `
      <input type="checkbox" ${it.selected ? 'checked' : ''} onchange="toggleCartItemSelected(${idx}, this.checked)" class="w-4 h-4 rounded text-indigo-600">
      <div class="flex-1">
        <div class="font-bold text-slate-900">${it.name}</div>
        <div class="text-[11px] text-slate-500 font-medium">${it.shop_name} • ${formatCurrency(it.price)} x ${it.quantity}</div>
      </div>
      <div class="text-right">
        <div class="font-extrabold text-slate-900">${formatCurrency(it.price * it.quantity)}</div>
        <button onclick="removeFromCart(${idx})" class="text-rose-500 hover:text-rose-700 text-[11px] font-bold mt-0.5">Xóa</button>
      </div>
    `;
    container.appendChild(row);
  });

  // Calculate breakdown grouped by shop
  renderCartShopBreakdown();
  modal.classList.remove('hidden');
  if (window.lucide) lucide.createIcons();
}

function toggleCartItemSelected(idx, checked) {
  STATE.cart[idx].selected = checked;
  saveCart();
  renderCartShopBreakdown();
}

function renderCartShopBreakdown() {
  const breakdownContainer = document.getElementById('cart-shop-breakdown');
  breakdownContainer.innerHTML = '';

  const selectedItems = STATE.cart.filter(it => it.selected);
  if (selectedItems.length === 0) {
    breakdownContainer.innerHTML = `<div class="text-slate-400 text-center py-2">Chưa chọn món hàng nào để thanh toán</div>`;
    return;
  }

  // Group by shop
  const shopMap = {};
  selectedItems.forEach(it => {
    if (!shopMap[it.shop_id]) {
      shopMap[it.shop_id] = { shop_name: it.shop_name, subtotal: 0, items: [] };
    }
    shopMap[it.shop_id].subtotal += it.price * it.quantity;
    shopMap[it.shop_id].items.push(it);
  });

  let grandTotal = 0;
  const header = document.createElement('div');
  header.className = "font-bold text-slate-800 border-b pb-1 mb-1";
  header.innerText = `Phân Tách Kiện Hàng Theo Từng Gian Hàng (${Object.keys(shopMap).length} Shop):`;
  breakdownContainer.appendChild(header);

  Object.values(shopMap).forEach(s => {
    const estShip = 20000; // Estimated 20,000 VND per shop sub-order
    const shopTotal = s.subtotal + estShip;
    grandTotal += shopTotal;

    const row = document.createElement('div');
    row.className = "flex justify-between items-center text-slate-600 py-0.5";
    row.innerHTML = `
      <span>• <b>${s.shop_name}</b> (Tiền hàng: ${formatCurrency(s.subtotal)} + Ship ước tính: ${formatCurrency(estShip)}):</span>
      <span class="font-bold text-slate-900">${formatCurrency(shopTotal)}</span>
    `;
    breakdownContainer.appendChild(row);
  });

  const totalRow = document.createElement('div');
  totalRow.className = "border-t pt-1.5 flex justify-between font-extrabold text-sm text-slate-900 mt-1";
  totalRow.innerHTML = `
    <span>TỔNG THANH TOÁN KÝ QUÝ:</span>
    <span class="text-indigo-600 text-base">${formatCurrency(grandTotal)}</span>
  `;
  breakdownContainer.appendChild(totalRow);
}

function closeCartModal() {
  document.getElementById('cart-modal').classList.add('hidden');
}

function removeFromCart(idx) {
  STATE.cart.splice(idx, 1);
  saveCart();
  updateCartBadge();
  openCartModal();
}

// ----------------- CHECKOUT & PAYMENT MODAL -----------------
async function submitCheckout() {
  if (!requireAuth("thanh toán và đặt hàng")) return;
  const selectedItems = STATE.cart.filter(it => it.selected);
  if (selectedItems.length === 0) {
    showToast("Vui lòng tích chọn ít nhất 1 sản phẩm để thanh toán", "error");
    return;
  }

  const addr = document.getElementById('checkout-address').value.trim();
  const phone = document.getElementById('checkout-phone').value.trim();
  const payMethod = document.getElementById('checkout-payment-method').value;

  if (!addr || !phone) {
    showToast("Vui lòng điền đủ địa chỉ và số điện thoại", "error");
    return;
  }

  // If Momo or VNPAY, show realistic payment modal first
  if (payMethod === 'VNPAY_ESCROW' || payMethod === 'MOMO_ESCROW') {
    closeCartModal();
    openMockPaymentModal(selectedItems, addr, phone, payMethod);
    return;
  }

  // Otherwise direct submit (WALLET_ESCROW or COD)
  await executeCheckoutRequest(selectedItems, addr, phone, payMethod);
}

async function executeCheckoutRequest(items, addr, phone, payMethod) {
  const payload = {
    items: items.map(it => ({ product_id: it.product_id, quantity: it.quantity })),
    shipping_address: addr,
    phone: phone,
    buyer_latitude: 21.0360,
    buyer_longitude: 105.7950,
    payment_method: payMethod
  };

  try {
    const res = await fetch('/api/orders/checkout', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${STATE.token}`
      },
      body: JSON.stringify(payload)
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || "Checkout thất bại");
    }

    const data = await res.json();
    closeCartModal();
    // Remove purchased items from cart
    STATE.cart = STATE.cart.filter(it => !it.selected);
    saveCart();
    updateCartBadge();

    showToast(data.message, "success");
    switchBuyerTab('orders');
  } catch (err) {
    showToast("Lỗi thanh toán: " + err.message, "error");
  }
}

async function openMockPaymentModal(items, addr, phone, payMethod) {
  const modal = document.getElementById('mock-payment-modal');
  const subtotal = items.reduce((sum, it) => sum + (it.price * it.quantity), 0);
  const totalAmount = subtotal + (items.length * 20000);

  document.getElementById('mock-pay-title').innerText = payMethod === 'VNPAY_ESCROW' ? 'Cổng Thanh Toán VNPAY-QR' : 'Cổng Thanh Toán Momo Escrow';
  document.getElementById('mock-pay-amount').innerText = formatCurrency(totalAmount);
  document.getElementById('mock-pay-ref').innerText = `ESCROW-${Date.now().toString().slice(-6)}`;

  // Store for confirmation
  STATE.pendingPaymentParams = { items, addr, phone, payMethod };

  // Fetch dynamic payment QR image from backend
  try {
    const res = await fetch(`/api/escrow/mock-qr-payment?amount=${totalAmount}&payment_method=${payMethod}&order_ref=ESCROW-${Date.now()}`);
    if (res.ok) {
      const qrData = await res.json();
      document.getElementById('mock-pay-qr-img').src = qrData.qr_image_base64;
    }
  } catch(e){}

  modal.classList.remove('hidden');
}

function closeMockPaymentModal() {
  document.getElementById('mock-payment-modal').classList.add('hidden');
}

async function confirmMockPaymentDone() {
  closeMockPaymentModal();
  if (STATE.pendingPaymentParams) {
    const { items, addr, phone, payMethod } = STATE.pendingPaymentParams;
    await executeCheckoutRequest(items, addr, phone, payMethod);
    STATE.pendingPaymentParams = null;
  }
}

// ----------------- MODULE 4 & 5: BUYER ORDERS & TIMELINE -----------------
async function loadBuyerOrders() {
  try {
    const res = await fetch('/api/buyer/orders', {
      headers: { 'Authorization': `Bearer ${STATE.token}` }
    });
    const orders = await res.json();
    STATE.cachedOrders = orders;
    
    const countBadge = document.getElementById('buyer-orders-badge');
    if (countBadge) countBadge.innerText = orders.length;

    const container = document.getElementById('buyer-orders-list');
    container.innerHTML = '';

    if (orders.length === 0) {
      container.innerHTML = `<div class="bg-white p-8 rounded-2xl border text-center text-slate-400 text-xs">Bạn chưa có đơn hàng nào</div>`;
      return;
    }

    orders.forEach(ord => {
      const item = document.createElement('div');
      item.className = "bg-white p-5 rounded-2xl border border-slate-200 shadow-sm space-y-4";
      
      let statusBadge = '';
      if (ord.status === 'PENDING') statusBadge = `<span class="badge-pending px-2.5 py-1 rounded-full text-xs font-bold">Chờ Thanh Toán</span>`;
      else if (ord.status === 'PAID_ESCROW') statusBadge = `<span class="bg-indigo-100 text-indigo-800 border border-indigo-200 px-2.5 py-1 rounded-full text-xs font-bold">🛡️ Ký Quỹ Escrow Tạm Giữ</span>`;
      else if (ord.status === 'PACKED') statusBadge = `<span class="badge-packed px-2.5 py-1 rounded-full text-xs font-bold">📦 Đã Đóng Gói Tem QR</span>`;
      else if (ord.status === 'IN_TRANSIT') statusBadge = `<span class="badge-transit px-2.5 py-1 rounded-full text-xs font-bold">🚚 Đang Đi Giao</span>`;
      else if (ord.status === 'DELIVERED_VERIFIED') statusBadge = `<span class="badge-verified px-2.5 py-1 rounded-full text-xs font-bold">✅ ĐÃ XÁC THỰC CHÍNH HÃNG</span>`;
      else if (ord.status === 'DELIVERY_FAILED') statusBadge = `<span class="badge-failed px-2.5 py-1 rounded-full text-xs font-bold">❌ Giao Thất Bại</span>`;
      else if (ord.status === 'DISPUTED') statusBadge = `<span class="badge-disputed px-2.5 py-1 rounded-full text-xs font-bold">⚠️ Đang Khiếu Nại</span>`;
      else if (ord.status === 'CANCELLED') statusBadge = `<span class="badge-cancelled px-2.5 py-1 rounded-full text-xs font-bold">Đã Hủy & Hoàn Tiền</span>`;

      // Timeline Steps
      const steps = [
        { label: "Đặt Hàng", active: true },
        { label: "Ký Quỹ Tạm Giữ", active: ['PAID_ESCROW', 'PACKED', 'IN_TRANSIT', 'DELIVERED_VERIFIED'].includes(ord.status) },
        { label: "Đóng Tem QR", active: ['PACKED', 'IN_TRANSIT', 'DELIVERED_VERIFIED'].includes(ord.status) },
        { label: "Đang Giao", active: ['IN_TRANSIT', 'DELIVERED_VERIFIED'].includes(ord.status) },
        { label: "Quét QR Nhận Hàng", active: ord.status === 'DELIVERED_VERIFIED' }
      ];

      const stepsHtml = steps.map((s, idx) => `
        <div class="flex-1 flex flex-col items-center">
          <div class="w-6 h-6 rounded-full flex items-center justify-center text-[10px] font-bold ${s.active ? 'bg-emerald-600 text-white' : 'bg-slate-200 text-slate-500'}">
            ${s.active ? '✓' : idx + 1}
          </div>
          <span class="text-[10px] font-medium mt-1 text-center ${s.active ? 'text-slate-900 font-bold' : 'text-slate-400'}">${s.label}</span>
        </div>
      `).join('');

      item.innerHTML = `
        <div class="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-2 border-b pb-3">
          <div>
            <div class="flex items-center gap-2">
              <span class="font-mono font-bold text-slate-900 text-sm">Đơn Hàng #${ord.id}</span>
              <span class="text-xs text-slate-500">• ${ord.shop_name}</span>
            </div>
            <div class="text-[11px] text-slate-400">Ngày đặt: ${new Date(ord.created_at).toLocaleString('vi-VN')}</div>
          </div>
          <div class="flex items-center gap-2">
            ${statusBadge}
            <button onclick="openOrderHistoryModal(${ord.id})" class="text-[11px] text-indigo-600 hover:underline font-semibold flex items-center gap-0.5">
              <i data-lucide="history" class="w-3 h-3"></i> Nhật Ký Vòng Đời
            </button>
          </div>
        </div>

        <!-- 5-Step Visual State Indicator -->
        <div class="flex items-center justify-between py-2 border-b border-slate-100">
          ${stepsHtml}
        </div>

        <div class="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
          <div>
            <div class="text-slate-500 font-medium mb-1">Sản phẩm:</div>
            <div class="space-y-1">
              ${ord.items.map(it => `
                <div class="flex justify-between text-slate-800">
                  <span>${it.product_name} x${it.quantity}</span>
                  <span class="font-semibold">${formatCurrency(it.unit_price * it.quantity)}</span>
                </div>
              `).join('')}
            </div>
            <div class="pt-2 mt-2 border-t flex justify-between font-bold text-slate-900">
              <span>Tổng thanh toán (gồm ship):</span>
              <span class="text-indigo-600">${formatCurrency(ord.final_amount)}</span>
            </div>
          </div>

          <div class="bg-slate-50 p-3 rounded-xl border border-slate-200 space-y-1 text-[11px]">
            <div class="font-bold text-slate-700 flex items-center justify-between">
              <span>Bảo Vệ Người Nhận & Ký Quỹ</span>
              <span class="text-[10px] text-emerald-600 font-bold">🔒 Đã che bảo mật</span>
            </div>
            <div class="text-slate-600">SĐT nhận: <span class="font-mono text-indigo-600 font-bold">${ord.masked_phone || '091****005'}</span></div>
            <div class="text-slate-600">Địa chỉ giao: <span class="text-slate-800">${ord.shipping_address}</span></div>
            <div class="text-slate-600">Hình thức: <span class="font-bold text-emerald-600">${ord.payment_method}</span></div>
            ${ord.package && ord.package.failed_reason ? `
              <div class="text-rose-600 font-bold bg-rose-50 p-1.5 rounded border border-rose-200 mt-1">
                Lý do giao thất bại: ${ord.package.failed_reason}
              </div>
            ` : ''}
          </div>
        </div>

        <!-- Action Bar for Buyer -->
        <div class="pt-2 flex flex-wrap items-center justify-end gap-2 border-t">
          ${ord.status === 'IN_TRANSIT' ? `
            <button onclick="triggerDirectVerification(${ord.id}, '${ord.package ? ord.package.qr_code_data : ''}')" 
                    class="px-4 py-2 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl text-xs font-bold flex items-center gap-1.5 shadow">
              <i data-lucide="qr-code" class="w-4 h-4"></i> Xác Thực Nhận Hàng & Giải Ngân Tiền Cho Shop
            </button>
          ` : ''}

          ${['PENDING', 'PAID_ESCROW', 'PACKED'].includes(ord.status) ? `
            <button onclick="cancelBuyerOrder(${ord.id})" 
                    class="px-3.5 py-1.5 bg-slate-100 hover:bg-slate-200 text-rose-600 rounded-xl text-xs font-semibold flex items-center gap-1 border">
              Hủy Đơn & Hoàn Tiền Ký Quỹ
            </button>
          ` : ''}

          ${ord.status === 'DELIVERED_VERIFIED' ? `
            <button onclick="openReviewModal(${ord.id}, ${ord.items[0]?.product_id || 1})" 
                    class="px-3.5 py-1.5 bg-amber-500 hover:bg-amber-600 text-white rounded-xl text-xs font-semibold flex items-center gap-1 shadow">
              <i data-lucide="star" class="w-3.5 h-3.5"></i> Đánh Giá Sản Phẩm
            </button>
          ` : ''}

          ${['IN_TRANSIT', 'DELIVERED_VERIFIED'].includes(ord.status) ? `
            <button onclick="openDisputeModal(${ord.id})" 
                    class="px-3.5 py-1.5 bg-rose-50 text-rose-600 hover:bg-rose-100 rounded-xl text-xs font-semibold flex items-center gap-1 border border-rose-200">
              <i data-lucide="alert-circle" class="w-3.5 h-3.5"></i> Khiếu Nại Tráo Hàng / Hỏng Tem
            </button>
          ` : ''}
        </div>
      `;
      container.appendChild(item);
    });

    if (window.lucide) lucide.createIcons();
  } catch (err) {
    showToast("Lỗi tải đơn hàng: " + err.message, "error");
  }
}

async function cancelBuyerOrder(orderId) {
  if (!confirm("Bạn có chắc chắn muốn hủy đơn hàng này? Tiền ký quỹ sẽ được tự động hoàn lại cho bạn.")) return;
  try {
    const res = await fetch(`/api/orders/${orderId}/cancel`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${STATE.token}`
      },
      body: JSON.stringify({ reason: "Người mua chủ động hủy trước khi xuất kho" })
    });
    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || "Không thể hủy đơn");
    }
    const data = await res.json();
    showToast(data.message, "success");
    loadBuyerOrders();
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function openOrderHistoryModal(orderId) {
  try {
    const res = await fetch(`/api/orders/${orderId}/history`, {
      headers: { 'Authorization': `Bearer ${STATE.token}` }
    });
    if (!res.ok) return;
    const history = await res.json();
    const container = document.getElementById('order-history-timeline');
    container.innerHTML = '';

    if (history.length === 0) {
      container.innerHTML = `<div class="text-center text-slate-400 py-4">Chưa có lịch sử trạng thái</div>`;
    } else {
      history.forEach(h => {
        const item = document.createElement('div');
        item.className = "flex gap-3 relative pb-2";
        item.innerHTML = `
          <div class="w-3 h-3 rounded-full bg-indigo-600 mt-1 shrink-0"></div>
          <div>
            <div class="font-bold text-slate-900">${h.new_status}</div>
            <div class="text-slate-600 text-[11px]">${h.notes || 'Cập nhật trạng thái'}</div>
            <div class="text-slate-400 text-[10px]">${new Date(h.created_at).toLocaleString('vi-VN')}</div>
          </div>
        `;
        container.appendChild(item);
      });
    }

    document.getElementById('order-history-modal').classList.remove('hidden');
    if (window.lucide) lucide.createIcons();
  } catch(e){}
}

function closeOrderHistoryModal() {
  document.getElementById('order-history-modal').classList.add('hidden');
}

// ----------------- MODULE 2 & 6: SHOP LOGIC & WALLET LEDGER -----------------
function switchShopTab(tab) {
  const oBtn = document.getElementById('tab-shop-orders');
  const pBtn = document.getElementById('tab-shop-products');
  const oSec = document.getElementById('shop-tab-orders');
  const pSec = document.getElementById('shop-tab-products');

  if (tab === 'orders') {
    oBtn.className = "px-4 py-2 font-bold text-xs rounded-xl bg-indigo-600 text-white shadow";
    pBtn.className = "px-4 py-2 font-semibold text-xs rounded-xl text-slate-600 hover:bg-slate-100";
    oSec.classList.remove('hidden');
    pSec.classList.add('hidden');
  } else {
    pBtn.className = "px-4 py-2 font-bold text-xs rounded-xl bg-indigo-600 text-white shadow";
    oBtn.className = "px-4 py-2 font-semibold text-xs rounded-xl text-slate-600 hover:bg-slate-100";
    pSec.classList.remove('hidden');
    oSec.classList.add('hidden');
    loadShopProducts();
  }
}

async function loadShopData() {
  try {
    const resProfile = await fetch('/api/shop/profile', {
      headers: { 'Authorization': `Bearer ${STATE.token}` }
    });
    if (resProfile.ok) {
      const p = await resProfile.json();
      document.getElementById('shop-name-display').innerText = p.shop_name;
      document.getElementById('shop-address-display').innerText = p.address;
      document.getElementById('shop-wallet-balance').innerText = formatCurrency(p.wallet_balance);
      document.getElementById('shop-commission-rate').innerText = `${Math.round(p.commission_rate * 100)}%`;
    }

    // Orders
    const resOrders = await fetch('/api/shop/orders', {
      headers: { 'Authorization': `Bearer ${STATE.token}` }
    });
    const orders = await resOrders.json();
    const container = document.getElementById('shop-orders-list');
    container.innerHTML = '';

    if (orders.length === 0) {
      container.innerHTML = `<div class="bg-white p-8 rounded-2xl border text-center text-slate-400 text-xs">Chưa có đơn hàng nào</div>`;
    } else {
      orders.forEach(ord => {
        const card = document.createElement('div');
        card.className = "bg-white p-4 rounded-2xl border border-slate-200 shadow-sm space-y-2 text-xs";
        const isPacked = ord.status !== 'PENDING' && ord.status !== 'PAID_ESCROW';

        card.innerHTML = `
          <div class="flex justify-between items-center border-b pb-2">
            <div>
              <span class="font-mono font-bold text-slate-900">Đơn Hàng #${ord.id}</span>
              <span class="text-slate-500">• Trạng thái: <b class="text-indigo-600">${ord.status}</b></span>
            </div>
            <div class="text-right">
              <div class="font-extrabold text-slate-900">${formatCurrency(ord.final_amount)}</div>
              <div class="text-[10px] text-slate-400">Ký Quỹ: ${ord.payment_method}</div>
            </div>
          </div>
          <div class="grid grid-cols-1 md:grid-cols-2 gap-2 text-[11px]">
            <div>
              <div class="text-slate-500 font-medium">Chi tiết hàng xuất kho:</div>
              <div class="mt-0.5 space-y-0.5">
                ${ord.items.map(it => `<div>• Sản phẩm #${it.product_id} (SL: ${it.quantity})</div>`).join('')}
              </div>
              <div class="mt-1 text-slate-600">Địa chỉ: <span class="font-medium">${ord.shipping_address}</span></div>
            </div>
            <div class="flex flex-col justify-end items-end gap-1.5">
              ${!isPacked ? `
                <button onclick="packOrder(${ord.id})" 
                        class="px-3.5 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-xl text-xs font-bold flex items-center gap-1.5 shadow">
                  <i data-lucide="package" class="w-3.5 h-3.5"></i> Đóng Gói & Xuất Tem QR Niêm Phong
                </button>
              ` : `
                <div class="flex items-center gap-2">
                  <span class="text-[11px] font-bold text-emerald-600 bg-emerald-50 px-2.5 py-1 rounded-lg border border-emerald-200">
                    ✓ Đã niêm phong tem QR
                  </span>
                  <button onclick="viewWaybill(${ord.id})" class="px-3 py-1.5 bg-slate-900 text-white rounded-xl text-xs font-semibold flex items-center gap-1 shadow">
                    <i data-lucide="printer" class="w-3 h-3"></i> Xem & In Tem Vận Đơn A6
                  </button>
                </div>
              `}
            </div>
          </div>
        `;
        container.appendChild(card);
      });
    }

    // Check low stock products
    checkShopLowStockAlert();
    if (window.lucide) lucide.createIcons();
  } catch(err){}
}

async function checkShopLowStockAlert() {
  try {
    const res = await fetch('/api/shop/products?low_stock_only=true', {
      headers: { 'Authorization': `Bearer ${STATE.token}` }
    });
    if (res.ok) {
      const items = await res.json();
      const banner = document.getElementById('shop-low-stock-banner');
      if (items.length > 0) {
        banner.classList.remove('hidden');
      } else {
        banner.classList.add('hidden');
      }
    }
  } catch(e){}
}

function filterShopLowStock() {
  switchShopTab('products');
  loadShopProducts(true);
}

async function loadShopProducts(lowStockOnly = false) {
  try {
    const btnAll = document.getElementById('btn-shop-prod-all');
    const btnLow = document.getElementById('btn-shop-prod-low');
    if (lowStockOnly) {
      btnLow.className = "px-3 py-1 rounded-lg bg-indigo-50 text-indigo-700 font-bold border";
      btnAll.className = "px-3 py-1 rounded-lg bg-slate-100 text-slate-600 hover:bg-slate-200";
    } else {
      btnAll.className = "px-3 py-1 rounded-lg bg-indigo-50 text-indigo-700 font-bold border";
      btnLow.className = "px-3 py-1 rounded-lg bg-slate-100 text-slate-600 hover:bg-slate-200";
    }

    const url = `/api/shop/products${lowStockOnly ? '?low_stock_only=true' : ''}`;
    const res = await fetch(url, { headers: { 'Authorization': `Bearer ${STATE.token}` } });
    const prods = await res.json();
    const container = document.getElementById('shop-products-list');
    container.innerHTML = '';

    prods.forEach(p => {
      const card = document.createElement('div');
      card.className = "bg-white p-3.5 rounded-2xl border border-slate-200 shadow-sm space-y-2 text-xs";
      const displayImg = (p.images_list && p.images_list.length > 0) ? p.images_list[0] : (p.images || 'https://images.unsplash.com/photo-1505740420928-5e560c06d30e?w=500');

      card.innerHTML = `
        <div class="h-32 bg-slate-100 rounded-xl overflow-hidden relative">
          <img src="${displayImg}" class="w-full h-full object-cover">
          ${p.low_stock_warning ? `
            <span class="absolute top-2 left-2 bg-rose-600 text-white font-bold text-[9px] px-2 py-0.5 rounded shadow">
              ⚠️ TỒN &le; 5
            </span>
          ` : ''}
        </div>
        <div class="font-bold text-slate-900 truncate">${p.name}</div>
        <div class="flex justify-between text-slate-500">
          <span>Tồn: <b class="${p.low_stock_warning ? 'text-rose-600 font-bold' : 'text-slate-900'}">${p.stock_quantity}</b> (Bán: ${p.sold_count})</span>
          <span class="font-extrabold text-indigo-600">${formatCurrency(p.price)}</span>
        </div>
      `;
      container.appendChild(card);
    });
  } catch(e){}
}

async function packOrder(orderId) {
  try {
    const res = await fetch(`/api/shop/orders/${orderId}/pack`, {
      method: 'POST',
      headers: { 'Authorization': `Bearer ${STATE.token}` }
    });
    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || "Đóng gói thất bại");
    }
    showToast("Đã đóng gói thành công và mã hóa tem QR!", "success");
    loadShopData();
    viewWaybill(orderId);
  } catch (err) {
    showToast("Lỗi: " + err.message, "error");
  }
}

async function viewWaybill(orderId) {
  try {
    const res = await fetch(`/api/discovery/waybill/${orderId}`);
    if (!res.ok) throw new Error("Không thể tải thông tin vận đơn");
    const wb = await res.json();

    document.getElementById('wb-code').innerText = wb.waybill_id;
    document.getElementById('wb-shop-name').innerText = wb.sender.shop_name;
    document.getElementById('wb-shop-addr').innerText = wb.sender.address;

    document.getElementById('wb-buyer-name').innerText = wb.recipient.name;
    document.getElementById('wb-buyer-phone').innerText = wb.recipient.masked_phone;
    document.getElementById('wb-buyer-addr').innerText = wb.recipient.masked_address;

    document.getElementById('wb-qr-img').src = wb.anti_tamper_qr.qr_image_base64 || '';
    document.getElementById('wb-hash').innerText = `HMAC-SIG: ${wb.anti_tamper_qr.security_hash || 'N/A'}`;
    document.getElementById('wb-amount').innerText = formatCurrency(wb.final_amount);
    document.getElementById('wb-payment-method').innerText = wb.payment_method;

    document.getElementById('waybill-modal').classList.remove('hidden');
    if (window.lucide) lucide.createIcons();
  } catch (err) {
    showToast("Lỗi hiển thị vận đơn: " + err.message, "error");
  }
}

function closeWaybillModal() {
  document.getElementById('waybill-modal').classList.add('hidden');
}

async function openWalletLedgerModal() {
  try {
    const res = await fetch('/api/escrow/shop-transactions', {
      headers: { 'Authorization': `Bearer ${STATE.token}` }
    });
    if (!res.ok) return;
    const txs = await res.json();
    const table = document.getElementById('wallet-ledger-table');
    table.innerHTML = '';

    if (txs.length === 0) {
      table.innerHTML = `<tr><td colspan="5" class="text-center py-4 text-slate-400">Chưa có giao dịch biến động số dư nào</td></tr>`;
    } else {
      txs.forEach(t => {
        const tr = document.createElement('tr');
        tr.className = "hover:bg-slate-50 text-[11px]";
        tr.innerHTML = `
          <td class="py-2 px-3 text-slate-500">${new Date(t.created_at).toLocaleString('vi-VN')}</td>
          <td class="py-2 px-3 font-bold text-slate-800">${t.transaction_type}</td>
          <td class="py-2 px-3 font-bold text-emerald-600">+${formatCurrency(t.amount)}</td>
          <td class="py-2 px-3 font-extrabold text-slate-900">${formatCurrency(t.balance_after)}</td>
          <td class="py-2 px-3 text-slate-600 max-w-xs truncate">${t.description || ''}</td>
        `;
        table.appendChild(tr);
      });
    }

    document.getElementById('wallet-ledger-modal').classList.remove('hidden');
  } catch(e){}
}

function closeWalletLedgerModal() {
  document.getElementById('wallet-ledger-modal').classList.add('hidden');
}

function openAddProductModal() {
  document.getElementById('add-product-modal').classList.remove('hidden');
}
function closeAddProductModal() {
  document.getElementById('add-product-modal').classList.add('hidden');
}

async function uploadProductImageFile(input) {
  if (!input.files || input.files.length === 0) return;
  const file = input.files[0];
  const formData = new FormData();
  formData.append('file', file);

  const statusEl = document.getElementById('prod-upload-status');
  statusEl.innerText = "Đang tải ảnh lên máy chủ...";

  try {
    const res = await fetch('/api/shop/upload-image', {
      method: 'POST',
      headers: { 'Authorization': `Bearer ${STATE.token}` },
      body: formData
    });
    if (!res.ok) throw new Error("Upload thất bại");
    const data = await res.json();
    statusEl.innerText = `✓ Đã tải: ${data.url}`;

    // Append to textarea
    const ta = document.getElementById('prod-images-urls');
    if (ta.value.trim().length > 0) ta.value += `, ${data.url}`;
    else ta.value = data.url;
  } catch (err) {
    statusEl.innerText = "❌ Lỗi tải ảnh: " + err.message;
  }
}

async function submitCreateProduct() {
  const name = document.getElementById('prod-name').value.trim();
  const price = parseFloat(document.getElementById('prod-price').value);
  const stock = parseInt(document.getElementById('prod-stock').value);
  const cat = document.getElementById('prod-category').value;
  const urls = document.getElementById('prod-images-urls').value.trim();
  const desc = document.getElementById('prod-desc').value.trim();

  if (!name || isNaN(price) || isNaN(stock)) {
    showToast("Vui lòng điền đủ tên, giá và số lượng kho", "error");
    return;
  }

  try {
    const res = await fetch('/api/shop/products', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${STATE.token}`
      },
      body: JSON.stringify({
        name: name,
        price: price,
        stock_quantity: stock,
        category: cat,
        images: urls,
        description: desc
      })
    });
    if (!res.ok) throw new Error("Không thể tạo sản phẩm");
    showToast("Đã thêm sản phẩm thành công", "success");
    closeAddProductModal();
    loadShopProducts();
  } catch (err) {
    showToast("Lỗi: " + err.message, "error");
  }
}

// ----------------- MODULE 3: SHIPPER DISPATCH APP -----------------
async function filterShipperStatus(statusFilter) {
  ['ALL', 'READY_PICKUP', 'IN_TRANSIT', 'DELIVERED', 'FAILED'].forEach(st => {
    const btn = document.getElementById(`shipper-filter-${st}`);
    if (btn) {
      if (st === statusFilter) btn.className = "px-3 py-1.5 rounded-xl font-bold bg-indigo-600 text-white shadow";
      else btn.className = "px-3 py-1.5 rounded-xl font-semibold bg-white border text-slate-700 hover:bg-slate-100";
    }
  });

  try {
    const res = await fetch(`/api/shipper/packages?status_filter=${statusFilter}`, {
      headers: { 'Authorization': `Bearer ${STATE.token}` }
    });
    if (!res.ok) return;
    const pkgs = await res.json();
    const container = document.getElementById('shipper-packages-list');
    container.innerHTML = '';

    if (pkgs.length === 0) {
      container.innerHTML = `<div class="bg-white p-6 rounded-2xl border text-center text-slate-400 text-xs">Không có kiện hàng nào trong danh mục này</div>`;
      return;
    }

    pkgs.forEach(pkg => {
      const item = document.createElement('div');
      item.className = "bg-white p-4 rounded-2xl border border-slate-200 shadow-sm space-y-2 text-xs";
      
      let badge = '';
      if (pkg.package_status === 'CREATED') badge = `<span class="badge-packed px-2 py-0.5 rounded-full font-bold text-[10px]">Chờ Lấy Tại Kho</span>`;
      else if (pkg.package_status === 'PICKED_UP') badge = `<span class="badge-transit px-2 py-0.5 rounded-full font-bold text-[10px]">Đang Đi Giao</span>`;
      else if (pkg.package_status === 'DELIVERED') badge = `<span class="badge-verified px-2 py-0.5 rounded-full font-bold text-[10px]">Đã Giao An Toàn</span>`;
      else if (pkg.package_status === 'DELIVERY_FAILED') badge = `<span class="badge-failed px-2 py-0.5 rounded-full font-bold text-[10px]">Giao Thất Bại</span>`;

      item.innerHTML = `
        <div class="flex justify-between items-center">
          <span class="font-bold text-slate-900">Kiện Hàng #${pkg.package_id} (Đơn #${pkg.order_id})</span>
          ${badge}
        </div>
        <div class="text-slate-600">Kho Shop: <b class="text-slate-900">${pkg.shop_name}</b> (${pkg.shop_address})</div>
        <div class="text-slate-600">Giao đến: <span class="text-slate-800">${pkg.delivery_address}</span> (Khách: <span class="font-mono text-indigo-600 font-bold">${pkg.masked_phone}</span>)</div>
        ${pkg.failed_reason ? `<div class="text-rose-600 font-bold bg-rose-50 p-1.5 rounded">Lý do thất bại: ${pkg.failed_reason}</div>` : ''}
        <div class="pt-2 flex justify-between items-center border-t">
          <span class="font-bold text-slate-900">Tiền COD/Ký Quỹ: ${formatCurrency(pkg.final_amount)}</span>
          <div class="flex items-center gap-2">
            ${pkg.package_status === 'CREATED' ? `
              <button onclick="triggerDirectShipperPickup('${pkg.qr_code_data}')" 
                      class="px-3.5 py-1.5 bg-indigo-600 hover:bg-indigo-700 text-white rounded-xl font-bold flex items-center gap-1 shadow">
                <i data-lucide="scan" class="w-3.5 h-3.5"></i> Quét Nhận Hàng (Handshake 1)
              </button>
            ` : ''}

            ${pkg.package_status === 'PICKED_UP' ? `
              <button onclick="openDeliveryFailedModal(${pkg.package_id})" 
                      class="px-3 py-1.5 bg-orange-100 hover:bg-orange-200 text-orange-800 rounded-xl font-bold border border-orange-300">
                Báo Giao Thất Bại
              </button>
            ` : ''}
          </div>
        </div>
      `;
      container.appendChild(item);
    });

    if (window.lucide) lucide.createIcons();
  } catch(e){}
}

function openDeliveryFailedModal(packageId) {
  STATE.selectedFailPackageId = packageId;
  document.getElementById('delivery-failed-modal').classList.remove('hidden');
}
function closeDeliveryFailedModal() {
  document.getElementById('delivery-failed-modal').classList.add('hidden');
}

async function submitDeliveryFailure() {
  const reason = document.getElementById('fail-reason').value;
  const notes = document.getElementById('fail-notes').value.trim();

  try {
    const res = await fetch('/api/shipper/delivery-failed', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${STATE.token}`
      },
      body: JSON.stringify({
        package_id: STATE.selectedFailPackageId,
        reason: reason,
        notes: notes
      })
    });
    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || "Không thể báo thất bại");
    }
    const data = await res.json();
    showToast(data.message, "success");
    closeDeliveryFailedModal();
    filterShipperStatus('ALL');
  } catch(err) {
    showToast(err.message, "error");
  }
}

// ----------------- MODULE 10: ADMIN DASHBOARD & CHARTS -----------------
function switchAdminTab(tab) {
  const aBtn = document.getElementById('tab-admin-audit');
  const dBtn = document.getElementById('tab-admin-disputes');
  const fBtn = document.getElementById('tab-admin-fraud');

  const aSec = document.getElementById('admin-tab-audit');
  const dSec = document.getElementById('admin-tab-disputes');
  const fSec = document.getElementById('admin-tab-fraud');

  [aBtn, dBtn, fBtn].forEach(b => b.className = "px-4 py-2 font-semibold text-xs rounded-xl text-slate-600 hover:bg-slate-100");
  [aSec, dSec, fSec].forEach(s => s.classList.add('hidden'));

  if (tab === 'audit') {
    aBtn.className = "px-4 py-2 font-bold text-xs rounded-xl bg-slate-900 text-white shadow";
    aSec.classList.remove('hidden');
    loadAdminAuditLogs();
  } else if (tab === 'disputes') {
    dBtn.className = "px-4 py-2 font-bold text-xs rounded-xl bg-slate-900 text-white shadow";
    dSec.classList.remove('hidden');
    loadAdminDisputes();
  } else if (tab === 'fraud') {
    fBtn.className = "px-4 py-2 font-bold text-xs rounded-xl bg-slate-900 text-white shadow";
    fSec.classList.remove('hidden');
    loadAdminFraudUsers();
  }
}

async function loadAdminData() {
  try {
    const resMetrics = await fetch('/api/admin/metrics', {
      headers: { 'Authorization': `Bearer ${STATE.token}` }
    });
    if (resMetrics.ok) {
      const m = await resMetrics.json();
      document.getElementById('admin-gmv').innerText = formatCurrency(m.total_gmv);
      document.getElementById('admin-commission').innerText = formatCurrency(m.total_commission);
      document.getElementById('admin-safe-rate').innerText = `${m.safe_delivery_rate}%`;
      document.getElementById('admin-dispute-count').innerText = `${m.dispute_count} vụ (${m.flagged_fraud_count} cảnh báo)`;

      // Render Visual Charts with Chart.js
      renderAdminCharts(m);
    }
    loadAdminAuditLogs();
  } catch (err) {
    showToast("Lỗi tải quản trị: " + err.message, "error");
  }
}

function renderAdminCharts(m) {
  // Chart 1: Revenue breakdown Bar Chart
  const revCtx = document.getElementById('revenueChart');
  if (revCtx) {
    if (STATE.revenueChartInstance) STATE.revenueChartInstance.destroy();
    STATE.revenueChartInstance = new Chart(revCtx, {
      type: 'bar',
      data: {
        labels: ['Tổng GMV Sàn', 'Giải Ngân Về Shop', 'Phí Sàn Đã Thu (5%)'],
        datasets: [{
          label: 'Số Tiền (VND)',
          data: [m.total_gmv, m.net_seller_payout || 0, m.total_commission],
          backgroundColor: ['#6366f1', '#10b981', '#f59e0b'],
          borderRadius: 8
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: { y: { beginAtZero: true } }
      }
    });
  }

  // Chart 2: Status distribution Doughnut Chart
  const statusCtx = document.getElementById('statusChart');
  if (statusCtx && m.status_distribution) {
    if (STATE.statusChartInstance) STATE.statusChartInstance.destroy();
    const dist = m.status_distribution;
    STATE.statusChartInstance = new Chart(statusCtx, {
      type: 'doughnut',
      data: {
        labels: ['Đã Xác Thực QR', 'Đang Giao', 'Đã Đóng Gói', 'Ký Quỹ Chờ', 'Khiếu Nại', 'Thất Bại/Hủy'],
        datasets: [{
          data: [
            dist.DELIVERED_VERIFIED || 0,
            dist.IN_TRANSIT || 0,
            dist.PACKED || 0,
            dist.PAID_ESCROW || 0,
            dist.DISPUTED || 0,
            (dist.DELIVERY_FAILED || 0) + (dist.CANCELLED || 0)
          ],
          backgroundColor: ['#10b981', '#a855f7', '#3b82f6', '#6366f1', '#f43f5e', '#f97316']
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { position: 'right', labels: { boxWidth: 12, font: { size: 10 } } } }
      }
    });
  }
}

async function loadAdminAuditLogs() {
  const eventFilter = document.getElementById('admin-audit-event-filter')?.value || 'ALL';
  const searchKw = document.getElementById('admin-audit-search')?.value.trim() || '';

  let url = `/api/admin/audit-logs?limit=50`;
  if (eventFilter && eventFilter !== 'ALL') url += `&event_type=${eventFilter}`;
  if (searchKw) url += `&search=${encodeURIComponent(searchKw)}`;

  try {
    const res = await fetch(url, { headers: { 'Authorization': `Bearer ${STATE.token}` } });
    const logs = await res.json();
    const table = document.getElementById('admin-audit-table');
    table.innerHTML = '';

    logs.forEach(log => {
      const tr = document.createElement('tr');
      tr.className = "hover:bg-slate-50";
      
      let badgeClass = "text-slate-600 bg-slate-100";
      if (log.event_type.includes('TAMPER') || log.event_type.includes('DISPUTE')) badgeClass = "text-rose-700 bg-rose-100";
      else if (log.event_type.includes('DELIVERY') || log.event_type.includes('RELEASED')) badgeClass = "text-emerald-700 bg-emerald-100";
      else if (log.event_type.includes('PICKUP')) badgeClass = "text-purple-700 bg-purple-100";
      else if (log.event_type.includes('TOKEN')) badgeClass = "text-blue-700 bg-blue-100";
      else if (log.event_type.includes('FAILED') || log.event_type.includes('CANCELLED')) badgeClass = "text-orange-700 bg-orange-100";

      tr.innerHTML = `
        <td class="py-2.5 px-3 text-slate-500">${new Date(log.created_at).toLocaleTimeString('vi-VN')}</td>
        <td class="py-2.5 px-3"><span class="px-2 py-0.5 rounded font-bold text-[10px] ${badgeClass}">${log.event_type}</span></td>
        <td class="py-2.5 px-3 font-semibold text-slate-900">#${log.order_id || 'N/A'}</td>
        <td class="py-2.5 px-3 text-slate-600">User #${log.user_id || 'Sys'}</td>
        <td class="py-2.5 px-3 text-[11px] text-slate-500 max-w-xs truncate">${log.details || ''}</td>
      `;
      table.appendChild(tr);
    });
  } catch(e){}
}

async function loadAdminDisputes() {
  try {
    const res = await fetch('/api/disputes', { headers: { 'Authorization': `Bearer ${STATE.token}` } });
    const disputes = await res.json();
    const container = document.getElementById('admin-disputes-list');
    container.innerHTML = '';

    if (disputes.length === 0) {
      container.innerHTML = `<div class="p-6 text-center text-slate-400 text-xs">Hiện không có khiếu nại nào</div>`;
      return;
    }

    disputes.forEach(d => {
      const card = document.createElement('div');
      card.className = "p-4 rounded-xl border border-slate-200 bg-slate-50 space-y-2 text-xs";
      card.innerHTML = `
        <div class="flex justify-between items-center">
          <span class="font-bold text-slate-900">Khiếu nại Đơn Hàng #${d.order_id} - ${d.reporter_name}</span>
          <span class="badge-disputed px-2 py-0.5 rounded font-bold text-[10px]">${d.status}</span>
        </div>
        <div class="text-rose-700 font-semibold">Lý do: ${d.reason}</div>
        <div class="text-slate-600">Ghi chú: ${d.notes || 'Không có ghi chú'}</div>
        ${d.proof_image ? `<div>Ảnh bằng chứng: <a href="${d.proof_image}" target="_blank" class="text-indigo-600 underline font-semibold">Xem hình ảnh</a></div>` : ''}
        ${d.status === 'OPEN' ? `
          <div class="pt-2 flex flex-wrap gap-2 border-t">
            <button onclick="resolveDisputeAdmin(${d.id}, 'REFUND_BUYER')" class="px-3 py-1.5 bg-rose-600 text-white rounded-lg font-bold">
              Hoàn Tiền Cho Khách
            </button>
            <button onclick="resolveDisputeAdmin(${d.id}, 'RELEASE_TO_SHOP')" class="px-3 py-1.5 bg-emerald-600 text-white rounded-lg font-bold">
              Bác Khiếu Nại & Giải Ngân Cho Shop
            </button>
            <button onclick="resolveDisputeAdmin(${d.id}, 'FLAG_FRAUD')" class="px-3 py-1.5 bg-slate-900 text-white rounded-lg font-bold">
              Đánh Dấu Lừa Đảo (Flag Fraud)
            </button>
          </div>
        ` : `<div class="text-emerald-600 font-semibold">Đã phán quyết lúc ${new Date(d.resolved_at).toLocaleString('vi-VN')}</div>`}
      `;
      container.appendChild(card);
    });
  } catch(e){}
}

async function resolveDisputeAdmin(disputeId, action) {
  try {
    const res = await fetch(`/api/disputes/${disputeId}/resolve`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${STATE.token}`
      },
      body: JSON.stringify({
        status: action === 'FLAG_FRAUD' ? 'FRAUD_FLAGGED' : (action === 'REFUND_BUYER' ? 'RESOLVED' : 'REJECTED'),
        action: action,
        admin_notes: `Admin xử lý phán quyết: ${action}`
      })
    });
    if (!res.ok) throw new Error("Lỗi xử lý");
    showToast("Đã xử lý tranh chấp và điều phối tiền Escrow thành công", "success");
    loadAdminDisputes();
    loadAdminData();
  } catch(err) {
    showToast(err.message, "error");
  }
}

async function loadAdminFraudUsers() {
  try {
    const res = await fetch('/api/admin/flagged-users', { headers: { 'Authorization': `Bearer ${STATE.token}` } });
    const users = await res.json();
    const container = document.getElementById('admin-fraud-list');
    container.innerHTML = '';

    if (users.length === 0) {
      container.innerHTML = `<div class="p-6 text-center text-slate-400 text-xs">Không có tài khoản nào bị cảnh báo gian lận</div>`;
      return;
    }

    users.forEach(u => {
      const card = document.createElement('div');
      card.className = "p-3 rounded-xl border border-rose-200 bg-rose-50/50 flex justify-between items-center text-xs";
      card.innerHTML = `
        <div>
          <div class="font-bold text-slate-900">${u.full_name} (${u.role})</div>
          <div class="text-slate-500">${u.email} • SĐT: ${u.phone || 'N/A'}</div>
          <div class="text-rose-600 font-extrabold mt-0.5">⚠️ Fraud Score: ${u.fraud_score} điểm</div>
        </div>
        <button onclick="resetFraudScoreAdmin(${u.id})" class="px-3 py-1.5 bg-slate-900 text-white rounded-lg font-semibold text-xs">
          Reset Điểm
        </button>
      `;
      container.appendChild(card);
    });
  } catch(e){}
}

async function triggerRecalculateFraudScores() {
  try {
    const res = await fetch('/api/admin/recalculate-fraud-scores', {
      method: 'POST',
      headers: { 'Authorization': `Bearer ${STATE.token}` }
    });
    if (res.ok) {
      const data = await res.json();
      showToast(`Đã tính toán lại Fraud Score cho ${data.recalculated_count} tài khoản. Phát hiện ${data.flagged_count} tài khoản rủi ro.`, "info");
      loadAdminFraudUsers();
      loadAdminData();
    }
  } catch(e){}
}

async function resetFraudScoreAdmin(userId) {
  try {
    await fetch(`/api/admin/users/${userId}/reset-fraud-score`, {
      method: 'POST',
      headers: { 'Authorization': `Bearer ${STATE.token}` }
    });
    showToast("Đã reset điểm gian lận về 0", "success");
    loadAdminFraudUsers();
  } catch(e){}
}

// ----------------- QR SCANNER & WEBCAM CONTROLS -----------------
function openBuyerScannerModal() {
  if (!requireAuth("quét tem QR xác thực kiện hàng")) return;
  STATE.currentScannerTarget = 'buyer';
  document.getElementById('scanner-title').innerHTML = `
    <i data-lucide="shield-check" class="w-4 h-4 text-emerald-600"></i>
    Khách Hàng Quét Tem QR Nhận Hàng (Handshake 2)
  `;
  document.getElementById('scanner-modal').classList.remove('hidden');
  startWebcamScanner();
}

function openShipperScannerModal() {
  STATE.currentScannerTarget = 'shipper';
  document.getElementById('scanner-title').innerHTML = `
    <i data-lucide="scan" class="w-4 h-4 text-indigo-600"></i>
    Shipper Quét Tem QR Lấy Hàng (Handshake 1)
  `;
  document.getElementById('scanner-modal').classList.remove('hidden');
  startWebcamScanner();
}

function closeScannerModal() {
  stopWebcamScanner();
  document.getElementById('scanner-modal').classList.add('hidden');
}

function startWebcamScanner() {
  const statusEl = document.getElementById('scanner-status');
  statusEl.innerText = "Đang khởi động camera máy quét...";

  try {
    if (STATE.html5QrScanner) {
      STATE.html5QrScanner.clear();
    }

    STATE.html5QrScanner = new Html5Qrcode("qr-reader");
    Html5Qrcode.getCameras().then(devices => {
      STATE.scannerCameras = devices;
      if (devices && devices.length > 0) {
        const cameraId = devices[STATE.currentCameraIndex % devices.length].id;
        STATE.html5QrScanner.start(
          cameraId,
          { fps: 10, qrbox: { width: 220, height: 220 } },
          (decodedText) => {
            playSuccessBeep(); // Beep effect!
            onQRScanned(decodedText);
          },
          (errorMessage) => {}
        ).then(() => {
          statusEl.innerText = "Hướng camera về phía mã QR trên tem kiện hàng";
        }).catch(err => {
          statusEl.innerText = "Không thể mở camera. Bạn có thể dán mã token test ở ô bên dưới.";
        });
      } else {
        statusEl.innerText = "Không tìm thấy camera. Bạn có thể dán mã token test ở ô bên dưới.";
      }
    }).catch(err => {
      statusEl.innerText = "Camera không khả dụng. Bạn có thể dán mã token test ở ô bên dưới.";
    });
  } catch (err) {
    statusEl.innerText = "Lỗi thư viện quét QR. Vui lòng dán chuỗi token ở ô bên dưới.";
  }
  if (window.lucide) lucide.createIcons();
}

function stopWebcamScanner() {
  if (STATE.html5QrScanner) {
    STATE.html5QrScanner.stop().then(() => {
      STATE.html5QrScanner.clear();
      STATE.html5QrScanner = null;
    }).catch(e => {});
  }
}

function switchScannerCamera() {
  if (!STATE.scannerCameras || STATE.scannerCameras.length < 2) {
    showToast("Thiết bị của bạn chỉ có 1 camera", "info");
    return;
  }
  STATE.currentCameraIndex += 1;
  stopWebcamScanner();
  startWebcamScanner();
  showToast("Đã chuyển đổi camera", "info");
}

function toggleScannerFlashlight() {
  try {
    if (!STATE.html5QrScanner) return;
    STATE.isTorchOn = !STATE.isTorchOn;
    STATE.html5QrScanner.applyVideoConstraints({
      advanced: [{ torch: STATE.isTorchOn }]
    }).then(() => {
      showToast(STATE.isTorchOn ? "Đã bật đèn Flash" : "Đã tắt đèn Flash", "info");
    }).catch(e => {
      showToast("Đèn Flash không được thiết bị này hỗ trợ", "info");
    });
  } catch(e){}
}

async function onQRScanned(qrToken) {
  stopWebcamScanner();
  closeScannerModal();

  if (STATE.currentScannerTarget === 'shipper') {
    await submitShipperPickup(qrToken);
  } else {
    await submitBuyerVerification(qrToken);
  }
}

async function triggerDirectShipperPickup(qrToken) {
  playSuccessBeep();
  await submitShipperPickup(qrToken);
}

async function triggerDirectVerification(orderId, qrToken) {
  if (qrToken) {
    playSuccessBeep();
    await submitBuyerVerification(qrToken);
  } else {
    openBuyerScannerModal();
  }
}

async function submitShipperPickup(qrToken) {
  try {
    const res = await fetch('/api/shipper/handshake-pickup', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${STATE.token}`
      },
      body: JSON.stringify({ qr_token: qrToken })
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || "Xác thực thất bại");
    }

    const data = await res.json();
    showToast(data.message, "success");
    filterShipperStatus('ALL');
  } catch (err) {
    showToast("Lỗi: " + err.message, "error");
  }
}

async function submitBuyerVerification(qrToken) {
  try {
    const res = await fetch('/api/buyer/verify-package', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${STATE.token}`
      },
      body: JSON.stringify({ qr_token: qrToken })
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || "Xác thực gói hàng thất bại");
    }

    const data = await res.json();
    alert(`🎉 XÁC THỰC THÀNH CÔNG!\n\n${data.message}\n\n• Kiện hàng: #${data.package_id}\n• Trạng thái: ${data.order_status}\n• Tiền ký quỹ Escrow: Đã giải ngân cho Shop (+${formatCurrency(data.net_payout)})`);
    loadBuyerOrders();
  } catch (err) {
    alert("❌ CẢNH BÁO AN TOÀN:\n\n" + err.message);
  }
}

function fillSampleQRToken() {
  if (STATE.cachedOrders.length > 0 && STATE.cachedOrders[0].package) {
    document.getElementById('manual-qr-input').value = STATE.cachedOrders[0].package.qr_code_data;
    showToast("Đã điền token từ đơn hàng test gần nhất", "success");
  } else {
    showToast("Chưa có đơn hàng mẫu nào", "info");
  }
}

function submitManualQRToken() {
  const token = document.getElementById('manual-qr-input').value.trim();
  if (!token) {
    showToast("Vui lòng dán chuỗi token QR", "error");
    return;
  }
  playSuccessBeep();
  onQRScanned(token);
}

// ----------------- MODULE 9: REVIEW -----------------
function openReviewModal(orderId, productId) {
  STATE.selectedReviewOrderId = orderId;
  STATE.selectedReviewProductId = productId;
  document.getElementById('review-modal').classList.remove('hidden');
}
function closeReviewModal() {
  document.getElementById('review-modal').classList.add('hidden');
}
async function submitReview() {
  const rating = parseInt(document.getElementById('review-rating').value);
  const comment = document.getElementById('review-comment').value.trim();
  const media = document.getElementById('review-media').value.trim();

  try {
    const res = await fetch('/api/reviews', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${STATE.token}`
      },
      body: JSON.stringify({
        order_id: STATE.selectedReviewOrderId,
        product_id: STATE.selectedReviewProductId,
        rating: rating,
        comment: comment,
        media_urls: media
      })
    });
    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || "Không thể gửi đánh giá");
    }
    showToast("Đánh giá người mua chính hãng đã được ghi nhận thành công!", "success");
    closeReviewModal();
  } catch(err) {
    showToast(err.message, "error");
  }
}

// ----------------- MODULE 8: DISPUTE WITH PHOTO UPLOAD -----------------
function openDisputeModal(orderId) {
  STATE.selectedDisputeOrderId = orderId;
  document.getElementById('dispute-modal').classList.remove('hidden');
}
function closeDisputeModal() {
  document.getElementById('dispute-modal').classList.add('hidden');
}
async function submitDispute() {
  const reason = document.getElementById('dispute-reason').value;
  const notes = document.getElementById('dispute-notes').value.trim();
  const fileInput = document.getElementById('dispute-photo-file');

  let uploadedPhotoUrl = null;
  if (fileInput && fileInput.files.length > 0) {
    const formData = new FormData();
    formData.append('file', fileInput.files[0]);
    try {
      const upRes = await fetch('/api/disputes/upload-evidence', {
        method: 'POST',
        headers: { 'Authorization': `Bearer ${STATE.token}` },
        body: formData
      });
      if (upRes.ok) {
        const upData = await upRes.json();
        uploadedPhotoUrl = upData.url;
      }
    } catch(e){}
  }

  try {
    const res = await fetch('/api/disputes', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${STATE.token}`
      },
      body: JSON.stringify({
        order_id: STATE.selectedDisputeOrderId,
        reason: reason,
        notes: notes,
        proof_image: uploadedPhotoUrl
      })
    });
    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || "Không thể nộp khiếu nại");
    }
    alert("⚠️ Khiếu nại đã được ghi nhận!\nTiền ký quỹ Escrow của đơn hàng này đã lập tức bị ĐÓNG BĂNG để bảo vệ quyền lợi của bạn.");
    closeDisputeModal();
    loadBuyerOrders();
  } catch(err) {
    showToast(err.message, "error");
  }
}

// ----------------- MODULE 1: CHANGE PASSWORD -----------------
function openChangePasswordModal() {
  if (!requireAuth("đổi mật khẩu bảo mật")) return;
  document.getElementById('change-password-modal').classList.remove('hidden');
}
function closeChangePasswordModal() {
  document.getElementById('change-password-modal').classList.add('hidden');
}
async function submitChangePassword() {
  const oldPass = document.getElementById('cp-old-pass').value;
  const newPass = document.getElementById('cp-new-pass').value;

  if (!oldPass || !newPass) {
    showToast("Vui lòng điền đủ mật khẩu cũ và mới", "error");
    return;
  }

  try {
    const res = await fetch('/api/auth/change-password', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${STATE.token}`
      },
      body: JSON.stringify({ old_password: oldPass, new_password: newPass })
    });
    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || "Đổi mật khẩu thất bại");
    }
    showToast("Đổi mật khẩu thành công!", "success");
    closeChangePasswordModal();
  } catch (err) {
    showToast(err.message, "error");
  }
}

// ----------------- UTILS -----------------
function formatCurrency(val) {
  if (isNaN(val)) return '0 đ';
  return new Intl.NumberFormat('vi-VN', { style: 'currency', currency: 'VND' }).format(val);
}

function escapeHtml(str) {
  if (!str) return '';
  return str.replace(/'/g, "\\'").replace(/"/g, '&quot;');
}

function showToast(msg, type = 'info') {
  const toast = document.getElementById('toast');
  if (!toast) return;
  const msgEl = document.getElementById('toast-msg');
  const iconEl = document.getElementById('toast-icon');

  if (msgEl) msgEl.innerText = msg;
  if (iconEl) {
    if (type === 'success') iconEl.innerText = '✅';
    else if (type === 'error') iconEl.innerText = '❌';
    else iconEl.innerText = 'ℹ️';
  }

  toast.classList.remove('-translate-y-20', 'translate-y-20', 'opacity-0');
  setTimeout(() => {
    toast.classList.add('-translate-y-20', 'opacity-0');
  }, 3500);
}
