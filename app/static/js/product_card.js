// Product card shared by the storefront and the product detail page.
const PRODUCT_IMAGE_FALLBACK = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='300' height='300' viewBox='0 0 300 300'%3E%3Crect width='300' height='300' fill='%23f1f5f9'/%3E%3Cg fill='none' stroke='%23cbd5e1' stroke-width='8' stroke-linejoin='round' stroke-linecap='round'%3E%3Cpath d='M105 125h90l10 75h-110z'/%3E%3Cpath d='M125 125v-15a25 25 0 0 1 50 0v15'/%3E%3C/g%3E%3C/svg%3E";

function escapeAttr(value) {
  const div = document.createElement('div');
  div.textContent = value == null ? '' : String(value);
  return div.innerHTML.replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

function formatVnd(value) {
  return new Intl.NumberFormat('vi-VN').format(Math.round(value || 0)) + 'đ';
}

// 1250 -> "1,2k"
function formatCompact(value) {
  const n = value || 0;
  if (n < 1000) return String(n);
  return (n / 1000).toFixed(1).replace('.0', '').replace('.', ',') + 'k';
}

function productImage(p) {
  return (p.images_list && p.images_list[0]) || p.images || PRODUCT_IMAGE_FALLBACK;
}

function productCardHtml(p) {
  const name = escapeAttr(p.name);
  return `
    <a href="/product/${p.id}" class="product-card group bg-white border border-transparent hover:border-brand-500 hover:-translate-y-0.5 hover:shadow-md transition rounded-sm overflow-hidden flex flex-col">
      <div class="relative aspect-square bg-slate-100">
        <img src="${escapeAttr(productImage(p))}" alt="${name}" loading="lazy" class="absolute inset-0 w-full h-full object-cover"
             onerror="this.onerror=null;this.src=PRODUCT_IMAGE_FALLBACK">
        ${p.discount_percent > 0 ? `<span class="absolute top-0 right-0 bg-brand-100 text-brand-600 text-[11px] font-bold px-1.5 py-0.5">-${p.discount_percent}%</span>` : ''}
        ${p.stock_quantity <= 0 ? `<span class="absolute inset-0 bg-black/40 text-white text-xs font-bold flex items-center justify-center">Hết hàng</span>` : ''}
      </div>
      <div class="p-2 flex flex-col gap-1 flex-1">
        <h3 class="text-xs text-slate-800 leading-4 h-8 overflow-hidden line-clamp-2">${name}</h3>
        <span class="self-start text-[10px] text-emerald-700 border border-emerald-600/50 px-1 rounded-sm">Giữ tiền đến khi nhận</span>
        <div class="mt-auto pt-1 flex items-baseline gap-1 flex-wrap">
          <span class="text-brand-600 font-semibold text-sm">${formatVnd(p.price)}</span>
          ${p.discount_percent > 0 ? `<span class="text-slate-400 text-[11px] line-through">${formatVnd(p.original_price)}</span>` : ''}
        </div>
        <div class="flex items-center justify-between text-[11px] text-slate-500">
          <span class="text-amber-500">★ <span class="text-slate-600">${p.avg_rating || 0}</span></span>
          <span>Đã bán ${formatCompact(p.sold_count)}</span>
        </div>
        ${p.shop_location ? `<div class="text-[11px] text-slate-400 truncate">${escapeAttr(p.shop_location)}</div>` : ''}
      </div>
    </a>
  `;
}
