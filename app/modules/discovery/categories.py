from app import catalog
from app.models import Category


# The catalog mixes Vietnamese titles and imported English names.
SUBCATEGORIES = {
    catalog.ELECTRONICS: (
        ("Ốp lưng", ("ốp", "case", "cover")),
        ("Máy tính & Máy tính bảng", ("laptop", "ipad", "tablet", "pc", "máy tính")),
        ("Phụ kiện điện thoại", ("củ sạc", "giá điện thoại", "sạc dự phòng", "gậy chụp", "chân máy")),
        ("Điện thoại", ("iphone", "galaxy", "oppo", "realme", "vivo", "điện thoại", "smartphone")),
        ("Âm thanh", ("loa", "tai nghe", "speaker", "earphone", "airpods", "headphone")),
        ("Phụ kiện điện tử", ()),
    ),
    catalog.FASHION: (
        ("Giày dép", ("giày", "dép", "shoe", "sandal", "sneaker", "slipper", "boot")),
        ("Váy & Đầm", ("váy", "đầm", "dress", "frock", "skirt", "gown")),
        ("Túi & Balo", ("túi", "balo", "bag", "backpack")),
        ("Quần áo", ()),
    ),
    catalog.HOME: (
        ("Nội thất", ("bàn", "ghế", "tủ", "giường", "sofa", "chair", "table", "bed")),
        ("Nhà bếp", ("chảo", "nồi", "dao", "kitchen", "pan", "knife", "bowl", "pot")),
        ("Đồ gia dụng", ()),
    ),
    catalog.BEAUTY: (
        ("Trang điểm", ("son", "mascara", "lipstick", "makeup", "phấn", "eyeshadow")),
        ("Hương thơm", ("nước hoa", "perfume", "eau de", "parfum")),
        ("Chăm sóc da & Tóc", ()),
    ),
    catalog.BOOKS: (
        ("Văn phòng phẩm", ("bút", "notebook", "pen set", "sổ tay", "stationery")),
        ("Sách", ()),
    ),
    catalog.FOOD: (
        ("Đồ uống", ("sữa", "trà", "bia", "coffee", "tea", "juice", "drink", "milk", "nước")),
        ("Bánh kẹo", ("bánh", "kẹo", "chocolate", "biscuit", "cookie", "snack")),
        ("Thực phẩm & Gia vị", ()),
    ),
    catalog.SPORTS: (
        ("Bóng & Dụng cụ thi đấu", ("bóng", "ball", "tennis", "cricket", "golf", "racket")),
        ("Tập luyện & Dã ngoại", ()),
    ),
    catalog.ACCESSORIES: (
        ("Đồng hồ", ("đồng hồ", "watch", "casio")),
        ("Trang sức", ("nhẫn", "bông tai", "dây chuyền", "ring", "earring", "gold", "silver", "bracelet")),
        ("Túi & Phụ kiện", ()),
    ),
}


def subcategory_name(category, product_name):
    name = product_name.casefold()
    return next(label for label, keywords in SUBCATEGORIES.get(category, (("Sản phẩm khác", ()),))
                if not keywords or any(word in name for word in keywords))


def assign_category(db, product, categories):
    parent_key = (None, product.category)
    parent = categories.get(parent_key)
    if parent is None:
        parent = categories[parent_key] = Category(name=product.category)
        db.add(parent)
        db.flush()
    label = subcategory_name(product.category, product.name)
    key = (parent.id, label)
    child = categories.get(key)
    if child is None:
        child = categories[key] = Category(name=label, parent_id=parent.id)
        db.add(child)
        db.flush()
    product.category_id = child.id


def category_index(db):
    return {(row.parent_id, row.name): row for row in db.query(Category).all()}


def seed_category_tree(db):
    categories = category_index(db)
    for name, children in SUBCATEGORIES.items():
        if (None, name) not in categories:
            parent = categories[None, name] = Category(name=name)
            db.add(parent)
            db.flush()
        parent = categories[None, name]
        for label, _ in children:
            if (parent.id, label) not in categories:
                child = categories[parent.id, label] = Category(name=label, parent_id=parent.id)
                db.add(child)
    db.flush()
    return categories
