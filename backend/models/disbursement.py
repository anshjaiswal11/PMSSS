from pydantic import BaseModel
from typing import Optional
from datetime import datetime


class DisbursementCreate(BaseModel):
    application_id: str
    amount: float
    remarks: Optional[str] = None


class DisbursementOut(BaseModel):
    id: str
    application_id: str
    student_name: Optional[str] = None
    student_email: Optional[str] = None
    amount: float
    status: str
    disbursed_at: Optional[datetime] = None
    disbursed_by: Optional[str] = None
    transaction_ref: Optional[str] = None
    remarks: Optional[str] = None

    class Config:
        populate_by_name = True


class AdminReview(BaseModel):
    status: str  # approved / rejected
    remarks: Optional[str] = None
    scholarship_amount: Optional[float] = None
