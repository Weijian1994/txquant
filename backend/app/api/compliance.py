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


def _update_future_status(db: Session, user_id: int):
    """更新期货合规状态"""
    row = _get_or_create(db, user_id)
    # 检查是否完成所有必要步骤
    if row.report_data and row.agreement_signed and row.test_record_file and row.confirmation_file:
        row.status = ComplianceStatus.confirmed
        if not row.confirmed_at:
            row.confirmed_at = datetime.utcnow()
        db.commit()


def _update_stock_status(db: Session, user_id: int):
    """更新股票合规状态"""
    row = _get_or_create_stock(db, user_id)
    # 检查是否完成所有必要步骤
    if row.report_data and row.agreement_signed:
        row.status = ComplianceStatus.confirmed
        if not row.confirmed_at:
            row.confirmed_at = datetime.utcnow()
        db.commit()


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
    # 检查并更新状态
    _update_future_status(db, user.id)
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
    # 检查并更新状态
    _update_future_status(db, user.id)
    return ApiResponse(code=0, msg="success")


@router.post("/future/test-record", response_model=ApiResponse)
async def post_test_record(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        row = _get_or_create(db, user.id)
        # 提取文件扩展名
        ext = os.path.splitext(file.filename)[1] if file.filename else ""
        path = os.path.join(settings.upload_dir, f"test_record_{user.id}_{datetime.utcnow().timestamp()}{ext}")
        with open(path, "wb") as f:
            f.write(await file.read())
        row.test_record_file = path
        db.commit()
        # 检查并更新状态
        _update_future_status(db, user.id)
        return ApiResponse(code=0, msg="success")
    except Exception as e:
        db.rollback()
        return ApiResponse(code=500, msg=f"上传测试记录失败: {str(e)}")


@router.post("/future/confirmation", response_model=ApiResponse)
async def post_confirmation(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        row = _get_or_create(db, user.id)
        # 提取文件扩展名
        ext = os.path.splitext(file.filename)[1] if file.filename else ""
        path = os.path.join(settings.upload_dir, f"confirmation_{user.id}_{datetime.utcnow().timestamp()}{ext}")
        with open(path, "wb") as f:
            f.write(await file.read())
        row.confirmation_file = path
        db.commit()
        # 检查并更新状态
        _update_future_status(db, user.id)
        return ApiResponse(code=0, msg="success")
    except Exception as e:
        db.rollback()
        return ApiResponse(code=500, msg=f"上传确认函失败: {str(e)}")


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
    # 检查并更新状态
    _update_stock_status(db, user.id)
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
    # 检查并更新状态
    _update_stock_status(db, user.id)
    return ApiResponse(code=0, msg="success")


@router.post("/stock/test-record", response_model=ApiResponse)
async def post_stock_test_record(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        row = _get_or_create_stock(db, user.id)
        # 提取文件扩展名
        ext = os.path.splitext(file.filename)[1] if file.filename else ""
        path = os.path.join(settings.upload_dir, f"stock_test_record_{user.id}_{datetime.utcnow().timestamp()}{ext}")
        with open(path, "wb") as f:
            f.write(await file.read())
        row.test_record_file = path
        db.commit()
        # 检查并更新状态
        _update_stock_status(db, user.id)
        return ApiResponse(code=0, msg="success")
    except Exception as e:
        db.rollback()
        return ApiResponse(code=500, msg=f"上传测试记录失败: {str(e)}")


@router.post("/stock/confirmation", response_model=ApiResponse)
async def post_stock_confirmation(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        row = _get_or_create_stock(db, user.id)
        # 提取文件扩展名
        ext = os.path.splitext(file.filename)[1] if file.filename else ""
        path = os.path.join(settings.upload_dir, f"stock_confirmation_{user.id}_{datetime.utcnow().timestamp()}{ext}")
        with open(path, "wb") as f:
            f.write(await file.read())
        row.confirmation_file = path
        db.commit()
        # 检查并更新状态
        _update_stock_status(db, user.id)
        return ApiResponse(code=0, msg="success")
    except Exception as e:
        db.rollback()
        return ApiResponse(code=500, msg=f"上传确认函失败: {str(e)}")
