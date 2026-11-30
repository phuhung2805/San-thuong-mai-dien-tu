from datetime import datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.catalog import CATEGORIES, SHOP_SPECIALTIES
from app.config import settings
from app.database import Base, SessionLocal
from app.models import (
    AuditLog, DisputeStatus, EscrowStatus, Order, OrderStatus, PackageStatus,
    Shop, User, UserRole, WalletTransaction,
)
from app.modules.order.service import calculate_shipping_fee, distance_to_shop
from app.security import verify_package_token
from seed_data import seed
from seed_extra import seed_extra


def _row_counts(db):
    return {table.name: db.scalar(select(func.count()).select_from(table))
            for table in Base.metadata.sorted_tables}


def test_seed_extra_is_additive_idempotent_and_consistent():
    seed()
    with SessionLocal() as db:
        existing = User(email="custom@customer.vn", full_name="Người mua có sẵn",
                        role=UserRole.BUYER, password_hash="existing-hash", fraud_score=23)
        db.add(existing)
        db.commit()
        original_users = {user.id: (user.email, user.password_hash, user.fraud_score)
                          for user in db.query(User)}
        original_orders = {order.id: order.status for order in db.query(Order)}
        original_shops = {shop.id for shop in db.query(Shop)}
        before = _row_counts(db)

    assert seed_extra() == {"accounts": 11, "shops": 4, "products": 240, "orders": 40}
    with SessionLocal() as db:
        after = _row_counts(db)
    assert seed_extra() is None

    with SessionLocal() as db:
        assert _row_counts(db) == after
        assert after["users"] == before["users"] + 11
        assert after["shops"] == before["shops"] + 4
        assert after["products"] == before["products"] + 240
        assert after["orders"] == before["orders"] + 40
        users = db.query(User).all()
        assert len({user.email for user in users}) == len(users)
        assert {user.id: (user.email, user.password_hash, user.fraud_score)
                for user in users if user.id in original_users} == original_users
        for number in range(2, 7):
            assert any(user.email == f"buyer{number}@customer.vn" and user.role == UserRole.BUYER
                       for user in users)

        orders = db.query(Order).all()
        assert {order.status for order in orders} == {
            value for key, value in vars(OrderStatus).items() if key.isupper()
        }
        assert {order.id: order.status for order in orders if order.id in original_orders} == original_orders
        extra_orders = [order for order in orders if order.id not in original_orders]
        assert len({order.buyer_id for order in extra_orders}) == 5
        assert any(order.shop_id in original_shops for order in extra_orders)
        assert any(order.shop_id not in original_shops for order in extra_orders)

        payouts = db.query(WalletTransaction).filter_by(transaction_type="PAYOUT_RELEASE").all()
        for order in orders:
            assert order.escrow.amount == order.final_amount
            credits = [entry for entry in payouts if entry.order_id == order.id]
            if order.escrow.status == EscrowStatus.RELEASED:
                assert len(credits) == 1
                assert credits[0].shop_id == order.shop_id
                assert credits[0].amount == order.escrow.net_payout
                assert order.escrow.commission_fee + credits[0].amount == pytest.approx(order.final_amount)
            else:
                assert not credits

        for shop in db.query(Shop):
            balance = 0
            # seed() already puts the opening balance in an INITIAL_BALANCE transaction.
            for entry in sorted(shop.wallet_transactions, key=lambda transaction: transaction.id):
                balance += entry.amount
                assert entry.balance_after == pytest.approx(balance)
            assert shop.wallet_balance == pytest.approx(balance)
            if shop.id not in original_shops:
                assert len(shop.products) == 60
                assert {product.category for product in shop.products} <= set(CATEGORIES)
                assert sum(product.category in SHOP_SPECIALTIES[shop.shop_name]
                           for product in shop.products) > len(shop.products) / 2
                assert any(product.original_price > product.price for product in shop.products
                           if product.original_price is not None)

        now = datetime.utcnow()
        deadlines = []
        for order in extra_orders:
            assert now - timedelta(days=60) <= order.created_at <= now
            assert order.shipping_fee == calculate_shipping_fee(
                distance_to_shop(order.shop, order.buyer_latitude, order.buyer_longitude)
            )
            history = order.status_history
            assert history[0].old_status is None
            assert history[-1].new_status == order.status
            assert [entry.new_status for entry in history[:-1]] == [entry.old_status for entry in history[1:]]
            assert db.query(AuditLog).filter_by(order_id=order.id).count() >= len(history)
            if order.packages:
                assert verify_package_token(order.packages[0].qr_code_data, order.shop.shop_secret)["valid"]
            if order.status == OrderStatus.DELIVERED_VERIFIED:
                assert order.escrow.status == EscrowStatus.HELD
                package = order.packages[0]
                assert package.status == PackageStatus.DELIVERED
                assert order.escrow.release_at == package.verified_at + timedelta(days=settings.INSPECTION_DAYS)
                deadlines.append(order.escrow.release_at)
        assert min(deadlines) < now < max(deadlines)
        assert {dispute.status for order in extra_orders for dispute in order.disputes} == {
            DisputeStatus.OPEN, DisputeStatus.REJECTED, DisputeStatus.RESOLVED,
        }
        assert any(review.is_verified_purchase for order in extra_orders
                   if order.status == OrderStatus.COMPLETED for review in order.reviews)
