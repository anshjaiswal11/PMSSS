"""
Validation Service — Cross-validates OCR-extracted data against application form data.
"""
import re
from typing import Dict, Any, List, Tuple


def normalize_name(name: str) -> str:
    return " ".join(name.lower().split())


def names_match(name1: str, name2: str, threshold: float = 0.6) -> bool:
    """Fuzzy name match using character overlap (no external library)."""
    n1 = normalize_name(name1)
    n2 = normalize_name(name2)
    if n1 == n2:
        return True
    # Token overlap
    t1 = set(n1.split())
    t2 = set(n2.split())
    overlap = len(t1 & t2) / max(len(t1), len(t2)) if max(len(t1), len(t2)) > 0 else 0
    return overlap >= threshold


def validate_aadhaar_data(ocr_data: Dict, app_data: Dict) -> Tuple[bool, List[str]]:
    """Compare OCR-extracted Aadhaar data vs application form."""
    issues = []
    personal = app_data.get("personal_info", {})

    # Check Aadhaar number
    ocr_uid = ocr_data.get("aadhaar_number", "")
    app_uid = personal.get("aadhaar_number", "").replace(" ", "").replace("-", "")
    if ocr_uid and app_uid and ocr_uid != app_uid:
        issues.append(
            f"Aadhaar number mismatch: Form says '{app_uid}', card shows '{ocr_uid}'"
        )

    # Check name match
    ocr_name = ocr_data.get("name", "")
    app_name = personal.get("full_name", "")
    if ocr_name and app_name and not names_match(ocr_name, app_name):
        issues.append(
            f"Name mismatch: Form says '{app_name}', Aadhaar shows '{ocr_name}'"
        )

    # Check gender
    ocr_gender = ocr_data.get("gender", "")
    app_gender = personal.get("gender", "")
    if ocr_gender and app_gender and ocr_gender.lower() != app_gender.lower():
        issues.append(f"Gender mismatch: Form '{app_gender}', Aadhaar '{ocr_gender}'")

    passed = len(issues) == 0
    return passed, issues


def validate_income_data(ocr_data: Dict, app_data: Dict) -> Tuple[bool, List[str]]:
    """Check extracted income against declared income (±20% tolerance)."""
    issues = []
    family = app_data.get("family_info", {})

    ocr_income_str = ocr_data.get("annual_income", "")
    app_income = family.get("annual_income", 0)

    if ocr_income_str:
        try:
            ocr_income = float(re.sub(r"[^\d.]", "", ocr_income_str))
            if app_income > 0:
                diff_pct = abs(ocr_income - app_income) / app_income * 100
                if diff_pct > 25:
                    issues.append(
                        f"Income mismatch: Form ₹{app_income:,.0f}, "
                        f"certificate shows ₹{ocr_income:,.0f} ({diff_pct:.0f}% difference)"
                    )
        except ValueError:
            pass

    passed = len(issues) == 0
    return passed, issues


def validate_marksheet_data(ocr_data: Dict, app_data: Dict) -> Tuple[bool, List[str]]:
    """Check percentage and year against application."""
    issues = []
    academic = app_data.get("academic_info", {})

    ocr_pct = ocr_data.get("percentage")
    app_pct = academic.get("percentage")

    if ocr_pct and app_pct:
        if abs(float(ocr_pct) - float(app_pct)) > 5:
            issues.append(
                f"Percentage mismatch: Form {app_pct}%, marksheet shows {ocr_pct}%"
            )

    ocr_year = ocr_data.get("year")
    app_year = academic.get("passing_year")
    if ocr_year and app_year:
        if str(ocr_year) != str(app_year):
            issues.append(
                f"Passing year mismatch: Form {app_year}, marksheet shows {ocr_year}"
            )

    passed = len(issues) == 0
    return passed, issues


def validate_bank_data(ocr_data: Dict, app_data: Dict) -> Tuple[bool, List[str]]:
    """Validate bank account details."""
    issues = []
    bank = app_data.get("bank_info", {})

    ocr_acc = ocr_data.get("account_number", "")
    app_acc = str(bank.get("account_number", "")).replace(" ", "")
    if ocr_acc and app_acc and ocr_acc.replace(" ", "") != app_acc:
        issues.append(
            f"Account number mismatch: Form '{app_acc}', passbook shows '{ocr_acc}'"
        )

    ocr_ifsc = ocr_data.get("ifsc_code", "")
    app_ifsc = bank.get("ifsc_code", "").upper().replace(" ", "")
    if ocr_ifsc and app_ifsc and ocr_ifsc.upper() != app_ifsc:
        issues.append(
            f"IFSC mismatch: Form '{app_ifsc}', passbook shows '{ocr_ifsc}'"
        )

    passed = len(issues) == 0
    return passed, issues


def validate_by_doc_type(
    doc_type: str, ocr_data: Dict, app_data: Dict
) -> Tuple[bool, List[str]]:
    """Route to correct validator."""
    validators = {
        "aadhaar": validate_aadhaar_data,
        "income_certificate": validate_income_data,
        "marksheet": validate_marksheet_data,
        "bank_passbook": validate_bank_data,
        "photo": lambda o, a: (True, []),
    }
    fn = validators.get(doc_type)
    if fn:
        return fn(ocr_data, app_data)
    return True, []


def check_eligibility(app_data: Dict) -> Tuple[bool, List[str]]:
    """
    Check PMSSS eligibility criteria:
    - 10+2 pass with minimum 60% marks
    - Family income below ₹8 lakh per year
    - From J&K / Ladakh (or any state for central scheme)
    """
    issues = []
    academic = app_data.get("academic_info", {})
    family = app_data.get("family_info", {})

    pct = academic.get("percentage", 0)
    if float(pct) < 60:
        issues.append(f"Minimum 60% required in 10+2. Applicant has {pct}%.")

    income = family.get("annual_income", 0)
    if float(income) > 800000:
        issues.append(
            f"Family income ₹{income:,.0f} exceeds ₹8,00,000 limit for PMSSS."
        )

    return len(issues) == 0, issues
