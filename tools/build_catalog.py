"""Build the offline Vietnamese catalog from the reviewed source records."""

import argparse
import hashlib
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.catalog import (  # noqa: E402
    ACCESSORIES, BEAUTY, BOOKS, ELECTRONICS, FASHION, FOOD, HOME, SPORTS,
    CATALOG_PATH,
)

DATA = ROOT / "data"
PHOTO_DIR = ROOT / "app" / "static" / "catalog"
PHOTO_URL = re.compile(r"/static/catalog/([a-z0-9-]+\.jpg)")
DJ_CATEGORIES = {
    **dict.fromkeys(("beauty", "fragrances", "skin-care"), BEAUTY),
    **dict.fromkeys(("furniture", "home-decoration", "kitchen-accessories"), HOME),
    **dict.fromkeys(("laptops", "smartphones", "tablets", "mobile-accessories"), ELECTRONICS),
    **dict.fromkeys(("mens-shirts", "mens-shoes", "tops", "womens-bags", "womens-dresses", "womens-shoes"), FASHION),
    **dict.fromkeys(("mens-watches", "womens-watches", "sunglasses", "womens-jewellery"), ACCESSORIES),
    "groceries": FOOD,
    "sports-accessories": SPORTS,
}
FS_CATEGORIES = {
    "electronics": ELECTRONICS, "men's clothing": FASHION,
    "women's clothing": FASHION, "jewelery": ACCESSORIES,
}
CREDITS = """# Nguồn ảnh danh mục Bình An Mart

Mỗi mục trong `data/catalog.json` ghi nguồn và đường dẫn tới bản ghi gốc.
Các tệp JPEG lưu tại đây đã được chuyển đổi và thu nhỏ để dùng trong bản demo.
Tên, mô tả và giá tiếng Việt được biên tập cho danh mục demo.

- [DummyJSON](https://dummyjson.com/) cung cấp dữ liệu và ảnh minh họa sản phẩm mẫu. [Kho mã DummyJSON](https://github.com/Ovi/DummyJSON) công bố giấy phép MIT cho dự án. Quyền đối với ảnh và nhãn hiệu bên thứ ba thuộc các chủ sở hữu tương ứng.
- [Fake Store API](https://fakestoreapi.com/) cung cấp dữ liệu thử nghiệm và ảnh đi kèm. [Kho mã Fake Store API](https://github.com/keikaavousi/fake-store-api) công bố giấy phép MIT cho dự án. Quyền đối với ảnh và nhãn hiệu bên thứ ba thuộc các chủ sở hữu tương ứng.
- [Open Food Facts](https://world.openfoodfacts.org/) và người đóng góp cung cấp ảnh theo [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) và dữ liệu theo [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Xem [điều khoản sử dụng dữ liệu](https://world.openfoodfacts.org/data). Các bản ảnh đã thu nhỏ giữ cùng giấy phép.
- [Open Beauty Facts](https://world.openbeautyfacts.org/) và người đóng góp cung cấp ảnh theo [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) và dữ liệu theo [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Xem [điều khoản sử dụng dữ liệu](https://world.openbeautyfacts.org/data). Các bản ảnh đã thu nhỏ giữ cùng giấy phép.
- [Open Library Covers](https://openlibrary.org/dev/docs/api/covers) của Internet Archive cung cấp ảnh bìa. Quyền đối với từng bìa có thể phụ thuộc vào ấn bản và chủ sở hữu quyền tương ứng.
"""


def photo_file(url):
    match = PHOTO_URL.fullmatch(url)
    if match is None:
        raise ValueError(f"Expected a local catalog JPEG: {url}")
    path = PHOTO_DIR / match[1]
    if path.resolve().parent != PHOTO_DIR or path.is_symlink():
        raise ValueError(f"Image path leaves the catalog directory: {path}")
    return path


def local_photos(urls, used_hashes, used_paths):
    """Keep the reviewed main photo and omit repeated or missing gallery shots."""
    images = []
    hashes = set()
    for index, url in enumerate(urls):
        path = photo_file(url)
        content = path.read_bytes() if path.is_file() else b""
        digest = hashlib.sha256(content).digest()
        if (not content.startswith(b"\xff\xd8") or url in used_paths or url in images
                or digest in used_hashes or digest in hashes):
            if index == 0:
                return [], set()
            continue
        images.append(url)
        hashes.add(digest)
    return images, hashes


def category_for(source, record):
    if source == "dummyjson":
        return {41: HOME, 89: SPORTS}.get(int(record["source_url"].rsplit("/", 1)[1]), DJ_CATEGORIES[record["category"]])
    if source == "fakestore":
        return {15: SPORTS, 17: SPORTS, 19: SPORTS}.get(int(record["source_url"].rsplit("/", 1)[1]), FS_CATEGORIES[record["category"]])
    if source == "openbeautyfacts":
        return HOME if record["source_url"].rsplit("/", 1)[1] in {
            "5038581189383", "5038581189338", "26027715",
        } else BEAUTY
    return FOOD if source == "openfoodfacts" else BOOKS


def curated_rows(source, raw_path):
    content = raw_path.read_text(encoding="utf-8").strip()
    records = {
        record["source_url"].rstrip("/").rsplit("/", 1)[1]: record
        for record in (json.loads(content) if content else [])
    }
    if not records:
        return
    for line in (DATA / f"{source}.vi.txt").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            item_id, *copy = line.split("|")
            if item_id in records:
                yield records[item_id], copy


def build():
    catalog = []
    used_images, used_hashes, used_names = set(), set(), set()
    missing_photos = []
    for source in ("dummyjson", "fakestore", "openfoodfacts", "openbeautyfacts", "openlibrary"):
        raw_path = DATA / "raw" / f"{source}.json"
        if not raw_path.is_file() or not raw_path.stat().st_size:
            if source in {"openfoodfacts", "openbeautyfacts"}:
                continue
            raise FileNotFoundError(raw_path)
        for record, copy in curated_rows(source, raw_path):
            url = record["source_url"]
            rng = random.Random(url)
            if source == "openlibrary":
                price_band, description = copy
                name = f"Sách {record['title']}"
                price = rng.choice({
                    "children": (89, 109, 129, 149),
                    "trade": (119, 139, 159, 179, 219, 249),
                    "technical": (259, 299, 349, 399, 459, 499),
                }[price_band]) * 1000
            else:
                price_in_thousands, name, description = copy
                price = int(price_in_thousands) * 1000
            if name.casefold() in used_names:
                raise ValueError(f"Duplicate curated name: {name}")
            images, hashes = local_photos(record["images"], used_hashes, used_images)
            if not images:
                missing_photos.append(url)
                continue
            used_names.add(name.casefold())
            used_images.update(images)
            used_hashes.update(hashes)
            original_price = None
            if rng.random() < 0.30 or url == "https://fakestoreapi.com/products/13":
                original_price = round(price / (1 - rng.randint(16, 35) / 100), -3)
            rating = round(max(3.8, min(5.0, record.get("rating") or rng.uniform(4.1, 5))), 1)
            stock = record.get("stock", rng.randint(8, 85))
            if url == "https://fakestoreapi.com/products/12":
                stock = 3
            elif url == "https://fakestoreapi.com/products/2":
                stock = 4
            catalog.append({
                "name": name, "description": description, "category": category_for(source, record),
                "price": price, "original_price": original_price, "stock_quantity": stock,
                "sold_count": rng.randint(8, 480), "rating": rating, "images": images,
                "source": record["source"], "source_url": url,
            })
    if missing_photos:
        print("Skipped missing or duplicate main photos:", ", ".join(missing_photos))
    if not catalog:
        raise ValueError("No usable catalog products were found.")
    catalog.sort(key=lambda entry: hashlib.sha256(entry["source_url"].encode()).digest())
    return catalog, used_images


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prune", action="store_true", help="delete unused JPEG files from app/static/catalog")
    args = parser.parse_args()
    if PHOTO_DIR.resolve() != PHOTO_DIR:
        raise ValueError(f"Unexpected catalog directory: {PHOTO_DIR.resolve()}")
    catalog, used_images = build()
    CATALOG_PATH.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (PHOTO_DIR / "CREDITS.md").write_text(CREDITS, encoding="utf-8")
    if args.prune:
        unused = [
            photo_file(f"/static/catalog/{path.name}")
            for path in PHOTO_DIR.glob("*.jpg")
            if f"/static/catalog/{path.name}" not in used_images
        ]
        for path in unused:
            path.unlink()
        print(f"Removed {len(unused)} unused JPEGs.")
    print(f"{len(catalog)} products and {len(used_images)} photos")
    print(dict(Counter(entry["source"] for entry in catalog)))


if __name__ == "__main__":
    main()

