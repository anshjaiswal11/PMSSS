import os
import uuid
import aiofiles
from fastapi import UploadFile, HTTPException
from config import settings

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".pdf"}
MAX_FILE_BYTES = settings.max_file_size_mb * 1024 * 1024

DOC_SUBDIRS = {
    "photo": "photos",
    "aadhaar": "aadhaar",
    "income_certificate": "income_certificates",
    "marksheet": "marksheets",
    "bank_passbook": "bank_passbooks",
}


async def save_upload_file(file: UploadFile, doc_type: str) -> dict:
    """Validate and save an uploaded document. Returns file metadata."""
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"File type {ext} not allowed. Use JPG, PNG or PDF.",
        )

    content = await file.read()
    if len(content) > MAX_FILE_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"File too large. Max size is {settings.max_file_size_mb}MB.",
        )

    subdir = DOC_SUBDIRS.get(doc_type, "misc")
    save_dir = os.path.join(settings.upload_dir, subdir)
    os.makedirs(save_dir, exist_ok=True)

    unique_name = f"{uuid.uuid4().hex}{ext}"
    file_path = os.path.join(subdir, unique_name)
    full_path = os.path.join(settings.upload_dir, file_path)

    async with aiofiles.open(full_path, "wb") as f:
        await f.write(content)

    return {
        "original_filename": file.filename,
        "file_path": file_path,
        "file_size": len(content),
        "content_type": file.content_type,
        "full_path": full_path,
    }


def get_full_path(file_path: str) -> str:
    return os.path.join(settings.upload_dir, file_path)


def delete_file(file_path: str):
    full = get_full_path(file_path)
    if os.path.exists(full):
        os.remove(full)
