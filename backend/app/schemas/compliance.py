from typing import Any, Optional
from pydantic import BaseModel


class ComplianceFutureResponse(BaseModel):
    status: str
    report_data: Optional[Any] = None
    agreement_signed: bool = False
    agreement_signed_at: Optional[str] = None
    test_record_file: Optional[str] = None
    confirmation_file: Optional[str] = None
    confirmed_at: Optional[str] = None
