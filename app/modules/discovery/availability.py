from fastapi import HTTPException

from app.models import Product, Shop, ShopStatus


def public_products(db):
    return db.query(Product).join(Shop).filter(Product.is_visible.is_(True), Shop.status == ShopStatus.ACTIVE)


def require_public_product(db, product_id):
    product = public_products(db).filter(Product.id == product_id).first()
    if product is None:
        raise HTTPException(404, "Sản phẩm không còn được bán.")
    return product
