"""
Dev-only: downloads real product data and photos for the demo catalog. Needs network.

    venv/Scripts/python.exe tools/fetch_catalog_sources.py

Writes raw source records to data/raw/*.json and resized photos to app/static/catalog/.
Every photo is fetched once; reruns skip files that already exist. data/catalog.json
(the curated Vietnamese catalog) is built from these raw files and is what seeding reads.
"""
import hashlib
import io
import json
import re
import sys
import time
import unicodedata
from pathlib import Path

import httpx
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
IMAGES = ROOT / "app" / "static" / "catalog"
HEADERS = {"User-Agent": "BinhAnMart-student-demo/1.0 (university course project)"}
MAX_SIDE = 600
SKIP_DUMMY_CATEGORIES = {"vehicle", "motorcycle"}


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60] or "item"


def flatten(img: Image.Image) -> Image.Image:
    """JPEG has no transparency: put see-through product cut-outs on white, not the default black."""
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        background = Image.new("RGB", rgba.size, "white")
        background.paste(rgba, mask=rgba.getchannel("A"))
        return background
    return img.convert("RGB")


def save_image(client: httpx.Client, url: str, name: str, seen_hashes: set) -> str | None:
    """Downloads, resizes and stores one photo. Returns its /static URL, or None if unusable or a duplicate."""
    path = IMAGES / f"{name}.jpg"
    if path.exists():
        digest = hashlib.sha1(path.read_bytes()).hexdigest()
        if digest in seen_hashes:
            return None
        seen_hashes.add(digest)
        return f"/static/catalog/{path.name}"
    try:
        res = client.get(url, timeout=30, follow_redirects=True)
        res.raise_for_status()
        img = Image.open(io.BytesIO(res.content))
        if min(img.size) < 100:  # Open Library answers a missing cover with a 1x1 GIF.
            return None
        img = flatten(img)
        img.thumbnail((MAX_SIDE, MAX_SIDE))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=80, optimize=True)
    except Exception as exc:  # A broken source image just means one fewer photo.
        print(f"  skip {url}: {exc}", file=sys.stderr)
        return None
    digest = hashlib.sha1(buf.getvalue()).hexdigest()
    if digest in seen_hashes:
        return None
    seen_hashes.add(digest)
    path.write_bytes(buf.getvalue())
    return f"/static/catalog/{path.name}"


def fetch_dummyjson(client, seen):
    data = client.get("https://dummyjson.com/products?limit=0").json()["products"]
    records = []
    for p in data:
        if p["category"] in SKIP_DUMMY_CATEGORIES:
            continue
        slug = f"dj-{p['id']}-{slugify(p['title'])}"
        urls = [p["thumbnail"]] + [u for u in p.get("images", []) if u != p["thumbnail"]]
        local = [u for u in (save_image(client, url, f"{slug}-{i}", seen) for i, url in enumerate(urls[:4])) if u]
        if not local:
            continue
        records.append({
            "source": "dummyjson", "source_url": f"https://dummyjson.com/products/{p['id']}",
            "title": p["title"], "brand": p.get("brand"), "category": p["category"],
            "description": p.get("description"), "price_usd": p.get("price"),
            "discount_percent": p.get("discountPercentage"), "rating": p.get("rating"),
            "stock": p.get("stock"), "tags": p.get("tags", []), "images": local,
        })
    print(f"dummyjson: {len(records)} products")
    return records


def fetch_openfoodfacts(client, seen, target=260, host="world.openfoodfacts.org", prefix="off",
                        source="openfoodfacts", country="vietnam"):
    """Open Food Facts and its sister Open Beauty Facts share one API."""
    records, names = [], set()
    failures = 0
    for page in range(1, 30):
        if len(records) >= target or failures >= 4:
            break
        params = {
            "page_size": 100, "page": page,
            "fields": "code,product_name,product_name_vi,product_name_en,brands,image_front_url,categories_tags_en,quantity",
        }
        if country:
            params["countries_tags_en"] = country
        res = client.get(f"https://{host}/api/v2/search", params=params, timeout=60)
        if res.status_code != 200:
            print(f"  {source} page {page}: HTTP {res.status_code}", file=sys.stderr)
            failures += 1
            time.sleep(5)
            continue
        products = res.json().get("products", [])
        if not products:
            break
        for p in products:
            name = (p.get("product_name_vi") or p.get("product_name") or p.get("product_name_en") or "").strip()
            img = p.get("image_front_url")
            key = name.lower()
            if not name or not img or len(name) < 4 or key in names:
                continue
            local = save_image(client, img, f"{prefix}-{p['code']}", seen)
            if not local:
                continue
            names.add(key)
            records.append({
                "source": source, "source_url": f"https://{host}/product/{p['code']}",
                "title": name, "brand": p.get("brands"), "quantity": p.get("quantity"),
                "categories": p.get("categories_tags_en", [])[:6], "images": [local],
            })
            if len(records) >= target:
                break
        time.sleep(2)  # Open Food Facts asks clients to stay well under its search rate limit.
    print(f"{source}: {len(records)} products")
    return records


def fetch_openbeautyfacts(client, seen):
    return fetch_openfoodfacts(client, seen, target=180, host="world.openbeautyfacts.org", prefix="obf",
                               source="openbeautyfacts", country=None)


def fetch_fakestore(client, seen):
    records = []
    for p in client.get("https://fakestoreapi.com/products", timeout=60).json():
        local = save_image(client, p["image"], f"fs-{p['id']}-{slugify(p['title'])}", seen)
        if local:
            records.append({
                "source": "fakestoreapi", "source_url": f"https://fakestoreapi.com/products/{p['id']}",
                "title": p["title"], "category": p["category"], "description": p["description"],
                "price_usd": p["price"], "images": [local],
            })
    print(f"fakestoreapi: {len(records)} products")
    return records


BOOK_QUERIES = [
    ("language:vie", 150),
    ("subject:software engineering", 12), ("subject:computer programming", 10),
    ("subject:business", 10), ("subject:self-help", 10), ("subject:children's literature", 10),
    ("subject:fantasy", 8), ("subject:history", 8), ("subject:cooking", 6), ("subject:economics", 6),
]


def fetch_openlibrary(client, seen):
    records, titles = [], set()
    for query, limit in BOOK_QUERIES:
        res = client.get("https://openlibrary.org/search.json", params={
            "q": query, "fields": "key,title,author_name,cover_i,language,first_publish_year,subject",
            "limit": min(limit * 3, 300),
        }, timeout=60)
        if res.status_code != 200:
            continue
        taken = 0
        for doc in res.json().get("docs", []):
            if taken >= limit:
                break
            title = (doc.get("title") or "").strip()
            if not doc.get("cover_i") or not title or title.lower() in titles:
                continue
            local = save_image(client, f"https://covers.openlibrary.org/b/id/{doc['cover_i']}-M.jpg",
                               f"ol-{doc['cover_i']}", seen)
            if not local:
                continue
            titles.add(title.lower())
            taken += 1
            records.append({
                "source": "openlibrary", "source_url": f"https://openlibrary.org{doc['key']}",
                "title": title, "authors": doc.get("author_name", [])[:3], "languages": doc.get("language", []),
                "year": doc.get("first_publish_year"), "subjects": (doc.get("subject") or [])[:6],
                "query": query, "images": [local],
            })
        time.sleep(1)
    print(f"openlibrary: {len(records)} books")
    return records


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    IMAGES.mkdir(parents=True, exist_ok=True)
    seen: set = set()
    with httpx.Client(headers=HEADERS) as client:
        sources = (("dummyjson", fetch_dummyjson), ("openfoodfacts", fetch_openfoodfacts),
                   ("openbeautyfacts", fetch_openbeautyfacts), ("fakestore", fetch_fakestore),
                   ("openlibrary", fetch_openlibrary))
        for name, fetch in sources:
            records = fetch(client, seen)
            out = RAW / f"{name}.json"
            if not records and out.exists():
                print(f"  {name}: nothing fetched, keeping the previous {out.name}")
                continue
            out.write_text(json.dumps(records, ensure_ascii=False, indent=1), encoding="utf-8")
    size = sum(p.stat().st_size for p in IMAGES.glob("*.jpg"))
    print(f"images: {len(list(IMAGES.glob('*.jpg')))} files, {size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
