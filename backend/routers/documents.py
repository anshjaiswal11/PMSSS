from fastapi import APIRouter, HTTPException, Depends, UploadFile, File, Form, BackgroundTasks
from bson import ObjectId
from datetime import datetime
import os

from config import get_db
from utils.jwt_utils import get_current_user, get_current_student
from utils.bson_utils import make_bson_safe
from utils.file_utils import save_upload_file, get_full_path
from utils.response_utils import serialize_doc, success_response
from models.document import REQUIRED_DOCS, DOC_LABELS
from services.application_verification import verify_application_documents

router = APIRouter()


async def run_cv_pipeline_bg(document_id: str, application_id: str):
    """Background task: run CV pipeline after upload."""
    db = get_db()
    from services.cv_pipeline import process_document

    doc = await db.documents.find_one({"_id": ObjectId(document_id)})
    app = await db.applications.find_one({"_id": ObjectId(application_id)})
    all_docs = await db.documents.find({"application_id": application_id}).to_list(10)

    if not doc or not app:
        return

    # Mark as processing
    await db.documents.update_one(
        {"_id": ObjectId(document_id)},
        {"$set": {"cv_status": "processing"}},
    )

    try:
        # Add full_path for pipeline
        doc["full_path"] = get_full_path(doc["file_path"])
        result = await process_document(doc, app, all_docs)
        result = make_bson_safe(result)

        cv_status = result.get("overall_status", "manual_review")

        await db.documents.update_one(
            {"_id": ObjectId(document_id)},
            {"$set": {
                "cv_status": cv_status,
                "cv_results": result,
                "processed_at": datetime.utcnow(),
            }},
        )

        # Store in verifications collection
        await db.verifications.insert_one({
            "document_id": document_id,
            "application_id": application_id,
            **result,
            "created_at": datetime.utcnow(),
        })

    except Exception as e:
        await db.documents.update_one(
            {"_id": ObjectId(document_id)},
            {"$set": {
                "cv_status": "failed",
                "cv_results": {
                    "error": str(e),
                    "overall_status": "failed",
                    "confidence": 0,
                    "issues": [f"AI verification failed: {e}"],
                    "checks": {},
                },
                "processed_at": datetime.utcnow(),
            }},
        )
        cv_status = "failed"

    app = await db.applications.find_one({"_id": ObjectId(application_id)})
    if app and app.get("status") == "submitted":
        final_status, remarks, _ = await verify_application_documents(
            db,
            application_id,
            app,
        )
        await db.applications.update_one(
            {"_id": ObjectId(application_id)},
            {"$set": {
                "status": final_status,
                "reviewed_at": datetime.utcnow(),
                "reviewed_by": "ai_verification",
                "reviewer_name": "AI Verification",
                "remarks": remarks,
            }},
        )


@router.post("/upload", response_model=dict, status_code=201)
async def upload_document(
    background_tasks: BackgroundTasks,
    application_id: str = Form(...),
    doc_type: str = Form(...),
    file: UploadFile = File(...),
    current_user=Depends(get_current_student),
):
    """Upload a document for an application. Triggers CV pipeline in background."""
    db = get_db()
    if doc_type not in REQUIRED_DOCS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid doc_type. Allowed: {REQUIRED_DOCS}",
        )

    if not ObjectId.is_valid(application_id):
        raise HTTPException(status_code=400, detail="Invalid application ID")

    # Verify application belongs to student
    app = await db.applications.find_one({
        "_id": ObjectId(application_id),
        "student_id": str(current_user["id"]),
    })
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")

    if app["status"] not in ("draft", "submitted"):
        raise HTTPException(
            status_code=400,
            detail="Cannot upload documents for this application status",
        )

    # Save file
    file_meta = await save_upload_file(file, doc_type)

    # Remove existing doc of same type (replace)
    old_doc = await db.documents.find_one({
        "application_id": application_id,
        "doc_type": doc_type,
    })
    if old_doc:
        # Delete old file
        from utils.file_utils import delete_file
        delete_file(old_doc.get("file_path", ""))
        await db.documents.delete_one({"_id": old_doc["_id"]})

    # Create document record
    doc_record = {
        "application_id": application_id,
        "student_id": str(current_user["id"]),
        "doc_type": doc_type,
        "doc_label": DOC_LABELS.get(doc_type, doc_type),
        "original_filename": file_meta["original_filename"],
        "file_path": file_meta["file_path"],
        "file_size": file_meta["file_size"],
        "content_type": file_meta["content_type"],
        "cv_status": "pending",
        "cv_results": None,
        "uploaded_at": datetime.utcnow(),
        "processed_at": None,
    }

    result = await db.documents.insert_one(doc_record)
    doc_id = str(result.inserted_id)

    # Run CV pipeline asynchronously
    background_tasks.add_task(run_cv_pipeline_bg, doc_id, application_id)

    return success_response(
        data={
            "document_id": doc_id,
            "doc_type": doc_type,
            "doc_label": DOC_LABELS.get(doc_type, doc_type),
            "cv_status": "pending",
            "message": "CV analysis started in background",
        },
        message=f"{DOC_LABELS.get(doc_type, doc_type)} uploaded successfully",
        status_code=201,
    )


@router.get("/application/{application_id}", response_model=dict)
async def get_application_documents(
    application_id: str,
    current_user=Depends(get_current_user),
):
    """Get all documents for an application."""
    db = get_db()
    if not ObjectId.is_valid(application_id):
        raise HTTPException(status_code=400, detail="Invalid application ID")

    query = {"application_id": application_id}
    if current_user["role"] == "student":
        query["student_id"] = str(current_user["id"])

    docs = await db.documents.find(query).to_list(10)
    serialized = [serialize_doc(d) for d in docs]

    # Check which required docs are missing
    uploaded_types = {d["doc_type"] for d in docs}
    missing = [
        {"doc_type": dt, "label": DOC_LABELS[dt]}
        for dt in REQUIRED_DOCS if dt not in uploaded_types
    ]

    return success_response(
        data={
            "documents": serialized,
            "missing_documents": missing,
            "all_uploaded": len(missing) == 0,
        }
    )


@router.get("/{document_id}", response_model=dict)
async def get_document(
    document_id: str,
    current_user=Depends(get_current_user),
):
    """Get a single document with CV results."""
    db = get_db()
    if not ObjectId.is_valid(document_id):
        raise HTTPException(status_code=400, detail="Invalid document ID")

    query = {"_id": ObjectId(document_id)}
    if current_user["role"] == "student":
        query["student_id"] = str(current_user["id"])

    doc = await db.documents.find_one(query)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    return success_response(data=serialize_doc(doc))


@router.post("/{document_id}/reprocess", response_model=dict)
async def reprocess_document(
    document_id: str,
    background_tasks: BackgroundTasks,
    current_user=Depends(get_current_user),
):
    """Trigger CV re-processing for a document."""
    db = get_db()
    if not ObjectId.is_valid(document_id):
        raise HTTPException(status_code=400, detail="Invalid document ID")

    doc = await db.documents.find_one({"_id": ObjectId(document_id)})
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    await db.documents.update_one(
        {"_id": ObjectId(document_id)},
        {"$set": {"cv_status": "pending", "cv_results": None}},
    )

    background_tasks.add_task(
        run_cv_pipeline_bg, document_id, doc["application_id"]
    )

    return success_response(message="CV re-processing triggered")
