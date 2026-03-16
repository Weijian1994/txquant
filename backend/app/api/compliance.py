import os
from datetime import datetime
from fastapi import APIRouter, Depends, UploadFile, File, Body
from sqlalchemy.orm import Session
from fastapi import Request

from app.db import get_db
from app.models.user import User
from app.models.compliance import ComplianceFuture, ComplianceStock, ComplianceStatus
from app.schemas.common import ApiResponse
from app.core.deps import get_current_user
from app.config import settings

router = APIRouter(prefix="/compliance", tags=["compliance"])

os.makedirs(settings.upload_dir, exist_ok=True)


def _get_or_create(db: Session, user_id: int) -> ComplianceFuture:
    row = db.query(ComplianceFuture).filter(ComplianceFuture.user_id == user_id).first()
    if not row:
        row = ComplianceFuture(user_id=user_id)
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def _get_or_create_stock(db: Session, user_id: int) -> ComplianceStock:
    row = db.query(ComplianceStock).filter(ComplianceStock.user_id == user_id).first()
    if not row:
        row = ComplianceStock(user_id=user_id)
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


@router.get("/future", response_model=ApiResponse)
def get_compliance_future(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = _get_or_create(db, user.id)
    return ApiResponse(
        code=0,
        msg="success",
        data={
            "status": row.status.value,
            "report_data": row.report_data,
            "agreement_signed": row.agreement_signed or False,
            "agreement_signed_at": row.agreement_signed_at.isoformat() if row.agreement_signed_at else None,
            "test_record_file": row.test_record_file,
            "confirmation_file": row.confirmation_file,
            "confirmed_at": row.confirmed_at.isoformat() if row.confirmed_at else None,
        },
    )


@router.post("/future/report", response_model=ApiResponse)
def post_compliance_report(
    body: dict = Body(default_factory=dict),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = _get_or_create(db, user.id)
    row.report_data = body
    row.status = ComplianceStatus.submitted
    db.commit()
    return ApiResponse(code=0, msg="success")


@router.post("/future/agreement", response_model=ApiResponse)
def post_compliance_agreement(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = _get_or_create(db, user.id)
    row.agreement_signed = True
    row.agreement_signed_at = datetime.utcnow()
    row.agreement_ip = request.client.host if request.client else None
    db.commit()
    return ApiResponse(code=0, msg="success")


@router.post("/future/test-record", response_model=ApiResponse)
async def post_test_record(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = _get_or_create(db, user.id)
    path = os.path.join(settings.upload_dir, f"test_record_{user.id}_{datetime.utcnow().timestamp()}")
    with open(path, "wb") as f:
        f.write(await file.read())
    row.test_record_file = path
    db.commit()
    return ApiResponse(code=0, msg="success")


@router.post("/future/confirmation", response_model=ApiResponse)
async def post_confirmation(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = _get_or_create(db, user.id)
    path = os.path.join(settings.upload_dir, f"confirmation_{user.id}_{datetime.utcnow().timestamp()}")
    with open(path, "wb") as f:
        f.write(await file.read())
    row.confirmation_file = path
    row.status = ComplianceStatus.confirmed
    row.confirmed_at = datetime.utcnow()
    db.commit()
    return ApiResponse(code=0, msg="success")


@router.get("/stock", response_model=ApiResponse)
def get_compliance_stock(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = _get_or_create_stock(db, user.id)
    return ApiResponse(
        code=0,
        msg="success",
        data={
            "status": row.status.value,
            "report_data": row.report_data,
            "agreement_signed": row.agreement_signed or False,
            "agreement_signed_at": row.agreement_signed_at.isoformat() if row.agreement_signed_at else None,
            "test_record_file": row.test_record_file,
            "confirmation_file": row.confirmation_file,
            "confirmed_at": row.confirmed_at.isoformat() if row.confirmed_at else None,
        },
    )


@router.post("/stock/report", response_model=ApiResponse)
def post_compliance_stock_report(
    body: dict = Body(default_factory=dict),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = _get_or_create_stock(db, user.id)
    row.report_data = body
    row.status = ComplianceStatus.submitted
    db.commit()
    return ApiResponse(code=0, msg="success")


@router.post("/stock/agreement", response_model=ApiResponse)
def post_compliance_stock_agreement(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = _get_or_create_stock(db, user.id)
    row.agreement_signed = True
    row.agreement_signed_at = datetime.utcnow()
    row.agreement_ip = request.client.host if request.client else None
    db.commit()
    return ApiResponse(code=0, msg="success")


@router.post("/stock/test-record", response_model=ApiResponse)
async def post_stock_test_record(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = _get_or_create_stock(db, user.id)
    path = os.path.join(settings.upload_dir, f"stock_test_record_{user.id}_{datetime.utcnow().timestamp()}")
    with open(path, "wb") as f:
        f.write(await file.read())
    row.test_record_file = path
    db.commit()
    return ApiResponse(code=0, msg="success")


@router.post("/stock/confirmation", response_model=ApiResponse)
async def post_stock_confirmation(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = _get_or_create_stock(db, user.id)
    path = os.path.join(settings.upload_dir, f"stock_confirmation_{user.id}_{datetime.utcnow().timestamp()}")
    with open(path, "wb") as f:
        f.write(await file.read())
    row.confirmation_file = path
    row.status = ComplianceStatus.confirmed
    row.confirmed_at = datetime.utcnow()
    db.commit()
    return ApiResponse(code=0, msg="success")
