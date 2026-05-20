from fastapi import APIRouter, HTTPException, Depends, Query
from bson import ObjectId
from datetime import datetime
import uuid

from config import get_db
from models.disbursement import AdminReview, DisbursementCreate
from models.application import SCHOLARSHIP_AMOUNTS
from utils.jwt_utils import get_current_admin
from utils.response_utils import serialize_doc, success_response

router = APIRouter()


@router.get("/applications", response_model=dict)
async def list_all_applications(
    status: str = Query(None),
    category: str = Query(None),
    state: str = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(20, le=100),
    current_user=Depends(get_current_admin),
):
    """List all applications with filtering."""
    db = get_db()
    query = {}
    if status:
        query["status"] = status
    if category:
        query["personal_info.category"] = category
    if state:
        query["personal_info.state"] = {"$regex": state, "$options": "i"}

    skip = (page - 1) * limit
    total = await db.applications.count_documents(query)
    apps = await db.applications.find(query).sort("created_at", -1).skip(skip).limit(limit).to_list(limit)

    serialized = []
    for app in apps:
        a = serialize_doc(app)
        doc_count = await db.documents.count_documents({"application_id": a["id"]})
        cv_passed_count = await db.documents.count_documents({
            "application_id": a["id"],
            "cv_status": "passed",
        })
        a["documents_count"] = doc_count
        a["cv_passed_count"] = cv_passed_count
        serialized.append(a)

    return success_response(
        data=serialized,
        total=total,
        page=page,
        pages=(total + limit - 1) // limit,
    )


@router.get("/applications/{application_id}", response_model=dict)
async def get_application_detail(
    application_id: str,
    current_user=Depends(get_current_admin),
):
    """Get full application detail with all CV results."""
    db = get_db()
    if not ObjectId.is_valid(application_id):
        raise HTTPException(status_code=400, detail="Invalid ID")

    app = await db.applications.find_one({"_id": ObjectId(application_id)})
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")

    result = serialize_doc(app)

    # Attach documents with CV results
    docs = await db.documents.find({"application_id": application_id}).to_list(10)
    result["documents"] = [serialize_doc(d) for d in docs]

    # Attach verifications
    verifs = await db.verifications.find({"application_id": application_id}).to_list(10)
    result["verifications"] = [serialize_doc(v) for v in verifs]

    # Student info
    if app.get("student_id"):
        student = await db.users.find_one({"_id": ObjectId(app["student_id"])})
        if student:
            result["student"] = {
                "id": str(student["_id"]),
                "name": student["name"],
                "email": student["email"],
                "phone": student.get("phone"),
                "state": student.get("state"),
            }

    return success_response(data=result)


@router.put("/applications/{application_id}/review", response_model=dict)
async def review_application(
    application_id: str,
    review: AdminReview,
    current_user=Depends(get_current_admin),
):
    """Approve or reject an application."""
    db = get_db()
    if not ObjectId.is_valid(application_id):
        raise HTTPException(status_code=400, detail="Invalid ID")

    if review.status not in ("approved", "rejected"):
        raise HTTPException(status_code=400, detail="Status must be 'approved' or 'rejected'")

    app = await db.applications.find_one({"_id": ObjectId(application_id)})
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")

    if app["status"] not in ("submitted", "under_review"):
        raise HTTPException(
            status_code=400,
            detail=f"Cannot review application with status '{app['status']}'",
        )

    update = {
        "status": review.status,
        "reviewed_at": datetime.utcnow(),
        "reviewed_by": str(current_user["id"]),
        "reviewer_name": current_user["name"],
        "remarks": review.remarks,
    }
    if review.scholarship_amount:
        update["scholarship_amount"] = review.scholarship_amount

    await db.applications.update_one(
        {"_id": ObjectId(application_id)},
        {"$set": update},
    )

    # Audit
    await db.audit_logs.insert_one({
        "actor": str(current_user["id"]),
        "actor_name": current_user["name"],
        "action": f"application_{review.status}",
        "target_id": application_id,
        "timestamp": datetime.utcnow(),
        "metadata": {"remarks": review.remarks},
    })

    return success_response(
        message=f"Application {review.status} successfully",
        data={"status": review.status},
    )


@router.post("/applications/{application_id}/disburse", response_model=dict)
async def disburse_scholarship(
    application_id: str,
    current_user=Depends(get_current_admin),
):
    """Disburse scholarship to an approved application."""
    db = get_db()
    if not ObjectId.is_valid(application_id):
        raise HTTPException(status_code=400, detail="Invalid ID")

    app = await db.applications.find_one({"_id": ObjectId(application_id)})
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")

    if app["status"] != "approved":
        raise HTTPException(
            status_code=400,
            detail=f"Application must be approved before disbursement (current: {app['status']})",
        )

    amount = app.get("scholarship_amount", 30000)
    transaction_ref = f"PMSSS{datetime.utcnow().strftime('%Y%m%d')}{uuid.uuid4().hex[:8].upper()}"

    # Create disbursement record
    disb_doc = {
        "application_id": application_id,
        "student_id": app.get("student_id"),
        "student_name": app.get("student_name"),
        "student_email": app.get("student_email"),
        "amount": amount,
        "status": "disbursed",
        "disbursed_at": datetime.utcnow(),
        "disbursed_by": str(current_user["id"]),
        "disbursed_by_name": current_user["name"],
        "transaction_ref": transaction_ref,
        "bank_info": app.get("bank_info"),
        "remarks": f"Scholarship disbursed by {current_user['name']}",
    }

    await db.disbursements.insert_one(disb_doc)

    # Update application status
    await db.applications.update_one(
        {"_id": ObjectId(application_id)},
        {"$set": {
            "status": "disbursed",
            "disbursed_at": datetime.utcnow(),
            "transaction_ref": transaction_ref,
        }},
    )

    # Audit log
    await db.audit_logs.insert_one({
        "actor": str(current_user["id"]),
        "actor_name": current_user["name"],
        "action": "scholarship_disbursed",
        "target_id": application_id,
        "timestamp": datetime.utcnow(),
        "metadata": {"amount": amount, "transaction_ref": transaction_ref},
    })

    return success_response(
        message=f"Scholarship of ₹{amount:,.0f} disbursed successfully",
        data={"transaction_ref": transaction_ref, "amount": amount},
    )


@router.put("/applications/{application_id}/status", response_model=dict)
async def update_status(
    application_id: str,
    new_status: str,
    current_user=Depends(get_current_admin),
):
    """Update application to 'under_review' status."""
    db = get_db()
    allowed = ("under_review", "submitted")
    if new_status not in allowed:
        raise HTTPException(status_code=400, detail=f"Status must be one of: {allowed}")

    await db.applications.update_one(
        {"_id": ObjectId(application_id)},
        {"$set": {"status": new_status, "updated_at": datetime.utcnow()}},
    )
    return success_response(message=f"Status updated to {new_status}")


@router.get("/disbursements", response_model=dict)
async def list_disbursements(
    page: int = Query(1, ge=1),
    limit: int = Query(20, le=100),
    current_user=Depends(get_current_admin),
):
    """List all disbursements."""
    db = get_db()
    skip = (page - 1) * limit
    total = await db.disbursements.count_documents({})
    disbs = await db.disbursements.find({}).sort("disbursed_at", -1).skip(skip).limit(limit).to_list(limit)
    return success_response(
        data=[serialize_doc(d) for d in disbs],
        total=total,
    )


@router.get("/audit-logs", response_model=dict)
async def get_audit_logs(
    limit: int = Query(50, le=200),
    current_user=Depends(get_current_admin),
):
    """Get recent audit logs."""
    db = get_db()
    logs = await db.audit_logs.find({}).sort("timestamp", -1).limit(limit).to_list(limit)
    return success_response(data=[serialize_doc(l) for l in logs])


@router.get("/users", response_model=dict)
async def list_students(
    page: int = Query(1, ge=1),
    limit: int = Query(20, le=100),
    current_user=Depends(get_current_admin),
):
    """List all student accounts."""
    db = get_db()
    skip = (page - 1) * limit
    total = await db.users.count_documents({"role": "student"})
    users = await db.users.find(
        {"role": "student"},
        {"password": 0}
    ).sort("created_at", -1).skip(skip).limit(limit).to_list(limit)

    return success_response(
        data=[serialize_doc(u) for u in users],
        total=total,
    )
