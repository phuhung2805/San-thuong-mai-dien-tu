import json
import re
from sqlalchemy.orm import Session
from fastapi import HTTPException
from app.models import Review, Order, OrderStatus, User, OrderItem
from app.schemas import ReviewCreate
from app.modules.review.moderation import moderation_status, safe_photo_urls
from app.modules.order.service import begin_order_write
from app.uploads import UPLOAD_DIR

def create_verified_review(db: Session, buyer: User, req: ReviewCreate):
    begin_order_write(db)
    # 1. Anti-Fake Guardrail Check
    order = db.query(Order).filter(Order.id == req.order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    if order.buyer_id != buyer.id:
        raise HTTPException(status_code=403, detail="Chỉ người mua đơn hàng này mới được phép đánh giá")

    if order.status != OrderStatus.COMPLETED:
        raise HTTPException(
            status_code=400,
            detail="Bạn chỉ có thể đánh giá sau khi đơn hàng đã hoàn tất."
        )

    # Verify that the order actually contained this product
    item_in_order = db.query(OrderItem).filter(
        OrderItem.order_id == order.id,
        OrderItem.product_id == req.product_id
    ).first()
    if not item_in_order:
        raise HTTPException(status_code=400, detail="Sản phẩm này không nằm trong đơn hàng đã mua")

    # Check for duplicate review
    existing = db.query(Review).filter(
        Review.order_id == req.order_id,
        Review.product_id == req.product_id,
        Review.buyer_id == buyer.id
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="Bạn đã đánh giá sản phẩm này cho đơn hàng này rồi")

    urls = safe_photo_urls(req.media_urls)
    if req.photo_urls is not None:
        urls = req.photo_urls
        for url in urls:
            name = url.removeprefix("/static/uploads/")
            if (name == url or not re.fullmatch(rf"review-{buyer.id}-[a-f0-9]{{32}}\.(jpg|png|webp)", name)
                    or not (UPLOAD_DIR / name).is_file()):
                raise HTTPException(400, "Ảnh đánh giá chưa được tải lên từ tài khoản này.")
    if len(urls) > 3:
        raise HTTPException(400, "Chỉ được gửi tối đa 3 ảnh đánh giá.")
    review = Review(
        product_id=req.product_id,
        buyer_id=buyer.id,
        order_id=order.id,
        rating=req.rating,
        comment=req.comment,
        media_urls=json.dumps(urls) if req.photo_urls is not None else req.media_urls,
        moderation_status=moderation_status(req.comment),
        is_verified_purchase=True
    )
    db.add(review)
    db.commit()
    db.refresh(review)
    return review
