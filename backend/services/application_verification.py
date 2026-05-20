from datetime import datetime
from typing import Any, Dict, List, Tuple

from bson import ObjectId

from models.document import DOC_LABELS, REQUIRED_DOCS
from services.cv_pipeline import process_document
from utils.bson_utils import make_bson_safe
from utils.file_utils import get_full_path


def _brief_issue_list(issues: List[str], limit: int = 2) -> str:
    picked = [issue for issue in issues if issue][:limit]
    return "; ".join(picked)


def _document_failure_reason(doc: Dict[str, Any]) -> str:
    label = DOC_LABELS.get(doc.get("doc_type"), doc.get("doc_type", "Document"))
    cv_results = doc.get("cv_results") or {}
    issues = cv_results.get("issues") or []

    if cv_results.get("wrong_document"):
        detected = cv_results.get("detected_doc_type")
        detected_label = DOC_LABELS.get(detected, detected or "another document")
        return f"{label}: Wrong document uploaded. Expected {label}, detected {detected_label}."

    brief = _brief_issue_list(issues)
    if brief:
        return f"{label}: {brief}"

    status = doc.get("cv_status", "failed").replace("_", " ")
    confidence = cv_results.get("confidence")
    if confidence is not None:
        return f"{label}: Verification {status} with {round(confidence)}% confidence."
    return f"{label}: Verification {status}."


async def process_document_for_verification(
    db,
    document: Dict[str, Any],
    application: Dict[str, Any],
    all_docs: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Run CV on one document and persist the result immediately."""
    document_id = document["_id"]
    await db.documents.update_one(
        {"_id": document_id},
        {"$set": {"cv_status": "processing"}},
    )

    try:
        pipeline_doc = {**document, "full_path": get_full_path(document["file_path"])}
        result = await process_document(pipeline_doc, application, all_docs)
        result = make_bson_safe(result)
        cv_status = result.get("overall_status", "manual_review")
    except Exception as exc:
        result = {
            "document_id": str(document_id),
            "doc_type": document.get("doc_type"),
            "processed_at": datetime.utcnow().isoformat(),
            "overall_status": "failed",
            "confidence": 0,
            "issues": [f"AI verification failed: {exc}"],
            "checks": {},
        }
        cv_status = "failed"

    update = {
        "cv_status": cv_status,
        "cv_results": result,
        "processed_at": datetime.utcnow(),
    }
    await db.documents.update_one({"_id": document_id}, {"$set": update})

    await db.verifications.insert_one({
        "document_id": str(document_id),
        "application_id": document["application_id"],
        **result,
        "created_at": datetime.utcnow(),
    })

    return {**document, **update}


async def verify_application_documents(
    db,
    application_id: str,
    application: Dict[str, Any] | None = None,
) -> Tuple[str, str, List[Dict[str, Any]]]:
    """
    Ensure every required document has fresh CV results, then return
    (application_status, remarks, documents).
    """
    if application is None:
        application = await db.applications.find_one({"_id": ObjectId(application_id)})

    docs = await db.documents.find({"application_id": application_id}).to_list(20)
    docs_by_type = {doc.get("doc_type"): doc for doc in docs}

    missing = [doc_type for doc_type in REQUIRED_DOCS if doc_type not in docs_by_type]
    if missing:
        missing_labels = ", ".join(DOC_LABELS.get(doc_type, doc_type) for doc_type in missing)
        return "rejected", f"AI verification rejected: missing required documents: {missing_labels}.", docs

    verified_docs: List[Dict[str, Any]] = []
    for doc_type in REQUIRED_DOCS:
        doc = docs_by_type[doc_type]
        docs = await db.documents.find({"application_id": application_id}).to_list(20)
        doc = await process_document_for_verification(db, doc, application, docs)
        verified_docs.append(doc)

    failures = [
        _document_failure_reason(doc)
        for doc in verified_docs
        if doc.get("cv_status") != "passed"
    ]

    if failures:
        return "rejected", "AI verification rejected: " + " | ".join(failures), verified_docs

    avg_confidence = sum(
        (doc.get("cv_results") or {}).get("confidence", 0)
        for doc in verified_docs
    ) / len(verified_docs)
    return (
        "approved",
        f"AI verification approved all documents. Average confidence: {round(avg_confidence)}%.",
        verified_docs,
    )
