"""Reconcile an existing database with the offline catalog in one transaction."""

from collections import Counter
from itertools import chain

from sqlalchemy import inspect, select, text, union

from app.catalog import (
    ACCESSORIES, BEAUTY, BOOKS, ELECTRONICS, FASHION, FOOD, HOME, SPORTS,
    assign_products, listing_fields, load_catalog,
)
from app.database import SessionLocal
from app.models import OrderItem, Product, Review, Shop

RELATED = {
    ELECTRONICS: (ACCESSORIES,), FASHION: (ACCESSORIES, SPORTS),
    HOME: (FOOD, BOOKS), BEAUTY: (ACCESSORIES, FOOD), BOOKS: (HOME,),
    FOOD: (HOME, BEAUTY), SPORTS: (FASHION, ACCESSORIES),
    ACCESSORIES: (FASHION, ELECTRONICS, BEAUTY),
}


def refresh_catalog(db_session_factory=SessionLocal):
    catalog = load_catalog()
    entries = {entry["name"]: entry for entry in catalog}
    summary = dict(updated=0, deleted=0, inserted=0)
    with db_session_factory() as db, db.begin():
        connection = db.connection()
        if connection.dialect.name == "sqlite" and not connection.connection.driver_connection.in_transaction:
            connection.exec_driver_sql("BEGIN IMMEDIATE")
        if "original_price" not in {column["name"] for column in inspect(connection).get_columns("products")}:
            db.execute(text("ALTER TABLE products ADD COLUMN original_price FLOAT"))

        shops = db.scalars(select(Shop).order_by(Shop.id)).all()
        if not shops:
            raise ValueError("Catalog refresh requires at least one shop.")
        protected_ids = set(db.scalars(union(select(OrderItem.product_id), select(Review.product_id))))
        if len(protected_ids) > len(entries):
            raise ValueError("The catalog has fewer entries than the database has products with orders or reviews.")

        products = db.scalars(select(Product).order_by(Product.id)).all()
        protected = [product for product in products if product.id in protected_ids]
        removable = [product for product in products if product.id not in protected_ids]
        assigned = {}
        available = entries.copy()
        for product in chain(protected, removable):
            if product.name in available:
                assigned[product.id] = available.pop(product.name)

        # Existing canonical rows normally keep their listings. Free unreferenced
        # rows if the protected rows would otherwise exhaust the catalog.
        unmatched = [product for product in protected if product.id not in assigned]
        for product in reversed(removable):
            if len(available) >= len(unmatched):
                break
            if product.id in assigned:
                entry = assigned.pop(product.id)
                available[entry["name"]] = entry

        for product in unmatched:
            match = min(
                (entry for entry in available.values() if entry["category"] == product.category),
                key=lambda entry: abs(entry["price"] - product.price),
                default=None,
            )
            if match is not None:
                assigned[product.id] = available.pop(match["name"])

        for product in unmatched:
            if product.id in assigned:
                continue
            nearby = RELATED.get(product.category, ())
            entry = min(available.values(), key=lambda item: (
                nearby.index(item["category"]) if item["category"] in nearby else len(nearby),
                abs(item["price"] - product.price),
                item["name"],
            ))
            assigned[product.id] = available.pop(entry["name"])

        counts = Counter()
        for product in products:
            entry = assigned.get(product.id)
            if entry is None:
                db.delete(product)
                summary["deleted"] += 1
                continue
            counts[product.shop_id] += 1
            changes = {key: value for key, value in listing_fields(entry).items() if getattr(product, key) != value}
            for key, value in changes.items():
                setattr(product, key, value)
            summary["updated"] += bool(changes)

        # Flush deletions before inserting, including on databases with a unique name index.
        db.flush()
        for fields in assign_products((entry for entry in catalog if entry["name"] in available), shops, counts):
            db.add(Product(**fields))
            summary["inserted"] += 1

    return summary


if __name__ == "__main__":
    result = refresh_catalog()
    print("Catalog refresh: " + ", ".join(f"{count} {action}" for action, count in result.items()) + ".")

