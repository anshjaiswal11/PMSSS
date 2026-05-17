from pydantic import BaseModel, Field
from typing import Optional, Literal, Dict, Any
from datetime import datetime


ApplicationStatus = Literal[
    "draft", "submitted", "under_review", "approved", "rejected", "disbursed"
]

Category = Literal["general", "obc", "sc", "st", "ews"]


class PersonalInfo(BaseModel):
    full_name: str
    dob: str  # YYYY-MM-DD
    gender: Literal["male", "female", "other"]
    category: Category
    phone: str
    address: str
    city: str
    state: str
    pincode: str
    aadhaar_number: str


class AcademicInfo(BaseModel):
    school_name: str
    board: str  # CBSE, ICSE, State Board, etc.
    passing_year: int
    percentage: float
    stream: Optional[str] = None  # Science/Commerce/Arts
    subjects: Optional[str] = None


class FamilyInfo(BaseModel):
    father_name: str
    mother_name: str
    annual_income: float
    occupation: str
    siblings_count: int = 0
    family_size: int


class BankInfo(BaseModel):
    account_holder: str
    account_number: str
    ifsc_code: str
    bank_name: str
    branch: str


class ApplicationCreate(BaseModel):
    personal_info: PersonalInfo
    academic_info: AcademicInfo
    family_info: FamilyInfo
    bank_info: BankInfo


class ApplicationUpdate(BaseModel):
    personal_info: Optional[PersonalInfo] = None
    academic_info: Optional[AcademicInfo] = None
    family_info: Optional[FamilyInfo] = None
    bank_info: Optional[BankInfo] = None


class ApplicationOut(BaseModel):
    id: str
    student_id: str
    student_name: Optional[str] = None
    student_email: Optional[str] = None
    personal_info: Optional[Dict[str, Any]] = None
    academic_info: Optional[Dict[str, Any]] = None
    family_info: Optional[Dict[str, Any]] = None
    bank_info: Optional[Dict[str, Any]] = None
    status: str
    submitted_at: Optional[datetime] = None
    reviewed_at: Optional[datetime] = None
    reviewed_by: Optional[str] = None
    remarks: Optional[str] = None
    scholarship_amount: Optional[float] = None
    created_at: datetime
    documents_count: Optional[int] = 0
    cv_passed: Optional[bool] = None

    class Config:
        populate_by_name = True


# Scholarship amounts by category (annual in INR)
SCHOLARSHIP_AMOUNTS = {
    "general": 30000,
    "obc": 30000,
    "sc": 32000,
    "st": 32000,
    "ews": 31000,
}
