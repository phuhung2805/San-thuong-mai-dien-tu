from typing import List
from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Review, User, UserRole
from app.schemas import ReviewCreate, ReviewResponse
from app.modules.auth.dependencies import require_role
from app.modules.review.service import create_verified_review
from app.modules.review.moderation import safe_photo_urls
from app.uploads import save_image_upload
from app.modules.discovery.availability import require_public_product

router = APIRouter(prefix="/api/reviews", tags=["Module 9: Verified Purchase Reviews"])


@router.post("/upload-image")
async def upload_review_image(file: UploadFile = File(...),
                              user: User = Depends(require_role([UserRole.BUYER]))):
    return await save_image_upload(file, prefix=f"review-{user.id}-")


def review_response(review):
    return ReviewResponse.model_validate(review).model_copy(update={
        "buyer_name": review.buyer.full_name if review.buyer else "Người mua",
        "photo_urls": safe_photo_urls(review.media_urls)[:3],
    })

@router.post("", response_model=ReviewResponse)
def submit_review(
    req: ReviewCreate,
    current_user: User = Depends(require_role([UserRole.BUYER])),
    db: Session = Depends(get_db)
):
    """
    Submits a review with strict verification of actual delivered purchase.
    """
    return review_response(create_verified_review(db, current_user, req))

@router.get("/product/{product_id}", response_model=List[ReviewResponse])
def get_product_reviews(product_id: int, db: Session = Depends(get_db)):
    require_public_product(db, product_id)
    reviews = db.query(Review).filter(Review.product_id == product_id, Review.moderation_status == "PUBLIC")
    return [review_response(r) for r in reviews.order_by(Review.created_at.desc())]
