import json
from typing import List, Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import or_
from app.database import get_db
from app.models import User, AuditLog, Dispute, Shop, ShopStatus, UserRole
from app.schemas import AdminDashboardStats, AuditLogResponse, ShopResponse, UserResponse
from app.modules.auth.dependencies import require_role
from app.modules.admin.service import get_admin_dashboard_metrics, recalculate_all_fraud_scores
from app.modules.order.service import begin_order_write
from app.modules.shop.inputs import RejectInput

router = APIRouter(prefix="/api/admin", tags=["Module 10: Admin & Security Dashboard"])
admin_only = require_role([UserRole.ADMIN])


@router.get("/shops", response_model=list[ShopResponse])
def list_shops(status: Literal["PENDING", "ACTIVE", "SUSPENDED", "REJECTED"] | None = None,
               db: Session = Depends(get_db), user: User = Depends(admin_only)):
    query = db.query(Shop)
    if status:
        query = query.filter(Shop.status == status)
    return query.order_by(Shop.id.desc()).all()


@router.post("/shops/{shop_id}/{action}", response_model=ShopResponse)
def moderate_shop(shop_id: int, action: Literal["approve", "reject", "suspend", "reactivate"],
                  req: RejectInput | None = None, db: Session = Depends(get_db), user: User = Depends(admin_only)):
    transitions = {
        "approve": (ShopStatus.PENDING, ShopStatus.ACTIVE),
        "reject": (ShopStatus.PENDING, ShopStatus.REJECTED),
        "suspend": (ShopStatus.ACTIVE, ShopStatus.SUSPENDED),
        "reactivate": (ShopStatus.SUSPENDED, ShopStatus.ACTIVE),
    }
    begin_order_write(db)
    shop = db.query(Shop).filter(Shop.id == shop_id).with_for_update().first()
    if shop is None:
        raise HTTPException(404, "Không tìm thấy gian hàng.")
    previous, next_status = transitions[action]
    if shop.status != previous:
        raise HTTPException(409, "Trạng thái gian hàng không phù hợp với thao tác này.")
    if action == "reject" and req is None:
        raise HTTPException(422, "Vui lòng nhập lý do từ chối.")
    reason = req.reason if req else None
    shop.status = next_status
    shop.reject_reason = reason if action in ("reject", "suspend") else None
    db.add(AuditLog(event_type=f"SHOP_{action.upper()}", user_id=user.id, details=json.dumps({
        "shop_id": shop.id, "shop_name": shop.shop_name, "old_status": previous,
        "new_status": next_status, "reason": reason,
    }, ensure_ascii=False)))
    db.commit()
    return shop

@router.get("/metrics", response_model=AdminDashboardStats)
def get_kpi_metrics(
    current_user: User = Depends(require_role([UserRole.ADMIN])),
    db: Session = Depends(get_db)
):
    """
    Module 10: KPI Analytics & status distribution for Chart.js rendering.
    """
    return get_admin_dashboard_metrics(db)

@router.get("/audit-logs", response_model=List[AuditLogResponse])
def get_audit_trail(
    event_type: Optional[str] = Query(None, description="Filter by event type"),
    search: Optional[str] = Query(None, description="Search keyword in details or event"),
    limit: int = Query(100, ge=1, le=500),
    current_user: User = Depends(require_role([UserRole.ADMIN])),
    db: Session = Depends(get_db)
):
    """
    Module 10: Immutable cryptographic & operational audit trail log stream.
    """
    query = db.query(AuditLog)
    if event_type and event_type != "ALL":
        query = query.filter(AuditLog.event_type == event_type)
    if search:
        kw = f"%{search.strip()}%"
        query = query.filter(
            or_(
                AuditLog.event_type.ilike(kw),
                AuditLog.details.ilike(kw)
            )
        )
    logs = query.order_by(AuditLog.created_at.desc()).limit(limit).all()
    return logs

@router.get("/flagged-users", response_model=List[UserResponse])
def get_flagged_users(
    current_user: User = Depends(require_role([UserRole.ADMIN])),
    db: Session = Depends(get_db)
):
    users = db.query(User).filter(User.fraud_score > 0).order_by(User.fraud_score.desc()).all()
    return users

@router.post("/release-due-escrows")
def release_due_escrows_now(
    current_user: User = Depends(require_role([UserRole.ADMIN])),
    db: Session = Depends(get_db)
):
    """
    Pays out every order whose inspection window has ended. The server also does this every 10 minutes.
    """
    from app.modules.escrow.service import release_due_escrows
    return {"released_count": release_due_escrows(db)}

@router.post("/recalculate-fraud-scores")
def recalculate_fraud_scores(
    current_user: User = Depends(require_role([UserRole.ADMIN])),
    db: Session = Depends(get_db)
):
    """
    Module 8 & 10: Recalculates fraud warning score for all users using the anti-fraud formula.
    """
    return recalculate_all_fraud_scores(db)

@router.post("/users/{user_id}/reset-fraud-score", response_model=UserResponse)
def reset_user_fraud_score(
    user_id: int,
    current_user: User = Depends(require_role([UserRole.ADMIN])),
    db: Session = Depends(get_db)
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user.fraud_score = 0
    db.commit()
    db.refresh(user)
    return user
