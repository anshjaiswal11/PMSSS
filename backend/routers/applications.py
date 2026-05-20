from fastapi import APIRouter, HTTPException, Depends
from bson import ObjectId
from datetime import datetime
from typing import Optional

from config import get_db
from models.application import ApplicationCreate, ApplicationUpdate, SCHOLARSHIP_AMOUNTS
from services.application_verification import verify_application_documents
from utils.jwt_utils import get_current_user, get_current_student
from utils.response_utils import serialize_doc, success_response

router = APIRouter()


@router.post("/", response_model=dict, status_code=201)
async def create_application(
    app_data: ApplicationCreate,
    current_user=Depends(get_current_student),
):
    """Create a new scholarship application (draft)."""
    db = get_db()
    # Check for existing non-rejected application
    existing = await db.applications.find_one({
        "student_id": str(current_user["id"]),
        "status": {"$nin": ["rejected"]},
    })
    if existing:
        raise HTTPException(
            status_code=409,
            detail=f"You already have an active application (status: {existing['status']})",
        )

    category = app_data.personal_info.category
    scholarship_amount = SCHOLARSHIP_AMOUNTS.get(category, 30000)

    doc = {
        "student_id": str(current_user["id"]),
        "student_name": current_user["name"],
        "student_email": current_user["email"],
        "personal_info": app_data.personal_info.model_dump(),
        "academic_info": app_data.academic_info.model_dump(),
        "family_info": app_data.family_info.model_dump(),
        "bank_info": app_data.bank_info.model_dump(),
        "status": "draft",
        "scholarship_amount": scholarship_amount,
        "created_at": datetime.utcnow(),
        "submitted_at": None,
        "reviewed_at": None,
        "reviewed_by": None,
        "remarks": None,
    }

    result = await db.applications.insert_one(doc)

    # Audit log
    await db.audit_logs.insert_one({
        "actor": str(current_user["id"]),
        "action": "application_created",
        "target_id": str(result.inserted_id),
        "timestamp": datetime.utcnow(),
    })

    return success_response(
        data={"application_id": str(result.inserted_id)},
        message="Application created as draft",
    )


@router.get("/my", response_model=dict)
async def get_my_applications(current_user=Depends(get_current_student)):
    """Get all applications belonging to current student."""
    db = get_db()
    apps = await db.applications.find(
        {"student_id": str(current_user["id"])}
    ).sort("created_at", -1).to_list(50)

    serialized = []
    for app in apps:
        a = serialize_doc(app)
        # Count documents
        doc_count = await db.documents.count_documents({"application_id": a["id"]})
        a["documents_count"] = doc_count
        serialized.append(a)

    return success_response(data=serialized)


@router.get("/{application_id}", response_model=dict)
async def get_application(
    application_id: str,
    current_user=Depends(get_current_user),
):
    """Get a single application by ID."""
    db = get_db()
    if not ObjectId.is_valid(application_id):
        raise HTTPException(status_code=400, detail="Invalid application ID")

    query = {"_id": ObjectId(application_id)}
    if current_user["role"] == "student":
        query["student_id"] = str(current_user["id"])

    app = await db.applications.find_one(query)
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")

    result = serialize_doc(app)

    # Attach documents
    docs = await db.documents.find(
        {"application_id": application_id}
    ).to_list(20)
    result["documents"] = [serialize_doc(d) for d in docs]

    return success_response(data=result)


@router.put("/{application_id}", response_model=dict)
async def update_application(
    application_id: str,
    updates: ApplicationUpdate,
    current_user=Depends(get_current_student),
):
    """Update a draft application."""
    db = get_db()
    if not ObjectId.is_valid(application_id):
        raise HTTPException(status_code=400, detail="Invalid application ID")

    app = await db.applications.find_one({
        "_id": ObjectId(application_id),
        "student_id": str(current_user["id"]),
    })
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")
    if app["status"] != "draft":
        raise HTTPException(
            status_code=400,
            detail=f"Cannot edit application with status '{app['status']}'",
        )

    update_data = {}
    if updates.personal_info:
        update_data["personal_info"] = updates.personal_info.model_dump()
        # Recalculate scholarship amount
        category = updates.personal_info.category
        update_data["scholarship_amount"] = SCHOLARSHIP_AMOUNTS.get(category, 30000)
    if updates.academic_info:
        update_data["academic_info"] = updates.academic_info.model_dump()
    if updates.family_info:
        update_data["family_info"] = updates.family_info.model_dump()
    if updates.bank_info:
        update_data["bank_info"] = updates.bank_info.model_dump()

    update_data["updated_at"] = datetime.utcnow()

    await db.applications.update_one(
        {"_id": ObjectId(application_id)},
        {"$set": update_data},
    )
    return success_response(message="Application updated")


@router.post("/{application_id}/submit", response_model=dict)
async def submit_application(
    application_id: str,
    current_user=Depends(get_current_student),
):
    """Submit application for review. Requires all 5 documents."""
    db = get_db()
    if not ObjectId.is_valid(application_id):
        raise HTTPException(status_code=400, detail="Invalid application ID")

    app = await db.applications.find_one({
        "_id": ObjectId(application_id),
        "student_id": str(current_user["id"]),
    })
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")
    if app["status"] != "draft":
        raise HTTPException(status_code=400, detail="Application already submitted")

    # Check required documents
    from models.document import REQUIRED_DOCS
    docs = await db.documents.find(
        {"application_id": application_id}
    ).to_list(20)
    uploaded_types = {d["doc_type"] for d in docs}
    missing = [dt for dt in REQUIRED_DOCS if dt not in uploaded_types]

    if missing:
        from models.document import DOC_LABELS
        missing_labels = [DOC_LABELS.get(m, m) for m in missing]
        raise HTTPException(
            status_code=400,
            detail=f"Missing required documents: {', '.join(missing_labels)}",
        )

    final_status, remarks, verified_docs = await verify_application_documents(
        db,
        application_id,
        app,
    )

    now = datetime.utcnow()
    await db.applications.update_one(
        {"_id": ObjectId(application_id)},
        {"$set": {
            "status": final_status,
            "submitted_at": now,
            "reviewed_at": now,
            "reviewed_by": "ai_verification",
            "reviewer_name": "AI Verification",
            "remarks": remarks,
        }},
    )

    # Audit
    await db.audit_logs.insert_one({
        "actor": str(current_user["id"]),
        "action": f"application_submitted_ai_{final_status}",
        "target_id": application_id,
        "timestamp": datetime.utcnow(),
        "metadata": {"remarks": remarks},
    })

    return success_response(
        message=f"Application submitted and {final_status} by AI verification.",
        data={
            "status": final_status,
            "remarks": remarks,
            "documents": [serialize_doc(doc) for doc in verified_docs],
        },
    )
