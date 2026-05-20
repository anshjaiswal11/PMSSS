from fastapi import APIRouter, Depends
from datetime import datetime, timedelta

from config import get_db
from utils.jwt_utils import get_current_admin, get_current_student
from utils.response_utils import serialize_doc, success_response

router = APIRouter()


@router.get("/admin/stats", response_model=dict)
async def admin_stats(current_user=Depends(get_current_admin)):
    """Dashboard statistics for admin."""
    db = get_db()
    total_apps = await db.applications.count_documents({})
    draft = await db.applications.count_documents({"status": "draft"})
    submitted = await db.applications.count_documents({"status": "submitted"})
    under_review = await db.applications.count_documents({"status": "under_review"})
    approved = await db.applications.count_documents({"status": "approved"})
    rejected = await db.applications.count_documents({"status": "rejected"})
    disbursed = await db.applications.count_documents({"status": "disbursed"})
    total_students = await db.users.count_documents({"role": "student"})
    total_docs = await db.documents.count_documents({})

    # Total disbursement amount
    pipeline = [{"$group": {"_id": None, "total": {"$sum": "$amount"}}}]
    result = await db.disbursements.aggregate(pipeline).to_list(1)
    total_disbursed = result[0]["total"] if result else 0

    # By category
    cat_pipeline = [
        {"$group": {"_id": "$personal_info.category", "count": {"$sum": 1}}}
    ]
    by_category_raw = await db.applications.aggregate(cat_pipeline).to_list(10)
    by_category = {r["_id"]: r["count"] for r in by_category_raw if r["_id"]}

    # By state (top 10)
    state_pipeline = [
        {"$group": {"_id": "$personal_info.state", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
        {"$limit": 10},
    ]
    by_state_raw = await db.applications.aggregate(state_pipeline).to_list(10)
    by_state = [{"state": r["_id"], "count": r["count"]} for r in by_state_raw if r["_id"]]

    # Monthly applications (last 6 months)
    six_months_ago = datetime.utcnow() - timedelta(days=180)
    monthly_pipeline = [
        {"$match": {"created_at": {"$gte": six_months_ago}}},
        {"$group": {
            "_id": {
                "year": {"$year": "$created_at"},
                "month": {"$month": "$created_at"},
            },
            "count": {"$sum": 1},
        }},
        {"$sort": {"_id.year": 1, "_id.month": 1}},
    ]
    monthly_raw = await db.applications.aggregate(monthly_pipeline).to_list(6)
    monthly = [
        {
            "month": f"{r['_id']['year']}-{r['_id']['month']:02d}",
            "count": r["count"],
        }
        for r in monthly_raw
    ]

    # CV pass rate
    cv_passed = await db.documents.count_documents({"cv_status": "passed"})
    cv_failed = await db.documents.count_documents({"cv_status": "failed"})
    cv_review = await db.documents.count_documents({"cv_status": "manual_review"})
    cv_pending = await db.documents.count_documents({"cv_status": "pending"})

    return success_response(data={
        "applications": {
            "total": total_apps,
            "draft": draft,
            "submitted": submitted,
            "under_review": under_review,
            "approved": approved,
            "rejected": rejected,
            "disbursed": disbursed,
        },
        "students": total_students,
        "documents": total_docs,
        "disbursement": {
            "count": disbursed,
            "total_amount": total_disbursed,
        },
        "cv_stats": {
            "passed": cv_passed,
            "failed": cv_failed,
            "manual_review": cv_review,
            "pending": cv_pending,
        },
        "by_category": by_category,
        "by_state": by_state,
        "monthly_applications": monthly,
    })


@router.get("/student/stats", response_model=dict)
async def student_stats(current_user=Depends(get_current_student)):
    """Dashboard stats for current student."""
    db = get_db()
    student_id = str(current_user["id"])

    app = await db.applications.find_one(
        {"student_id": student_id},
        sort=[("created_at", -1)],
    )

    if not app:
        return success_response(data={
            "has_application": False,
            "application": None,
            "documents": [],
            "disbursement": None,
        })

    app_id = str(app["_id"])
    docs = await db.documents.find({"application_id": app_id}).to_list(10)

    disbursement = await db.disbursements.find_one({"application_id": app_id})

    doc_summary = []
    from models.document import DOC_LABELS, REQUIRED_DOCS
    uploaded = {d["doc_type"] for d in docs}

    for dt in REQUIRED_DOCS:
        doc = next((d for d in docs if d["doc_type"] == dt), None)
        doc_summary.append({
            "doc_type": dt,
            "label": DOC_LABELS[dt],
            "uploaded": dt in uploaded,
            "cv_status": doc["cv_status"] if doc else None,
            "document_id": str(doc["_id"]) if doc else None,
        })

    return success_response(data={
        "has_application": True,
        "application": serialize_doc(app),
        "documents": doc_summary,
        "all_docs_uploaded": len(uploaded) == len(REQUIRED_DOCS),
        "disbursement": serialize_doc(disbursement) if disbursement else None,
    })
