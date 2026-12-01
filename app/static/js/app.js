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
  productRequest: 0,
  voucherCodes: {},
  pageSize: 30,
  shopFilter: null,
  orderTab: 'ALL',
  shippingQuoteRequest: 0,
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

  initStorefrontFromUrl();
  loadStorefrontFilters();

  // Always load products for market browsing (guests can freely explore)
  loadBuyerProducts();
  loadHomeSections();
  startDealCountdown();
  startHeroCarousel();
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
        <span class="text-slate-800">${icon} ${escapeAttr(it.text)}</span>
      `;
      row.onclick = () => {
        hideSuggestions();
        if (it.type === 'product') window.location.href = `/product/${it.id}`;
        else if (it.type === 'shop') window.location.href = `/?shop=${it.id}`;
        else if (it.type === 'category') setCategory(it.text);
        else applyQuickSearch(it.text);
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

// ----------------- STOREFRONT HOME, FILTERS & SHOP VIEW -----------------
function currentFilters() {
  return {
    q: document.getElementById('buyer-search-input')?.value.trim() || '',
    category: document.getElementById('buyer-category-select')?.value || 'ALL',
    min: document.getElementById('buyer-min-price')?.value || '',
    max: document.getElementById('buyer-max-price')?.value || '',
    categoryId: document.getElementById('sidebar-categories').value,
    rating: document.getElementById('buyer-min-rating').value,
    inStock: document.getElementById('buyer-in-stock').checked,
    shop: document.getElementById('buyer-shop-filter').value || STATE.shopFilter
  };
}

// The home page sections give way to a filter sidebar once the buyer narrows the list.
function syncStorefrontMode() {
  const f = currentFilters();
  const filtered = !!(f.q || f.category !== 'ALL' || f.categoryId || f.min || f.max || f.rating || f.inStock || f.shop);
  document.getElementById('home-sections')?.classList.toggle('hidden', filtered);

  const heading = document.getElementById('results-heading');
  if (heading) {
    heading.textContent = f.shop ? 'Tất cả sản phẩm của Shop'
      : f.q ? `Kết quả cho "${f.q}"`
      : f.categoryId ? document.getElementById('sidebar-categories').selectedOptions[0].textContent.trim()
      : f.category !== 'ALL' ? f.category
      : filtered ? 'Kết quả lọc' : 'Gợi ý hôm nay';
  }

  const sort = document.getElementById('buyer-sort-select')?.value;
  document.querySelectorAll('.sort-tab').forEach(btn => {
    const active = btn.dataset.sort === sort;
    btn.classList.toggle('bg-brand-600', active);
    btn.classList.toggle('text-white', active);
    btn.classList.toggle('bg-white', !active);
    btn.classList.toggle('text-slate-700', !active);
  });
  const priceSelect = document.getElementById('sort-price');
  if (priceSelect) priceSelect.value = (sort === 'price_asc' || sort === 'price_desc') ? sort : '';

}

async function loadStorefrontFilters() {
  try {
    const [tree, shops] = await Promise.all([
      featureRequest('/api/discovery/category-tree'), featureRequest('/api/discovery/shops')
    ]);
    const category = document.getElementById('sidebar-categories');
    for (const parent of tree) {
      category.add(new Option(parent.name, parent.id));
      for (const child of parent.children) category.add(new Option(`　↳ ${child.name}`, child.id));
    }
    const select = document.getElementById('buyer-shop-filter');
    for (const shop of shops) select.add(new Option(shop.shop_name, shop.id));
    if (STATE.shopFilter) select.value = STATE.shopFilter;
  } catch (err) {
    showToast(err.message, 'error');
  }
}

function selectTreeCategory() {
  document.getElementById('buyer-category-select').value = 'ALL';
  loadBuyerProducts(true);
}

function setSort(value) {
  document.getElementById('buyer-sort-select').value = value;
  loadBuyerProducts(true);
}

function setCategory(category) {
  document.getElementById('sidebar-categories').value = '';
  document.getElementById('buyer-category-select').value = category;
  switchBuyerTab('market');
  loadBuyerProducts(true);
  window.scrollTo({ top: 0 });
}

function applyQuickSearch(term) {
  document.getElementById('buyer-search-input').value = term;
  switchBuyerTab('market');
  loadBuyerProducts(true);
  window.scrollTo({ top: 0 });
}

function applyMaxPrice(maxPrice) {
  document.getElementById('buyer-max-price').value = maxPrice;
  loadBuyerProducts(true);
  window.scrollTo({ top: 0 });
}

function clearPriceFilter() {
  document.getElementById('buyer-min-price').value = '';
  document.getElementById('buyer-max-price').value = '';
  document.getElementById('buyer-search-input').value = '';
  document.getElementById('buyer-category-select').value = 'ALL';
  document.getElementById('sidebar-categories').value = '';
  document.getElementById('buyer-min-rating').value = '';
  document.getElementById('buyer-in-stock').checked = false;
  document.getElementById('buyer-shop-filter').value = '';
  if (STATE.shopFilter) {
    window.location.href = '/';
    return;
  }
  loadBuyerProducts(true);
}

async function loadShopBanner(shopId) {
  const banner = document.getElementById('shop-banner');
  const res = await fetch(`/api/discovery/shops/${shopId}`);
  if (!res.ok) {
    showToast("Không tìm thấy gian hàng", "error");
    return;
  }
  const shop = await res.json();
  banner.innerHTML = `
    <div class="w-16 h-16 rounded-full bg-brand-50 text-brand-600 flex items-center justify-center shrink-0 overflow-hidden">${shop.logo
      ? `<img src="${escapeAttr(shop.logo)}" alt="Logo gian hàng" class="w-full h-full object-cover">`
      : '<i data-lucide="store" class="w-7 h-7"></i>'}</div>
    <div class="min-w-0 flex-1">
      <h1 class="font-bold text-slate-900 truncate">${escapeAttr(shop.shop_name)}</h1>
      <p class="text-xs text-slate-500 truncate">${escapeAttr(shop.location)}</p>
      ${shop.description ? `<p class="text-sm text-slate-700 mt-1 whitespace-pre-wrap break-words">${escapeAttr(shop.description)}</p>` : ''}
    </div>
    <dl class="flex gap-5 text-xs text-center shrink-0">
      <div><dd class="text-brand-600 font-semibold">${formatCompact(shop.product_count)}</dd><dt class="text-slate-500">Sản phẩm</dt></div>
      <div><dd class="text-brand-600 font-semibold">${formatCompact(shop.total_sold)}</dd><dt class="text-slate-500">Đã bán</dt></div>
      <div><dd class="text-brand-600 font-semibold">${shop.avg_rating} ★</dd><dt class="text-slate-500">Đánh giá</dt></div>
    </dl>
  `;
  banner.classList.remove('hidden');
  banner.classList.add('flex');
  if (window.lucide) lucide.createIcons();
}

function dealCardHtml(p) {
  const sold = p.sold_count || 0;
  const soldShare = Math.round((sold / Math.max(1, sold + p.stock_quantity)) * 100);
  return `
    <a href="/product/${p.id}" class="w-32 sm:w-40 shrink-0 hover:shadow-md transition">
      <div class="relative aspect-square bg-slate-100">
        <img src="${escapeAttr(productImage(p))}" alt="${escapeAttr(p.name)}" loading="lazy" class="absolute inset-0 w-full h-full object-cover" onerror="this.onerror=null;this.src=PRODUCT_IMAGE_FALLBACK">
        <span class="absolute top-0 right-0 bg-amber-300 text-brand-700 text-[11px] font-bold px-1.5 py-0.5">-${p.discount_percent}%</span>
      </div>
      <div class="text-center text-brand-600 font-semibold text-sm pt-1.5">${formatVnd(p.price)}</div>
      <div class="relative h-4 mx-1 mt-1 mb-1 rounded-full bg-brand-200 overflow-hidden">
        <div class="absolute inset-y-0 left-0 bg-brand-500" style="width:${soldShare}%"></div>
        <span class="absolute inset-0 flex items-center justify-center text-[10px] text-white font-bold uppercase">Đã bán ${formatCompact(sold)}</span>
      </div>
    </a>
  `;
}

function topSellerCardHtml(p, rank) {
  return `
    <a href="/product/${p.id}" class="w-32 sm:w-40 shrink-0 hover:shadow-md transition">
      <div class="relative aspect-square bg-slate-100">
        <img src="${escapeAttr(productImage(p))}" alt="${escapeAttr(p.name)}" loading="lazy" class="absolute inset-0 w-full h-full object-cover" onerror="this.onerror=null;this.src=PRODUCT_IMAGE_FALLBACK">
        <span class="absolute top-0 left-0 bg-brand-600 text-white text-[11px] font-bold px-2 py-0.5">TOP ${rank}</span>
      </div>
      <div class="text-xs text-slate-800 leading-4 h-8 overflow-hidden line-clamp-2 pt-1">${escapeAttr(p.name)}</div>
      <div class="text-[11px] text-slate-500 pt-1">Đã bán ${formatCompact(p.sold_count)}</div>
    </a>
  `;
}

async function loadHomeSections() {
  const fetchList = async (query) => {
    const res = await fetch(`/api/discovery/products?page=1&${query}`);
    return res.ok ? res.json() : [];
  };
  const [deals, topSellers] = await Promise.all([
    fetchList('on_sale=true&sort_by=discount_desc&limit=12'),
    fetchList('sort_by=sold_desc&limit=8')
  ]);
  document.getElementById('flash-sale-list').innerHTML = deals.map(dealCardHtml).join('');
  document.getElementById('top-sellers-list').innerHTML = topSellers.map((p, i) => topSellerCardHtml(p, i + 1)).join('');
}

function startDealCountdown() {
  const el = document.getElementById('deal-countdown');
  if (!el) return;
  const box = (text) => `<span class="bg-slate-900 rounded-sm px-1.5 py-0.5 tabular-nums">${text}</span>`;
  const tick = () => {
    const now = new Date();
    const midnight = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1);
    const left = Math.floor((midnight - now) / 1000);
    const pad = (n) => String(n).padStart(2, '0');
    el.innerHTML = [Math.floor(left / 3600), Math.floor(left / 60) % 60, left % 60].map(n => box(pad(n))).join('');
  };
  tick();
  setInterval(tick, 1000);
}

function startHeroCarousel() {
  const slides = [...document.querySelectorAll('.hero-slide')];
  const dots = document.getElementById('hero-dots');
  if (!slides.length || !dots) return;
  let current = 0;
  const show = (index) => {
    current = index;
    slides.forEach((s, i) => {
      s.classList.toggle('hidden', i !== index);
      s.classList.toggle('flex', i === index);
    });
    dots.querySelectorAll('button').forEach((d, i) => {
      d.className = `w-2 h-2 rounded-full ${i === index ? 'bg-white' : 'bg-white/50'}`;
    });
  };
  dots.innerHTML = slides.map((_, i) => `<button aria-label="Banner ${i + 1}"></button>`).join('');
  dots.querySelectorAll('button').forEach((d, i) => { d.onclick = () => show(i); });
  show(0);
  setInterval(() => show((current + 1) % slides.length), 5000);
}

function initStorefrontFromUrl() {
  const params = new URLSearchParams(window.location.search);
  if (params.get('q')) document.getElementById('buyer-search-input').value = params.get('q');
  if (params.get('category')) document.getElementById('buyer-category-select').value = params.get('category');
  const shopId = parseInt(params.get('shop'), 10);
  if (shopId) {
    STATE.shopFilter = shopId;
    loadShopBanner(shopId);
  }
  if (params.get('cart')) openCartModal();
  if (window.location.pathname === '/orders' && STATE.token) switchBuyerTab('orders');
}

function switchBuyerTab(tab) {
  const mBtn = document.getElementById('tab-buyer-market');
  const oBtn = document.getElementById('tab-buyer-orders');
  const mSec = document.getElementById('buyer-tab-market');
  const oSec = document.getElementById('buyer-tab-orders');

  if (tab === 'market') {
    if (mBtn) mBtn.className = "px-3.5 py-2 text-xs font-bold rounded-xl bg-brand-50 text-brand-700 border border-brand-200";
    if (oBtn) oBtn.className = "px-3.5 py-2 text-xs font-semibold rounded-xl text-slate-600 hover:bg-slate-100 relative";
    if (mSec) mSec.classList.remove('hidden');
    if (oSec) oSec.classList.add('hidden');
  } else {
    if (oBtn) oBtn.className = "px-3.5 py-2 text-xs font-bold rounded-xl bg-brand-50 text-brand-700 border border-brand-200 relative";
    if (mBtn) mBtn.className = "px-3.5 py-2 text-xs font-semibold rounded-xl text-slate-600 hover:bg-slate-100";
    if (oSec) oSec.classList.remove('hidden');
    if (mSec) mSec.classList.add('hidden');
    loadBuyerOrders();
  }
}

async function loadBuyerProducts(resetPage = false, append = false) {
  if (resetPage) {
    STATE.currentPage = 1;
  }
  if (STATE.isLoadingProducts && !resetPage) return;
  const requestId = ++STATE.productRequest;
  STATE.isLoadingProducts = true;
  syncStorefrontMode();

  const f = currentFilters();
  const sort = document.getElementById('buyer-sort-select')?.value || 'distance';
  const query = new URLSearchParams({
    buyer_lat: '21.0360', buyer_lon: '105.7950', sort_by: sort, page: STATE.currentPage, limit: STATE.pageSize
  });
  for (const [key, value] of Object.entries({
    q: f.q, category: f.category === 'ALL' ? '' : f.category, category_id: f.categoryId,
    min_price: f.min, max_price: f.max, min_rating: f.rating, shop_id: f.shop, in_stock: f.inStock
  })) {
    if (value) query.set(key, value);
  }

  const container = document.getElementById('buyer-products-grid');
  const countBadge = document.getElementById('buyer-product-count-badge');
  const btnLoadMore = document.getElementById('btn-load-more');

  if (!append && container) {
    container.innerHTML = `
      <div class="col-span-full py-16 text-center text-slate-400">
        <div class="inline-block animate-spin w-8 h-8 border-4 border-brand-600 border-t-transparent rounded-full mb-3"></div>
        <div class="text-xs font-semibold">Đang tải sản phẩm từ sàn TMĐT...</div>
      </div>
    `;
  }

  try {
    const res = await fetch(`/api/discovery/products?${query}`);
    if (!res.ok) throw new Error("Không thể tải danh sách sản phẩm");

    const totalCountHeader = res.headers.get('X-Total-Count');
    const totalPagesHeader = res.headers.get('X-Total-Pages');
    const products = await res.json();
    if (requestId !== STATE.productRequest) return;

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
            <button onclick="clearPriceFilter()" class="mt-4 px-4 py-2 bg-brand-50 text-brand-600 rounded-xl font-bold text-xs hover:bg-brand-100 transition">
              Đặt lại bộ lọc
            </button>
          </div>
        `;
      }
      renderPaginationControls();
      return;
    }

    if (container) container.insertAdjacentHTML('beforeend', products.map(productCardHtml).join(''));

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
    if (requestId !== STATE.productRequest) return;
    showToast("Lỗi tải sản phẩm: " + err.message, "error");
    if (container && !append) {
      container.innerHTML = `<div class="col-span-full text-center py-12 text-rose-500 text-xs">Lỗi kết nối máy chủ: ${escapeAttr(err.message)}</div>`;
    }
  } finally {
    if (requestId === STATE.productRequest) STATE.isLoadingProducts = false;
  }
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
  btn.className = `w-7 h-7 flex items-center justify-center text-xs rounded-lg font-bold transition ${isActive ? 'bg-brand-600 text-white shadow-sm' : 'bg-white hover:bg-slate-100 text-slate-700 border border-slate-200'}`;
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

async function openCartModal() {
  document.getElementById('cart-modal').classList.remove('hidden');
  const ids = [...new Set(STATE.cart.map(line => line.product_id))];
  if (ids.length) {
    document.getElementById('cart-checkout-form').classList.add('hidden');
    document.getElementById('cart-items-container').textContent = 'Đang kiểm tra sản phẩm trong giỏ…';
    try {
      const available = new Set(await featureRequest('/api/orders/cart-availability', {
        method: 'POST', body: {product_ids: ids},
      }));
      const next = STATE.cart.filter(line => !ids.includes(line.product_id) || available.has(line.product_id));
      if (next.length !== STATE.cart.length) {
        STATE.cart = next;
        saveCart();
        updateCartBadge();
        showToast('Đã bỏ sản phẩm ngừng bán khỏi giỏ hàng.');
      }
    } catch (err) {
      showToast('Chưa thể kiểm tra sản phẩm trong giỏ hàng.', 'error');
    }
  }
  renderCart();
}

function renderCart() {
  const container = document.getElementById('cart-items-container');
  const form = document.getElementById('cart-checkout-form');
  const selectAll = document.getElementById('cart-select-all');
  form.classList.toggle('hidden', STATE.cart.length === 0);

  if (STATE.cart.length === 0) {
    container.innerHTML = `
      <div class="bg-white rounded-sm text-center py-14 text-slate-500 text-sm">
        <i data-lucide="shopping-cart" class="w-12 h-12 mx-auto text-slate-300 mb-3"></i>
        Giỏ hàng của bạn còn trống
        <div><button onclick="closeCartModal()" class="mt-4 px-8 py-2 bg-brand-600 hover:bg-brand-700 text-white text-xs rounded-sm">Mua sắm ngay</button></div>
      </div>
    `;
    selectAll.checked = false;
    renderCartShopBreakdown();
    if (window.lucide) lucide.createIcons();
    return;
  }

  const groups = new Map();
  STATE.cart.forEach((it, idx) => {
    if (!groups.has(it.shop_id)) groups.set(it.shop_id, { name: it.shop_name, items: [] });
    groups.get(it.shop_id).items.push({ it, idx });
  });

  container.innerHTML = [...groups.entries()].map(([shopId, group]) => `
    <section class="bg-white rounded-sm">
      <div class="flex items-center gap-2 px-3 py-2.5 border-b border-slate-100 text-xs">
        <input type="checkbox" aria-label="Chọn tất cả của ${escapeAttr(group.name)}" ${group.items.every(g => g.it.selected) ? 'checked' : ''}
               onchange="toggleShopSelected(${shopId}, this.checked)" class="w-4 h-4 accent-brand-600">
        <i data-lucide="store" class="w-4 h-4 text-brand-600"></i>
        <a href="/?shop=${shopId}" class="font-medium text-slate-800 hover:text-brand-600 truncate">${escapeAttr(group.name)}</a>
      </div>
      ${group.items.map(({ it, idx }) => `
        <div class="flex items-center gap-2.5 px-3 py-3 border-b border-slate-50 last:border-0 text-xs">
          <input type="checkbox" aria-label="Chọn ${escapeAttr(it.name)}" ${it.selected ? 'checked' : ''}
                 onchange="toggleCartItemSelected(${idx}, this.checked)" class="w-4 h-4 accent-brand-600 shrink-0">
          <img src="${escapeAttr(it.image || PRODUCT_IMAGE_FALLBACK)}" alt="" class="w-14 h-14 sm:w-20 sm:h-20 object-cover border border-slate-100 shrink-0"
               onerror="this.onerror=null;this.src=PRODUCT_IMAGE_FALLBACK">
          <div class="flex-1 min-w-0">
            <a href="/product/${it.product_id}" class="text-slate-800 leading-4 line-clamp-2 hover:text-brand-600">${escapeAttr(it.name)}</a>
            ${it.variant_name ? `<p class="text-slate-500">${escapeAttr(it.variant_name)}</p>` : ''}
            <div class="mt-1.5 flex items-center justify-between gap-2 flex-wrap">
              <div class="flex items-center border border-slate-300 rounded-sm">
                <button onclick="changeCartQty(${idx}, -1)" class="w-6 h-6 text-slate-600 hover:bg-slate-100" aria-label="Giảm số lượng">−</button>
                <span class="w-8 text-center border-x border-slate-300 leading-6">${it.quantity}</span>
                <button onclick="changeCartQty(${idx}, 1)" class="w-6 h-6 text-slate-600 hover:bg-slate-100" aria-label="Tăng số lượng">+</button>
              </div>
              <div class="flex items-center gap-3">
                <span class="text-brand-600 font-medium">${formatVnd(it.price * it.quantity)}</span>
                <button onclick="removeFromCart(${idx})" class="text-slate-500 hover:text-brand-600">Xóa</button>
              </div>
            </div>
          </div>
        </div>
      `).join('')}
    </section>
  `).join('');

  selectAll.checked = STATE.cart.every(it => it.selected);
  renderCartShopBreakdown();
  if (window.lucide) lucide.createIcons();
}

function changeCartQty(idx, delta) {
  const item = STATE.cart[idx];
  const next = item.quantity + delta;
  if (next < 1) return;
  if (item.stock && next > item.stock) {
    showToast(`Chỉ còn ${item.stock} sản phẩm trong kho`, 'error');
    return;
  }
  item.quantity = next;
  saveCart();
  updateCartBadge();
  renderCart();
}

function toggleCartItemSelected(idx, checked) {
  STATE.cart[idx].selected = checked;
  saveCart();
  renderCart();
}

function toggleShopSelected(shopId, checked) {
  STATE.cart.filter(it => it.shop_id === shopId).forEach(it => { it.selected = checked; });
  saveCart();
  renderCart();
}

function toggleAllCart(checked) {
  STATE.cart.forEach(it => { it.selected = checked; });
  saveCart();
  renderCart();
}

async function renderCartShopBreakdown() {
  const box = document.getElementById('cart-shop-breakdown');
  const selected = STATE.cart.filter(it => it.selected);
  renderVoucherFields(selected);
  const count = selected.reduce((sum, it) => sum + it.quantity, 0);
  const subtotal = selected.reduce((sum, it) => sum + it.price * it.quantity, 0);
  const requestId = ++STATE.shippingQuoteRequest;
  const show = (shipping, parcels, preview) => {
    const discount = preview?.discount || 0;
    box.innerHTML = `
      ${preview?.shop_discount ? `<div>Mã gian hàng: −${formatVnd(preview.shop_discount)}</div>` : ''}
      ${preview?.platform_discount ? `<div>Mã của sàn: −${formatVnd(preview.platform_discount)}</div>` : ''}
      <div class="text-slate-700 truncate">Tổng (${count} sản phẩm): <span class="text-brand-600 text-base font-medium">${formatVnd(Number(preview?.subtotal ?? subtotal) + shipping - discount)}</span></div>
      ${parcels ? `<div class="text-[11px] text-slate-400 truncate">Gồm phí ship ${formatVnd(shipping)} • ${parcels} kiện từ ${parcels} shop</div>` : ''}
    `;
  };
  show(0, 0);
  if (selected.length === 0) return;

  try {
    const [quotes, preview] = await Promise.all([cartShipping(selected), previewCartVouchers(selected).catch(err => {
      if (requestId === STATE.shippingQuoteRequest) document.getElementById('checkout-voucher-status').textContent = err.message;
      return null;
    })]);
    if (requestId !== STATE.shippingQuoteRequest) return; // The selection changed meanwhile.
    show(quotes.reduce((sum, q) => sum + q.shipping_fee, 0), quotes.length, preview);
  } catch (err) {
    if (requestId === STATE.shippingQuoteRequest) box.insertAdjacentHTML('beforeend', '<div class="text-[11px] text-slate-400">Phí ship sẽ được tính khi đặt hàng</div>');
  }
}

function orderLines(items) {
  return items.map(it => ({product_id: it.product_id, variant_id: it.variant_id, quantity: it.quantity}));
}

function cartShipping(items) {
  return featureRequest('/api/orders/shipping-quote', {method: 'POST', body: {
    product_ids: items.map(it => it.product_id), buyer_latitude: 21.0360, buyer_longitude: 105.7950
  }});
}

function voucherPayload(items, codes = STATE.voucherCodes) {
  const shops = new Set(items.map(it => String(it.shop_id)));
  return {
    items: orderLines(items), platform_voucher: codes.platform || null,
    shop_vouchers: Object.fromEntries(Object.entries(codes).filter(([id, code]) => shops.has(id) && code))
  };
}

function previewCartVouchers(items, codes = STATE.voucherCodes) {
  if (!STATE.token) return Promise.resolve(null);
  return featureRequest('/api/vouchers/preview', {token: STATE.token, method: 'POST', body: voucherPayload(items, codes)});
}

function renderVoucherFields(items) {
  const container = document.getElementById('checkout-vouchers');
  const groups = new Map(items.map(it => [String(it.shop_id), it.shop_name]));
  const keys = [...groups.keys()].join(',');
  if (container.dataset.groups === keys) return;
  container.dataset.groups = keys;
  document.getElementById('checkout-voucher-list').replaceChildren();
  const values = Object.fromEntries([...container.querySelectorAll('input')].map(input => [input.name, input.value]));
  container.replaceChildren();
  for (const [id, name] of [['platform', 'Mã của sàn'], ...groups.entries()]) {
    const label = document.createElement('label');
    label.className = 'block';
    label.textContent = name;
    const input = document.createElement('input');
    input.name = id;
    input.value = values[id] ?? STATE.voucherCodes[id] ?? '';
    input.maxLength = 40;
    input.className = 'ml-2 border rounded px-2 py-1';
    label.append(input);
    container.append(label);
  }
}

async function applyCartVouchers() {
  if (!requireAuth('áp dụng mã giảm giá')) return;
  const status = document.getElementById('checkout-voucher-status');
  const selection = STATE.cart.filter(it => it.selected);
  const codes = Object.fromEntries([...document.querySelectorAll('#checkout-vouchers input')].map(
    input => [input.name, input.value.trim()]
  ));
  try {
    const result = await previewCartVouchers(selection, codes);
    STATE.voucherCodes = codes;
    status.textContent = result.discount ? 'Đã áp dụng mã giảm giá.' : 'Đã bỏ mã giảm giá.';
    renderCartShopBreakdown();
  } catch (err) {
    status.textContent = err.message;
  }
}

async function listCartVouchers() {
  if (!requireAuth('xem mã giảm giá')) return;
  const list = document.getElementById('checkout-voucher-list');
  const selection = STATE.cart.filter(it => it.selected);
  try {
    const query = new URLSearchParams({items: JSON.stringify(orderLines(selection))});
    const vouchers = await featureRequest(`/api/vouchers?${query}`, {token: STATE.token});
    list.replaceChildren();
    for (const voucher of vouchers) {
      const button = document.createElement('button');
      button.className = 'border rounded px-2 py-1';
      button.textContent = `${voucher.code} · −${formatVnd(voucher.discount)}`;
      button.onclick = () => {
        const input = [...document.querySelectorAll('#checkout-vouchers input')].find(
          field => field.name === (voucher.scope === 'PLATFORM' ? 'platform' : String(voucher.shop_id))
        );
        if (input) input.value = voucher.code;
      };
      list.append(button);
    }
    if (!vouchers.length) list.textContent = 'Chưa có mã phù hợp với giỏ hàng.';
  } catch (err) {
    list.textContent = err.message;
  }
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
  if (addr.replace(/\s+/g, ' ').trim().length < 10) {
    showToast("Vui lòng nhập địa chỉ đầy đủ: số nhà, đường, phường/xã, tỉnh/thành", "error");
    return;
  }
  if (!/^(0|\+84)(3|5|7|8|9)\d{8}$/.test(phone.replace(/[\s.\-]/g, ''))) {
    showToast("Số điện thoại không hợp lệ (10 số, bắt đầu bằng 0)", "error");
    return;
  }

  // If Momo or VNPAY, show realistic payment modal first
  if (payMethod === 'VNPAY_ESCROW' || payMethod === 'MOMO_ESCROW') {
    try {
      await openMockPaymentModal(selectedItems, addr, phone, payMethod);
      closeCartModal();
    } catch (err) {
      showToast(err.message, 'error');
    }
    return;
  }

  // Otherwise direct submit (WALLET_ESCROW or COD)
  await executeCheckoutRequest(selectedItems, addr, phone, payMethod);
}

async function executeCheckoutRequest(items, addr, phone, payMethod, vouchers = voucherPayload(items)) {
  const payload = {
    ...vouchers,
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
      const err = await res.json().catch(() => ({}));
      const detail = Array.isArray(err.detail)
        ? err.detail.map(d => String(d.msg || '').replace(/^Value error, /, '')).join(' ')
        : err.detail;
      throw new Error(detail || "Checkout thất bại");
    }

    const data = await res.json();
    closeCartModal();
    // Remove purchased items from cart
    STATE.cart = STATE.cart.filter(it => !it.selected);
    STATE.voucherCodes = {};
    document.getElementById('checkout-vouchers').replaceChildren();
    delete document.getElementById('checkout-vouchers').dataset.groups;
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
  const vouchers = voucherPayload(items);
  const [preview, quotes] = await Promise.all([previewCartVouchers(items), cartShipping(items)]);
  const totalAmount = Number(preview.subtotal) - preview.discount + quotes.reduce((sum, q) => sum + q.shipping_fee, 0);

  document.getElementById('mock-pay-title').innerText = payMethod === 'VNPAY_ESCROW' ? 'Cổng Thanh Toán VNPAY-QR' : 'Cổng Thanh Toán Momo Escrow';
  document.getElementById('mock-pay-amount').innerText = formatCurrency(totalAmount);
  document.getElementById('mock-pay-ref').innerText = `ESCROW-${Date.now().toString().slice(-6)}`;

  // Store for confirmation
  STATE.pendingPaymentParams = { items, addr, phone, payMethod, vouchers };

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
    const { items, addr, phone, payMethod, vouchers } = STATE.pendingPaymentParams;
    await executeCheckoutRequest(items, addr, phone, payMethod, vouchers);
    STATE.pendingPaymentParams = null;
  }
}

// ----------------- MODULE 4 & 5: BUYER ORDERS & TIMELINE -----------------
const ORDER_TABS = [
  { key: 'ALL', label: 'Tất cả', statuses: null },
  { key: 'PAY', label: 'Chờ xác nhận', statuses: ['PENDING', 'PAID_ESCROW'] },
  { key: 'PACK', label: 'Chờ lấy hàng', statuses: ['PACKED'] },
  { key: 'SHIP', label: 'Đang giao', statuses: ['IN_TRANSIT', 'DELIVERY_FAILED'] },
  { key: 'CHECK', label: 'Kiểm tra hàng', statuses: ['DELIVERED_VERIFIED'] },
  { key: 'DONE', label: 'Hoàn thành', statuses: ['COMPLETED'] },
  { key: 'DISPUTE', label: 'Khiếu nại', statuses: ['DISPUTED'] },
  { key: 'CANCEL', label: 'Đã hủy', statuses: ['CANCELLED'] }
];

const ORDER_STATUS_TEXT = {
  PENDING: 'Chờ thanh toán',
  PAID_ESCROW: 'Sàn đang giữ tiền • Chờ Shop đóng gói',
  PACKED: 'Đã đóng gói • Chờ tài xế lấy hàng',
  IN_TRANSIT: 'Đang giao hàng',
  DELIVERED_VERIFIED: 'Đã nhận kiện • Đang kiểm tra hàng',
  COMPLETED: 'Hoàn thành',
  DELIVERY_FAILED: 'Giao không thành công',
  DISPUTED: 'Đang khiếu nại',
  CANCELLED: 'Đã hủy'
};

async function loadBuyerOrders() {
  try {
    const res = await fetch('/api/buyer/orders', {
      headers: { 'Authorization': `Bearer ${STATE.token}` }
    });
    if (!res.ok) throw new Error("Không thể tải đơn hàng");
    STATE.cachedOrders = await res.json();
    renderBuyerOrders();
  } catch (err) {
    showToast("Lỗi tải đơn hàng: " + err.message, "error");
  }
}

function setOrderTab(key) {
  STATE.orderTab = key;
  renderBuyerOrders();
}

function renderBuyerOrders() {
  const activeTab = ORDER_TABS.find(t => t.key === STATE.orderTab) || ORDER_TABS[0];
  const countFor = (tab) => tab.statuses
    ? STATE.cachedOrders.filter(o => tab.statuses.includes(o.status)).length
    : STATE.cachedOrders.length;

  document.getElementById('buyer-order-tabs').innerHTML = ORDER_TABS.map(tab => `
    <button onclick="setOrderTab('${tab.key}')" class="flex-1 shrink-0 whitespace-nowrap px-3 py-3 border-b-2 ${tab.key === activeTab.key ? 'border-brand-600 text-brand-600' : 'border-transparent text-slate-700 hover:text-brand-600'}">
      ${tab.label}${tab.statuses && countFor(tab) ? ` (${countFor(tab)})` : ''}
    </button>
  `).join('');

  const orders = activeTab.statuses
    ? STATE.cachedOrders.filter(o => activeTab.statuses.includes(o.status))
    : STATE.cachedOrders;

  const container = document.getElementById('buyer-orders-list');
  if (orders.length === 0) {
    container.innerHTML = `
      <div class="bg-white rounded-sm py-16 text-center text-slate-500 text-sm">
        <i data-lucide="clipboard-list" class="w-12 h-12 mx-auto text-slate-300 mb-3"></i>
        Chưa có đơn hàng
      </div>
    `;
  } else {
    container.innerHTML = orders.map(orderCardHtml).join('');
  }
  if (window.lucide) lucide.createIcons();
}

function orderTimelineHtml(ord) {
  const reached = {
    PENDING: 1, PAID_ESCROW: 2, PACKED: 3, IN_TRANSIT: 4, DELIVERY_FAILED: 4, DISPUTED: 4,
    DELIVERED_VERIFIED: 5, COMPLETED: 6
  }[ord.status];
  if (!reached) return '';
  const steps = ['Đặt hàng', 'Sàn giữ tiền', 'Đóng gói', 'Đang giao', 'Đã nhận kiện', 'Hoàn thành'];
  return `
    <div class="flex py-3 border-b border-slate-100">
      ${steps.map((label, i) => `
        <div class="flex-1 flex flex-col items-center text-center">
          <span class="w-5 h-5 rounded-full flex items-center justify-center text-[10px] font-bold ${i < reached ? 'bg-emerald-600 text-white' : 'bg-slate-200 text-slate-500'}">${i < reached ? '✓' : i + 1}</span>
          <span class="text-[10px] mt-1 ${i < reached ? 'text-slate-800' : 'text-slate-400'}">${label}</span>
        </div>
      `).join('')}
    </div>
  `;
}

function orderCardHtml(ord) {
  const failedReason = ord.package && ord.package.failed_reason;
  return `
    <article class="bg-white rounded-sm shadow-sm px-3 sm:px-5">
      <header class="flex items-center justify-between gap-3 py-3 border-b border-slate-100 text-xs">
        <a href="/?shop=${ord.shop_id}" class="flex items-center gap-1.5 font-medium text-slate-800 hover:text-brand-600 min-w-0">
          <i data-lucide="store" class="w-4 h-4 text-brand-600 shrink-0"></i>
          <span class="truncate">${escapeAttr(ord.shop_name)}</span>
        </a>
        <span class="text-brand-600 uppercase text-right">${ORDER_STATUS_TEXT[ord.status] || ord.status}</span>
      </header>

      ${orderTimelineHtml(ord)}

      <div class="divide-y divide-slate-50">
        ${ord.items.map(it => `
          <a href="/product/${it.product_id}" class="flex gap-3 py-3 text-xs hover:bg-slate-50">
            <img src="${escapeAttr(it.image || PRODUCT_IMAGE_FALLBACK)}" alt="" class="w-16 h-16 object-cover border border-slate-100 shrink-0" onerror="this.onerror=null;this.src=PRODUCT_IMAGE_FALLBACK">
            <div class="flex-1 min-w-0">
              <div class="text-slate-800 leading-4 line-clamp-2">${escapeAttr(it.product_name)}</div>
              ${it.variant_name ? `<div class="text-slate-500">${escapeAttr(it.variant_name)}</div>` : ''}
              <div class="text-slate-500 mt-1">x${it.quantity}</div>
            </div>
            <div class="text-brand-600 shrink-0">${formatVnd(it.unit_price)}</div>
          </a>
        `).join('')}
      </div>

      ${failedReason ? `<div class="text-xs text-rose-600 bg-rose-50 px-3 py-2 mb-2">Lý do giao không thành công: ${escapeAttr(failedReason)}</div>` : ''}
      ${ord.status === 'IN_TRANSIT' ? `<div class="text-xs text-amber-800 bg-amber-50 px-3 py-2 mb-2">Khi tài xế đến, hãy quét tem trước khi nhận kiện hoặc trả tiền COD: hệ thống cho biết kiện có đúng của bạn không. Nhận kiện chưa chuyển tiền cho Shop.</div>` : ''}
      ${ord.status === 'DELIVERED_VERIFIED' ? `<div class="text-xs text-emerald-800 bg-emerald-50 px-3 py-2 mb-2">Bạn đã nhận kiện. Hãy mở hộp và quay video kiểm tra hàng. Sàn đang giữ tiền${ord.release_at ? ` đến ${new Date(ord.release_at + 'Z').toLocaleString('vi-VN')}` : ''}; nếu hàng có vấn đề, hãy khiếu nại trước thời điểm đó.</div>` : ''}

      <div class="flex items-center justify-between gap-2 py-2 border-t border-slate-100 text-xs text-slate-500">
        <span class="truncate">Giao đến: ${escapeAttr(ord.shipping_address)} • ${escapeAttr(ord.masked_phone || '')}</span>
        <span class="shrink-0">Thành tiền: <b class="text-brand-600 text-base font-medium">${formatVnd(ord.final_amount)}</b></span>
      </div>

      <footer class="flex flex-wrap items-center justify-end gap-2 pb-3 text-xs">
        <button onclick="openOrderHistoryModal(${ord.id})" class="px-3 py-2 border border-slate-300 rounded-sm text-slate-700 hover:bg-slate-50">Lịch sử đơn</button>
        ${['IN_TRANSIT', 'DELIVERY_FAILED', 'DELIVERED_VERIFIED'].includes(ord.status) ? `
          <button onclick="openDisputeModal(${ord.id})" class="px-3 py-2 border border-slate-300 rounded-sm text-slate-700 hover:bg-slate-50">Khiếu nại</button>
        ` : ''}
        ${['PENDING', 'PAID_ESCROW', 'PACKED'].includes(ord.status) ? `
          <button onclick="cancelBuyerOrder(${ord.id})" class="px-3 py-2 border border-slate-300 rounded-sm text-slate-700 hover:bg-slate-50">Hủy đơn</button>
        ` : ''}
        ${ord.status === 'COMPLETED' ? `
          <button onclick="openReviewModal(${ord.id}, ${ord.items[0]?.product_id || 1})" class="px-3 py-2 border border-slate-300 rounded-sm text-slate-700 hover:bg-slate-50">Đánh giá</button>
        ` : ''}
        ${ord.status === 'DELIVERED_VERIFIED' ? `
          <button onclick="confirmOrderReceipt(${ord.id})" class="px-4 py-2 bg-brand-600 hover:bg-brand-700 text-white rounded-sm">Đã nhận đúng hàng</button>
        ` : ''}
        ${ord.status === 'IN_TRANSIT' ? `
          <button onclick="openBuyerScannerModal()" class="px-4 py-2 bg-brand-600 hover:bg-brand-700 text-white rounded-sm flex items-center gap-1.5"><i data-lucide="qr-code" class="w-4 h-4"></i> Kiểm tra tem QR</button>
        ` : ''}
      </footer>
    </article>
  `;
}

async function confirmOrderReceipt(orderId) {
  if (!confirm("Bạn đã kiểm tra và hàng đúng như mô tả? Tiền sẽ được chuyển ngay cho Shop và bạn không thể khiếu nại đơn này nữa.")) return;
  try {
    const res = await fetch(`/api/buyer/orders/${orderId}/confirm-receipt`, {
      method: 'POST',
      headers: { 'Authorization': `Bearer ${STATE.token}` }
    });
    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || "Không thể xác nhận");
    }
    const data = await res.json();
    showToast(data.message, "success");
    loadBuyerOrders();
  } catch (err) {
    showToast(err.message, "error");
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
          <div class="w-3 h-3 rounded-full bg-brand-600 mt-1 shrink-0"></div>
          <div>
            <div class="font-bold text-slate-900">${h.new_status}</div>
            <div class="text-slate-600 text-[11px]">${escapeAttr(h.notes || 'Cập nhật trạng thái')}</div>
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
    oBtn.className = "px-4 py-2 font-bold text-xs rounded-xl bg-brand-600 text-white shadow";
    pBtn.className = "px-4 py-2 font-semibold text-xs rounded-xl text-slate-600 hover:bg-slate-100";
    oSec.classList.remove('hidden');
    pSec.classList.add('hidden');
  } else {
    pBtn.className = "px-4 py-2 font-bold text-xs rounded-xl bg-brand-600 text-white shadow";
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
      const stats = await featureRequest('/api/shop/stats', {token: STATE.token});
      document.getElementById('shop-wallet-balance').innerText = formatCurrency(stats.released_revenue);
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
              <span class="text-slate-500">• Trạng thái: <b class="text-brand-600">${ord.status}</b></span>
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
              <div class="mt-1 text-slate-600">Địa chỉ: <span class="font-medium">${escapeAttr(ord.shipping_address)}</span></div>
            </div>
            <div class="flex flex-col justify-end items-end gap-1.5">
              ${!isPacked ? `
                <button onclick="packOrder(${ord.id})" 
                        class="px-3.5 py-2 bg-brand-600 hover:bg-brand-700 text-white rounded-xl text-xs font-bold flex items-center gap-1.5 shadow">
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
      btnLow.className = "px-3 py-1 rounded-lg bg-brand-50 text-brand-700 font-bold border";
      btnAll.className = "px-3 py-1 rounded-lg bg-slate-100 text-slate-600 hover:bg-slate-200";
    } else {
      btnAll.className = "px-3 py-1 rounded-lg bg-brand-50 text-brand-700 font-bold border";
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
        <div class="font-bold text-slate-900 truncate">${escapeAttr(p.name)}</div>
        <div class="flex justify-between text-slate-500">
          <span>Tồn: <b class="${p.low_stock_warning ? 'text-rose-600 font-bold' : 'text-slate-900'}">${p.stock_quantity}</b> (Bán: ${p.sold_count})</span>
          <span class="font-extrabold text-brand-600">${formatCurrency(p.price)}</span>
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
    const res = await fetch(`/api/discovery/waybill/${orderId}`, {
      headers: { 'Authorization': `Bearer ${STATE.token}` }
    });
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
          <td class="py-2 px-3 text-slate-600 max-w-xs truncate">${escapeAttr(t.description || '')}</td>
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
      if (st === statusFilter) btn.className = "px-3 py-1.5 rounded-xl font-bold bg-brand-600 text-white shadow";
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
        <div class="text-slate-600">Kho Shop: <b class="text-slate-900">${escapeAttr(pkg.shop_name)}</b> (${escapeAttr(pkg.shop_address)})</div>
        <div class="text-slate-600">Giao đến: <span class="text-slate-800">${pkg.delivery_address}</span> (Khách: <span class="font-mono text-brand-600 font-bold">${pkg.masked_phone}</span>)</div>
        ${pkg.failed_reason ? `<div class="text-rose-600 font-bold bg-rose-50 p-1.5 rounded">Lý do thất bại: ${pkg.failed_reason}</div>` : ''}
        <div class="pt-2 flex justify-between items-center border-t">
          <span class="font-bold text-slate-900">Tiền COD/Ký Quỹ: ${formatCurrency(pkg.final_amount)}</span>
          <div class="flex items-center gap-2">
            ${pkg.package_status === 'CREATED' ? `
              <button onclick="openShipperScannerModal()" 
                      class="px-3.5 py-1.5 bg-brand-600 hover:bg-brand-700 text-white rounded-xl font-bold flex items-center gap-1 shadow">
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
        <div class="text-rose-700 font-semibold">Lý do: ${escapeAttr(d.reason)}</div>
        <div class="text-slate-600">Ghi chú: ${escapeAttr(d.notes || 'Không có ghi chú')}</div>
        ${d.proof_image ? `<div>Ảnh bằng chứng: <a href="${d.proof_image}" target="_blank" class="text-brand-600 underline font-semibold">Xem hình ảnh</a></div>` : ''}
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
          <div class="font-bold text-slate-900">${escapeAttr(u.full_name)} (${escapeAttr(u.role)})</div>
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
    Kiểm tra tem QR trên kiện hàng
  `;
  document.getElementById('scanner-modal').classList.remove('hidden');
  startWebcamScanner();
}

function openShipperScannerModal() {
  STATE.currentScannerTarget = 'shipper';
  document.getElementById('scanner-title').innerHTML = `
    <i data-lucide="scan" class="w-4 h-4 text-brand-600"></i>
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
  const scanner = STATE.html5QrScanner;
  STATE.html5QrScanner = null;
  if (!scanner) return;
  try {
    scanner.stop().then(() => scanner.clear()).catch(() => {});
  } catch (e) {
    // stop() throws synchronously if the camera never started.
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
    // Step 1: check the label. This moves no money and changes nothing.
    const checkRes = await fetch('/api/buyer/check-package', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${STATE.token}`
      },
      body: JSON.stringify({ qr_token: qrToken })
    });
    if (!checkRes.ok) {
      const err = await checkRes.json();
      throw new Error(err.detail || "Tem không hợp lệ");
    }
    const info = await checkRes.json();
    const items = info.items.map(it => `  - ${it.product_name} x${it.quantity}`).join('\n');
    const cod = info.cod_amount ? `\n• Tiền COD cần trả tài xế: ${formatCurrency(info.cod_amount)}` : '\n• Đã thanh toán qua sàn, không trả thêm tiền cho tài xế';
    if (info.order_status !== 'IN_TRANSIT') {
      alert(`✅ TEM HỢP LỆ\n\n${info.message}\n\nTrạng thái đơn: ${ORDER_STATUS_TEXT[info.order_status] || info.order_status}`);
      return;
    }
    if (!confirm(`✅ TEM HỢP LỆ\n\n${info.message}\n\n• Gian hàng: ${info.shop_name}\n• Sản phẩm:\n${items}${cod}\n\nXác nhận NHẬN KIỆN này? Tiền vẫn do sàn giữ trong thời gian bạn kiểm tra hàng.`)) {
      return;
    }

    // Step 2: accept the parcel. The inspection window starts; the shop is not paid yet.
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
    alert(`📦 ĐÃ NHẬN KIỆN\n\n${data.message}`);
    loadBuyerOrders();
  } catch (err) {
    alert("❌ CẢNH BÁO AN TOÀN:\n\n" + err.message);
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
  document.getElementById('review-media').value = '';
  document.getElementById('review-modal').classList.remove('hidden');
}
function closeReviewModal() {
  document.getElementById('review-modal').classList.add('hidden');
}
async function submitReview() {
  const rating = parseInt(document.getElementById('review-rating').value);
  const comment = document.getElementById('review-comment').value.trim();
  const photos = [...document.getElementById('review-media').files];

  try {
    if (photos.length > 3) throw new Error('Chỉ được gửi tối đa 3 ảnh đánh giá.');
    const photo_urls = [];
    for (const photo of photos) {
      const body = new FormData();
      body.append('file', photo);
      const uploaded = await featureRequest('/api/reviews/upload-image', {token: STATE.token, method: 'POST', body});
      photo_urls.push(uploaded.url);
    }
    const review = await featureRequest('/api/reviews', {
      token: STATE.token,
      method: 'POST',
      body: {
        order_id: STATE.selectedReviewOrderId,
        product_id: STATE.selectedReviewProductId,
        rating: rating,
        comment: comment,
        photo_urls
      }
    });
    showToast(review.moderation_status === 'PENDING' ? 'Đánh giá đang chờ duyệt.' : 'Đã gửi đánh giá.', 'success');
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
    const data = await res.json();
    if (data.access_token) {
      // The old token was revoked with the old password; keep this device signed in.
      STATE.token = data.access_token;
      localStorage.setItem('escrow_token', data.access_token);
    }
    showToast(data.message || "Đổi mật khẩu thành công!", "success");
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
