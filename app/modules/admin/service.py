from sqlalchemy.orm import Session
from sqlalchemy import func
from app.models import (
    Order, OrderStatus, Package, PackageStatus, EscrowWallet, EscrowStatus,
    User, UserRole, Dispute, DisputeStatus, AuditLog
)
from app.schemas import AdminDashboardStats
from app.modules.dispute.service import calculate_user_fraud_score
from app.modules.escrow.service import release_due_escrows

def get_admin_dashboard_metrics(db: Session) -> AdminDashboardStats:
    release_due_escrows(db)
    # 1. Total GMV: sum of final_amount of valid orders (excluding cancelled)
    gmv = db.query(func.sum(Order.final_amount)).filter(Order.status != OrderStatus.CANCELLED).scalar() or 0.0

    # 2. Total Commission: sum of commission_fee in EscrowWallets
    commission = db.query(func.sum(EscrowWallet.commission_fee)).filter(
        EscrowWallet.status == EscrowStatus.RELEASED
    ).scalar() or 0.0

    # 3. Net Payout released to sellers
    net_payout = db.query(func.sum(EscrowWallet.net_payout)).filter(
        EscrowWallet.status == EscrowStatus.RELEASED
    ).scalar() or 0.0

    escrow_holding = db.query(func.sum(EscrowWallet.amount)).filter(
        EscrowWallet.status.in_([EscrowStatus.HELD, EscrowStatus.DISPUTED])
    ).scalar() or 0.0

    # 4. Active counts
    active_sellers = db.query(User).filter(User.role == UserRole.SHOP).count()
    active_shippers = db.query(User).filter(User.role == UserRole.SHIPPER).count()
    total_orders = db.query(Order).count()
    total_packages = db.query(Package).count()

    # 5. Safe Delivery Rate (%): of the parcels whose delivery has finished, the share that reached
    # the buyer (scanned) without any dispute. Failed deliveries and disputed parcels count against it.
    finished = db.query(Package).filter(
        Package.status.in_([PackageStatus.DELIVERED, PackageStatus.DELIVERY_FAILED])
    ).count()
    disputed_order_ids = db.query(Dispute.order_id)
    safe_count = db.query(Package).filter(
        Package.status == PackageStatus.DELIVERED,
        Package.order_id.notin_(disputed_order_ids)
    ).count()
    safe_rate = 100.0 if finished == 0 else round((safe_count / finished) * 100.0, 1)

    # 6. Fraud and Dispute indicators
    dispute_count = db.query(Dispute).count()
    open_dispute_count = db.query(Dispute).filter(
        Dispute.status.in_([DisputeStatus.OPEN, DisputeStatus.INVESTIGATING])
    ).count()
    flagged_fraud_count = db.query(User).filter(User.fraud_score >= 20).count()

    # 7. Order Status Distribution for Chart.js
    statuses = [
        OrderStatus.PENDING,
        OrderStatus.PAID_ESCROW,
        OrderStatus.PACKED,
        OrderStatus.IN_TRANSIT,
        OrderStatus.DELIVERED_VERIFIED,
        OrderStatus.COMPLETED,
        OrderStatus.DELIVERY_FAILED,
        OrderStatus.CANCELLED,
        OrderStatus.DISPUTED
    ]
    status_distribution = {}
    for st in statuses:
        status_distribution[st] = db.query(Order).filter(Order.status == st).count()

    return AdminDashboardStats(
        total_gmv=round(gmv, 2),
        total_commission=round(commission, 2),
        net_seller_payout=round(net_payout, 2),
        total_escrow_holding=round(escrow_holding, 2),
        active_sellers=active_sellers,
        active_shippers=active_shippers,
        total_orders=total_orders,
        total_packages=total_packages,
        safe_delivery_rate=safe_rate,
        dispute_count=dispute_count,
        open_dispute_count=open_dispute_count,
        flagged_fraud_count=flagged_fraud_count,
        status_distribution=status_distribution
    )

def recalculate_all_fraud_scores(db: Session):
    users = db.query(User).all()
    updated = 0
    flagged = 0
    for u in users:
        score = calculate_user_fraud_score(db, u.id)
        updated += 1
        if score >= 20:
            flagged += 1
    return {"recalculated_count": updated, "flagged_count": flagged}
