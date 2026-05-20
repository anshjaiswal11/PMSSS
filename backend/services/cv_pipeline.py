"""
CV Pipeline — Master orchestrator that runs all CV checks on a document.
"""
import os
import asyncio
from datetime import datetime
from typing import Dict, Any

from services.ocr_service import extract_by_doc_type
from services.alignment_service import align_document, check_image_quality
from services.face_service import validate_passport_photo, compare_faces_histogram
from services.tamper_service import full_tamper_analysis
from services.validation_service import validate_by_doc_type, check_eligibility


DOC_TYPE_HINTS = {
    "aadhaar": (
        "aadhaar", "uidai", "unique identification", "government of india",
    ),
    "income_certificate": (
        "income certificate", "annual income", "tehsildar", "tahsildar",
        "revenue", "certificate",
    ),
    "marksheet": (
        "marksheet", "mark sheet", "statement of marks", "examination",
        "percentage", "board", "roll no",
    ),
    "bank_passbook": (
        "passbook", "ifsc", "account number", "bank", "branch",
        "savings account",
    ),
}


def infer_document_type(ocr_data: Dict[str, Any]) -> str | None:
    """Infer the uploaded document type from OCR fields and keywords."""
    text = (ocr_data.get("raw_text") or "").lower()

    field_matches = {
        "aadhaar": ["aadhaar_number"],
        "income_certificate": ["annual_income", "cert_number"],
        "marksheet": ["percentage", "year", "board", "roll_number"],
        "bank_passbook": ["account_number", "ifsc_code", "bank_name"],
    }
    for guessed_type, fields in field_matches.items():
        if any(ocr_data.get(field) for field in fields):
            return guessed_type

    scores = {
        guessed_type: sum(1 for hint in hints if hint in text)
        for guessed_type, hints in DOC_TYPE_HINTS.items()
    }
    best_type, best_score = max(scores.items(), key=lambda item: item[1])
    return best_type if best_score > 0 else None


async def process_document(
    document: Dict[str, Any],
    application: Dict[str, Any],
    all_docs: list,
) -> Dict[str, Any]:
    """
    Run full CV pipeline on a single document.
    Returns structured verification results.
    """
    doc_type = document["doc_type"]
    file_path = document.get("full_path") or os.path.join("uploads", document["file_path"])

    result: Dict[str, Any] = {
        "document_id": str(document["_id"]),
        "doc_type": doc_type,
        "processed_at": datetime.utcnow().isoformat(),
        "issues": [],
        "checks": {},
    }

    # Skip if file doesn't exist
    if not os.path.exists(file_path):
        result["overall_status"] = "failed"
        result["confidence"] = 0
        result["issues"].append("Document file not found on server")
        return result

    # ─── Image Quality Check ────────────────────────────────────────────────
    quality = check_image_quality(file_path)
    result["checks"]["quality"] = quality
    if not quality.get("quality_ok", True):
        if quality.get("is_blurry"):
            result["issues"].append("Image is blurry — please re-upload a clear scan")
        if quality.get("too_dark"):
            result["issues"].append("Image is too dark")
        if quality.get("low_resolution"):
            result["issues"].append("Image resolution is too low (min 300×300)")

    # ─── Document Alignment ─────────────────────────────────────────────────
    if doc_type != "photo":
        alignment_score, alignment_details = align_document(file_path)
        result["checks"]["alignment"] = {**alignment_details, "score": alignment_score}
        result["alignment_score"] = alignment_score
        if alignment_score < 40:
            result["issues"].append("Document boundary not clearly visible — please scan full document")
    else:
        result["alignment_score"] = 100.0

    # ─── Tamper Detection ───────────────────────────────────────────────────
    if doc_type != "photo":
        tamper_score, tamper_details = full_tamper_analysis(file_path)
        result["checks"]["tamper"] = tamper_details
        result["tamper_score"] = tamper_score
        if tamper_details.get("verdict") == "suspicious":
            result["issues"].append(
                "Document appears potentially tampered — flagged for manual review"
            )
    else:
        result["tamper_score"] = 0.0

    # ─── OCR Extraction ─────────────────────────────────────────────────────
    ocr_data = extract_by_doc_type(file_path, doc_type)
    result["checks"]["ocr"] = ocr_data
    result["ocr_data"] = ocr_data

    if doc_type != "photo":
        detected_doc_type = infer_document_type(ocr_data)
        result["detected_doc_type"] = detected_doc_type
        result["checks"]["document_type"] = {
            "expected": doc_type,
            "detected": detected_doc_type,
            "passed": detected_doc_type in (None, doc_type),
        }
        if detected_doc_type and detected_doc_type != doc_type:
            result["wrong_document"] = True
            result["issues"].append(
                f"Wrong document uploaded: expected {doc_type.replace('_', ' ')}, "
                f"detected {detected_doc_type.replace('_', ' ')}"
            )

    if "OCR_ERROR" in ocr_data.get("raw_text", ""):
        result["issues"].append("OCR failed — Tesseract may not be installed")
    elif ocr_data.get("extraction_score", 0) < 30:
        result["issues"].append("Low OCR confidence — document may not be readable")

    # ─── Validation (OCR vs Form data) ──────────────────────────────────────
    if application:
        passed, val_issues = validate_by_doc_type(doc_type, ocr_data, application)
        result["checks"]["validation"] = {
            "passed": passed,
            "issues": val_issues,
        }
        result["issues"].extend(val_issues)

    # ─── Face Detection (Photo) ─────────────────────────────────────────────
    if doc_type == "photo":
        is_valid, face_score, face_details = validate_passport_photo(file_path)
        result["checks"]["face"] = face_details
        result["face_detected"] = face_details.get("face_count", 0) > 0
        result["face_count"] = face_details.get("face_count", 0)
        result["issues"].extend(face_details.get("issues", []))

        # Try to compare with Aadhaar photo if available
        aadhaar_doc = next(
            (d for d in all_docs if d["doc_type"] == "aadhaar"), None
        )
        if aadhaar_doc:
            aadhaar_path = os.path.join("uploads", aadhaar_doc["file_path"])
            if os.path.exists(aadhaar_path):
                sim_score, sim_details = compare_faces_histogram(file_path, aadhaar_path)
                result["checks"]["face_match"] = sim_details
                result["face_match_score"] = sim_score
                if sim_score < 40:
                    result["issues"].append(
                        "Photo may not match Aadhaar face — manual verification recommended"
                    )

    elif doc_type == "aadhaar":
        face_result = {"face_count": 0}
        from services.face_service import detect_faces
        face_result = detect_faces(file_path)
        result["face_detected"] = face_result.get("face_count", 0) > 0
        result["face_count"] = face_result.get("face_count", 0)
        result["checks"]["face_on_aadhaar"] = face_result
        if not result["face_detected"]:
            result["issues"].append("No face photo detected on Aadhaar card")

    # ─── Eligibility Check (only on marksheet to avoid redundancy) ──────────
    if doc_type == "marksheet" and application:
        elig_ok, elig_issues = check_eligibility(application)
        result["checks"]["eligibility"] = {
            "passed": elig_ok,
            "issues": elig_issues,
        }
        if not elig_ok:
            result["issues"].extend(elig_issues)

    # ─── Compute Final Confidence & Status ──────────────────────────────────
    confidence = _compute_confidence(result, doc_type)
    result["confidence"] = confidence

    blocking_terms = (
        "wrong document", "mismatch", "not match", "tampered", "ocr failed",
        "low ocr", "no face", "minimum", "exceeds",
    )
    has_blocking_issue = any(
        any(term in issue.lower() for term in blocking_terms)
        for issue in result["issues"]
    )

    if result.get("wrong_document"):
        result["overall_status"] = "failed"
        result["confidence"] = min(confidence, 30)
    elif confidence >= 75 and not has_blocking_issue:
        result["overall_status"] = "passed"
    elif confidence >= 50:
        result["overall_status"] = "manual_review"
    else:
        result["overall_status"] = "failed"

    return result


def _compute_confidence(result: Dict, doc_type: str) -> float:
    """Compute overall confidence score (0-100) from sub-checks."""
    score = 100.0

    # Deduct for quality issues
    quality = result.get("checks", {}).get("quality", {})
    if quality.get("is_blurry"):
        score -= 20
    if quality.get("too_dark"):
        score -= 15
    if quality.get("low_resolution"):
        score -= 20

    # Deduct for alignment
    alignment_score = result.get("alignment_score", 100)
    if doc_type != "photo" and alignment_score < 60:
        score -= (60 - alignment_score) * 0.3

    # Deduct for tamper
    tamper_score = result.get("tamper_score", 0)
    if tamper_score > 40:
        score -= (tamper_score - 40) * 0.5

    # OCR extraction quality
    ocr_data = result.get("ocr_data", {})
    extraction_score = ocr_data.get("extraction_score", 50)
    if extraction_score < 50:
        score -= (50 - extraction_score) * 0.4

    # Validation failures
    val = result.get("checks", {}).get("validation", {})
    if not val.get("passed", True):
        score -= len(val.get("issues", [])) * 10

    # Face checks for photo
    if doc_type == "photo":
        if result.get("face_count", 0) == 0:
            score -= 40
        face_match = result.get("face_match_score", 70)
        if face_match < 40:
            score -= 15

    return round(max(0.0, min(score, 100.0)), 2)
