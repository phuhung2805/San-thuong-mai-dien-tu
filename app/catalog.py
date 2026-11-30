"""Load the offline catalog and distribute its listings across demo shops."""

import json
from collections import Counter
from pathlib import Path

ELECTRONICS = "Điện tử & Công nghệ"
FASHION = "Thời trang nam & nữ"
HOME = "Nhà cửa & Đời sống"
BEAUTY = "Mỹ phẩm & Chăm sóc cá nhân"
BOOKS = "Sách & Văn phòng phẩm"
FOOD = "Bách hóa & Thực phẩm"
SPORTS = "Thể thao & Dã ngoại"
ACCESSORIES = "Đồng hồ & Phụ kiện"
CATEGORIES = (ELECTRONICS, FASHION, HOME, BEAUTY, BOOKS, FOOD, SPORTS, ACCESSORIES)
CATALOG_PATH = Path(__file__).resolve().parents[1] / "data" / "catalog.json"
EXTRA_SHOP_LIMIT = 60
EXTRA_SHOP_NAMES = (
    "Kỳ Lừa Gia Dụng", "Thiên Ấn Lifestyle", "Nha Trang Select", "Cao Nguyên Tiện Ích",
)
SHOP_SPECIALTIES = {
    "TechStore Official Hà Nội": (ELECTRONICS, ACCESSORIES),
    "FashionHub Lifestyle Sài Gòn": (FASHION, ACCESSORIES, SPORTS),
    "Gia Dụng Thông Minh Thái Nguyên": (HOME, FOOD),
    "BeautyCare Center Đà Nẵng": (BEAUTY,),
    "Tiệm Sách Tri Thức Hoàn Kiếm": (BOOKS,),
    "Digital Zone Cần Thơ": (ELECTRONICS, ACCESSORIES),
    "Văn Phòng Phẩm & Quà Tặng Hải Phòng": (BOOKS, ACCESSORIES, HOME),
    "Siêu Thị Tiện Ích Bình Dương": (FOOD, HOME, SPORTS),
    EXTRA_SHOP_NAMES[0]: (HOME, FOOD, BEAUTY, BOOKS),
    EXTRA_SHOP_NAMES[1]: (FASHION, BEAUTY, ACCESSORIES, BOOKS),
    EXTRA_SHOP_NAMES[2]: (SPORTS, ACCESSORIES, BOOKS, BEAUTY),
    EXTRA_SHOP_NAMES[3]: (FOOD, ELECTRONICS, HOME, BOOKS),
}
ESSENTIAL_URLS = (
    "https://dummyjson.com/products/100",
    "https://fakestoreapi.com/products/12",
    "https://fakestoreapi.com/products/13",
    "https://fakestoreapi.com/products/2",
    "https://fakestoreapi.com/products/1",
)

DISPLAY_FIELDS = ("name", "description", "category", "price", "original_price", "images")


def load_catalog():
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


def listing_fields(entry):
    fields = {key: entry[key] for key in DISPLAY_FIELDS}
    fields["images"] = json.dumps(entry["images"], ensure_ascii=False)
    return fields


def product_fields(entry, shop_id):
    return {
        **listing_fields(entry),
        "shop_id": shop_id,
        "stock_quantity": entry["stock_quantity"],
        "sold_count": entry["sold_count"],
        "rating": entry["rating"],
    }


def product_images(serialized):
    if not serialized:
        return []
    try:
        images = json.loads(serialized)
    except ValueError:
        return [url.strip() for url in serialized.split(",") if url.strip()]
    if isinstance(images, list):
        return [url.strip() for url in images if isinstance(url, str) and url.strip()]
    return []


def extra_shop_catalog(catalog):
    """Reserve four sets of listings while keeping each category in the base demo."""
    pool = [entry for entry in catalog if entry["source_url"] not in ESSENTIAL_URLS]
    remaining = Counter(entry["category"] for entry in pool)
    minimum = {category: count // (3 if category == HOME else 2) for category, count in remaining.items()}
    selections = {name: [] for name in EXTRA_SHOP_NAMES}
    for _ in range(EXTRA_SHOP_LIMIT):
        for name, entries in selections.items():
            specialties = SHOP_SPECIALTIES[name]

            def priority(entry):
                category = entry["category"]
                rank = specialties.index(category) if category in specialties else len(specialties)
                return remaining[category] <= minimum[category], rank, -remaining[category]

            if pool:
                chosen = min(pool, key=priority)
                pool.remove(chosen)
                remaining[chosen["category"]] -= 1
                entries.append(chosen)
    return selections


def assign_products(entries, shops, counts=None):
    """Prefer a matching specialty and balance load among eligible shops."""
    counts = Counter(counts or {})
    shops = sorted(shops, key=lambda shop: shop.id)
    if not shops:
        return
    for entry in entries:
        category = entry["category"]

        def priority(shop):
            specialties = SHOP_SPECIALTIES.get(shop.shop_name)
            if specialties is None:
                return counts[shop.id] + 6, shop.id
            if category in specialties:
                return counts[shop.id] * 0.5 + specialties.index(category), shop.id
            return counts[shop.id] + 100, shop.id

        shop = min(shops, key=priority)
        counts[shop.id] += 1
        yield product_fields(entry, shop.id)

