from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, StringConstraints
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import ContentReport, Product, ProductQuestion, Review, Shop, User, UserRole
from app.modules.auth.dependencies import get_current_user, require_role
from app.modules.review.moderation import moderation_status
from app.modules.discovery.availability import require_public_product

router = APIRouter(prefix="/api", tags=["Module 9: Questions & Moderation"])
Content = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
Target = Literal["review", "question"]
admin_only = require_role([UserRole.ADMIN])
shop_only = require_role([UserRole.SHOP])


class QuestionInput(BaseModel):
    question: Content


class AnswerInput(BaseModel):
    answer: Content


class ReportInput(BaseModel):
    reason: Content


class ModerationInput(BaseModel):
    hidden: bool


def question_info(row):
    return {"id": row.id, "product_id": row.product_id, "question": row.question, "answer": row.answer,
            "moderation_status": row.moderation_status, "created_at": row.created_at}


@router.get("/products/{product_id}/questions")
def public_questions(product_id: int, db: Session = Depends(get_db)):
    require_public_product(db, product_id)
    rows = db.query(ProductQuestion).filter(
        ProductQuestion.product_id == product_id, ProductQuestion.moderation_status == "PUBLIC",
        ProductQuestion.answer.is_not(None),
    ).order_by(ProductQuestion.id.desc())
    return [question_info(row) for row in rows]


@router.post("/products/{product_id}/questions")
def ask_question(product_id: int, req: QuestionInput, db: Session = Depends(get_db),
                 user: User = Depends(require_role([UserRole.BUYER]))):
    require_public_product(db, product_id)
    row = ProductQuestion(product_id=product_id, buyer_id=user.id, question=req.question,
                          moderation_status=moderation_status(req.question))
    db.add(row)
    db.commit()
    return question_info(row)


def owned_questions(db, user):
    return db.query(ProductQuestion).join(Product).join(Shop).filter(Shop.owner_id == user.id)


@router.get("/shop/questions")
def shop_questions(db: Session = Depends(get_db), user: User = Depends(shop_only)):
    rows = owned_questions(db, user).options(joinedload(ProductQuestion.product)).order_by(ProductQuestion.id.desc())
    return [{**question_info(row), "product_name": row.product.name} for row in rows]


@router.put("/shop/questions/{question_id}/answer")
def answer_question(question_id: int, req: AnswerInput, db: Session = Depends(get_db),
                    user: User = Depends(shop_only)):
    row = owned_questions(db, user).filter(ProductQuestion.id == question_id).first()
    if not row:
        raise HTTPException(404, "Không tìm thấy câu hỏi của gian hàng.")
    row.answer = req.answer
    if row.moderation_status == "PUBLIC":
        row.moderation_status = moderation_status(req.answer)
    db.commit()
    return question_info(row)


def get_target(db, target_type, target_id):
    row = db.get(Review if target_type == "review" else ProductQuestion, target_id)
    if not row:
        raise HTTPException(404, "Không tìm thấy nội dung.")
    return row


@router.post("/reports/{target_type}/{target_id}")
def report_content(target_type: Target, target_id: int, req: ReportInput,
                   db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = get_target(db, target_type, target_id)
    if row.moderation_status != "PUBLIC" or (target_type == "question" and not row.answer):
        raise HTTPException(404, "Không tìm thấy nội dung.")
    db.add(ContentReport(target_type=target_type, target_id=target_id, reporter_id=user.id, reason=req.reason))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Bạn đã báo cáo nội dung này.")
    return {"success": True}


def moderation_item(kind, row):
    return {"type": kind, "id": row.id, "product_id": row.product_id,
            "text": row.comment if kind == "review" else row.question,
            "answer": None if kind == "review" else row.answer, "status": row.moderation_status}


@router.get("/admin/moderation")
def moderation_queue(db: Session = Depends(get_db), user: User = Depends(admin_only)):
    items = {}
    for kind, model in (("review", Review), ("question", ProductQuestion)):
        for row in db.query(model).filter(model.moderation_status != "PUBLIC"):
            items[kind, row.id] = {**moderation_item(kind, row), "reports": []}
    for report in db.query(ContentReport).order_by(ContentReport.id.desc()):
        key = (report.target_type, report.target_id)
        if key not in items:
            row = get_target(db, *key)
            items[key] = {**moderation_item(key[0], row), "reports": []}
        items[key]["reports"].append({"id": report.id, "reason": report.reason, "resolved": report.resolved})
    return list(items.values())


@router.put("/admin/moderation/{target_type}/{target_id}")
def moderate_content(target_type: Target, target_id: int, req: ModerationInput,
                     db: Session = Depends(get_db), user: User = Depends(admin_only)):
    row = get_target(db, target_type, target_id)
    row.moderation_status = "HIDDEN" if req.hidden else "PUBLIC"
    db.query(ContentReport).filter_by(target_type=target_type, target_id=target_id).update(
        {ContentReport.resolved: True}, synchronize_session=False
    )
    db.commit()
    return moderation_item(target_type, row)
