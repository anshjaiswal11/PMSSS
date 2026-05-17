from pydantic import BaseModel
from typing import Optional, Literal, Dict, Any, List
from datetime import datetime

DocType = Literal["photo", "aadhaar", "income_certificate", "marksheet", "bank_passbook"]
CVStatus = Literal["pending", "processing", "passed", "failed", "manual_review"]


class DocumentOut(BaseModel):
    id: str
    application_id: str
    doc_type: str
    original_filename: str
    file_path: str
    file_size: int
    cv_status: str
    cv_results: Optional[Dict[str, Any]] = None
    uploaded_at: datetime
    processed_at: Optional[datetime] = None

    class Config:
        populate_by_name = True


class VerificationResult(BaseModel):
    document_id: str
    doc_type: str
    ocr_data: Optional[Dict[str, Any]] = None
    tamper_score: Optional[float] = None      # 0-100, lower is better
    face_detected: Optional[bool] = None
    face_count: Optional[int] = None
    alignment_score: Optional[float] = None   # 0-100
    overall_status: str
    confidence: float                          # 0-100
    issues: List[str] = []
    processed_at: datetime


DOC_LABELS = {
    "photo": "Passport Photo",
    "aadhaar": "Aadhaar Card",
    "income_certificate": "Income Certificate",
    "marksheet": "10th/12th Marksheet",
    "bank_passbook": "Bank Passbook",
}

REQUIRED_DOCS = list(DOC_LABELS.keys())
