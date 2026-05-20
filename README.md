# PMSSS Paperless Scholarship System

A full-stack scholarship application portal for the Prime Minister's Special Scholarship Scheme style workflow. Students can register, fill an application form, upload required documents, and submit the application. The backend automatically runs a computer-vision verification pipeline on uploaded documents and updates the application status to approved or rejected based on the verification result.

This project is built as a practical demonstration of document automation using FastAPI, MongoDB, OCR, OpenCV, and a static frontend.

## Table of Contents

- [Main Features](#main-features)
- [Technology Stack](#technology-stack)
- [Project Structure](#project-structure)
- [Required Documents](#required-documents)
- [Application Status Flow](#application-status-flow)
- [How The Computer Vision System Works](#how-the-computer-vision-system-works)
- [Complete Verification Flow](#complete-verification-flow)
- [Backend Architecture](#backend-architecture)
- [Frontend Architecture](#frontend-architecture)
- [Database Collections](#database-collections)
- [API Overview](#api-overview)
- [Local Setup](#local-setup)
- [Running The Project](#running-the-project)
- [Tesseract OCR Setup](#tesseract-ocr-setup)
- [How Auto Approval And Rejection Works](#how-auto-approval-and-rejection-works)
- [Troubleshooting](#troubleshooting)
- [Limitations](#limitations)
- [Future Improvements](#future-improvements)

## Main Features

- Student registration and login.
- Admin login and admin dashboard.
- Multi-step student application form.
- Upload of five required documents.
- Automatic document analysis after upload.
- OCR extraction using Tesseract.
- Image quality checks using OpenCV.
- Document alignment and boundary detection.
- Basic tamper detection using classical computer vision.
- Face detection for passport photo and Aadhaar.
- Face comparison between passport photo and Aadhaar image.
- Cross-validation between form data and OCR-extracted document data.
- Wrong-document detection, for example Aadhaar uploaded in place of bank passbook.
- Automatic application approval or rejection at submit time.
- Admin review, disbursement, audit log, and dashboard views.

## Technology Stack

### Backend

- Python
- FastAPI
- Uvicorn
- MongoDB
- Motor async MongoDB driver
- Pydantic
- JWT authentication
- Passlib password hashing
- OpenCV
- Tesseract OCR through pytesseract
- Pillow
- NumPy

### Frontend

- HTML
- CSS
- Vanilla JavaScript
- Browser fetch API
- Static file server

### Storage

- MongoDB for users, applications, documents, verifications, disbursements, and audit logs.
- Local filesystem for uploaded files under `backend/uploads`.

## Project Structure

```text
pmsss/
  backend/
    main.py
    config.py
    requirements.txt
    models/
      application.py
      document.py
      disbursement.py
      user.py
    routers/
      auth.py
      applications.py
      documents.py
      admin.py
      dashboard.py
    services/
      cv_pipeline.py
      application_verification.py
      ocr_service.py
      alignment_service.py
      tamper_service.py
      face_service.py
      validation_service.py
    utils/
      bson_utils.py
      file_utils.py
      jwt_utils.py
      response_utils.py
    uploads/
      photos/
      aadhaar/
      income_certificates/
      marksheets/
      bank_passbooks/

  frontend/
    index.html
    login.html
    css/
    js/
      api.js
      auth.js
      application-form.js
      document-upload.js
      student-dashboard.js
      admin-dashboard.js
      cv-results.js
    student/
      apply.html
      dashboard.html
      documents.html
      status.html
    admin/
      dashboard.html
      applications.html
      verification.html
      disbursement.html
```

## Required Documents

Every student application requires these five documents:

| Document Type | Internal Key | Purpose |
| --- | --- | --- |
| Passport Photo | `photo` | Face detection and face comparison |
| Aadhaar Card | `aadhaar` | Identity verification |
| Income Certificate | `income_certificate` | Family income validation |
| 10th/12th Marksheet | `marksheet` | Academic eligibility validation |
| Bank Passbook | `bank_passbook` | Bank account and IFSC validation |

The allowed upload extensions are:

```text
.jpg, .jpeg, .png, .pdf
```

Important: the current CV pipeline is image-focused. JPG and PNG work best. PDF uploads may need extra PDF-to-image conversion support before OCR and OpenCV checks can work reliably.

## Application Status Flow

Application statuses are defined in `backend/models/application.py`:

```text
draft
submitted
under_review
approved
rejected
disbursed
```

In the current implementation:

1. A student creates an application.
2. The application starts as `draft`.
3. The student uploads all required documents.
4. Each upload starts background CV processing.
5. When the student submits the application, the backend runs verification again for all documents.
6. If all documents pass, the application becomes `approved`.
7. If any document fails, is wrong, unreadable, mismatched, or suspicious, the application becomes `rejected`.
8. Admin can later disburse approved applications.

In user-facing language, `approved` means the application has been accepted by the AI verification system.

## How The Computer Vision System Works

The computer vision pipeline is in:

```text
backend/services/cv_pipeline.py
```

It is not a deep-learning model. It is a classical computer-vision pipeline that combines OCR, image processing, face detection, tamper heuristics, and rule-based validation.

For every uploaded document, the pipeline creates a structured result like this:

```json
{
  "document_id": "...",
  "doc_type": "aadhaar",
  "processed_at": "...",
  "issues": [],
  "checks": {},
  "ocr_data": {},
  "alignment_score": 85.2,
  "tamper_score": 12.4,
  "confidence": 91,
  "overall_status": "passed"
}
```

The final document status can be:

```text
pending
processing
passed
failed
manual_review
```

### 1. Image Quality Check

Implemented in:

```text
backend/services/alignment_service.py
```

Function:

```python
check_image_quality(image_path)
```

This check loads the uploaded image with OpenCV and measures:

- Resolution
- Blur
- Brightness
- Darkness
- Over-brightness

Blur is detected using Laplacian variance:

```python
blur_score = cv2.Laplacian(gray, cv2.CV_64F).var()
```

If the blur score is too low, the image is likely blurry.

The system flags:

- `is_blurry`
- `too_dark`
- `too_bright`
- `low_resolution`

These issues reduce the final confidence score and can cause rejection if the document becomes unreadable.

### 2. Document Alignment And Boundary Detection

Implemented in:

```text
backend/services/alignment_service.py
```

Function:

```python
align_document(image_path)
```

This stage tries to find the outer boundary of a document in the image.

The steps are:

1. Convert image to grayscale.
2. Apply Gaussian blur.
3. Run Canny edge detection.
4. Dilate edges to close gaps.
5. Find contours.
6. Pick the largest rectangular contour.
7. Estimate whether the detected contour looks like a document.

The system calculates:

- Document contour area.
- How much of the image is covered by the document.
- Approximate aspect ratio.
- Alignment score from 0 to 100.

If the document boundary is not visible, the system can still continue, but the confidence score is reduced.

### 3. Tamper Detection

Implemented in:

```text
backend/services/tamper_service.py
```

Main function:

```python
full_tamper_analysis(image_path)
```

This combines three checks:

#### Error Level Analysis

Function:

```python
error_level_analysis(image_path)
```

The image is resaved as JPEG at a lower quality, then compared with the original.

The logic is:

1. Open original image.
2. Resave it at JPEG quality 90.
3. Calculate the pixel difference.
4. Enhance the difference image.
5. Measure mean, max, and standard deviation of the difference.

Edited regions can sometimes show different compression behavior. If the difference is unusually high, the document is marked suspicious.

#### Metadata Consistency

Function:

```python
check_metadata_consistency(image_path)
```

The system checks EXIF metadata for editing software names such as:

- Photoshop
- GIMP
- Paint.NET
- Inkscape
- Illustrator

If suspicious software is detected, the tamper score increases.

#### Copy-Move Detection

Function:

```python
analyze_copy_move(image_path)
```

This uses ORB keypoints to find repeated regions inside the same image. Repeated patches can indicate copy-move forgery.

The result is combined into one tamper score:

```text
0 means lower risk
100 means higher risk
```

If the tamper verdict is suspicious, the document is not allowed to pass automatically.

### 4. OCR Extraction

Implemented in:

```text
backend/services/ocr_service.py
```

Main function:

```python
extract_by_doc_type(image_path, doc_type)
```

OCR uses Tesseract through pytesseract.

Before OCR, the image is preprocessed:

1. Convert to grayscale.
2. Denoise the image.
3. Apply adaptive thresholding.
4. Clean small artifacts with morphology.
5. Deskew the image when possible.

Tesseract is called with:

```text
--oem 3 --psm 6 -l eng
```

Each document type has a separate extractor.

#### Aadhaar OCR

Function:

```python
extract_aadhaar_data(image_path)
```

Extracts:

- Aadhaar number
- Name
- DOB
- Gender

Regex is used to detect 12-digit Aadhaar numbers.

#### Income Certificate OCR

Function:

```python
extract_income_certificate_data(image_path)
```

Extracts:

- Annual income
- Issue date
- Certificate number

#### Marksheet OCR

Function:

```python
extract_marksheet_data(image_path)
```

Extracts:

- Percentage
- Passing year
- Roll number
- Board name

#### Bank Passbook OCR

Function:

```python
extract_bank_passbook_data(image_path)
```

Extracts:

- Account number
- IFSC code
- Bank name

#### Passport Photo OCR

Photo documents do not need OCR. The photo extractor returns a successful OCR placeholder because face detection is the important check for this document type.

### 5. Wrong Document Detection

Implemented in:

```text
backend/services/cv_pipeline.py
```

Function:

```python
infer_document_type(ocr_data)
```

This detects whether the uploaded file appears to be a different document type than expected.

Example:

- Expected: `bank_passbook`
- OCR finds: Aadhaar number or UIDAI text
- Result: wrong document uploaded

The detector uses:

- Extracted fields such as `aadhaar_number`, `ifsc_code`, `percentage`, `annual_income`
- OCR keywords such as `aadhaar`, `uidai`, `passbook`, `ifsc`, `marksheet`, `income certificate`

If a wrong document is detected:

```json
{
  "wrong_document": true,
  "overall_status": "failed",
  "confidence": 30
}
```

The final application is rejected with a remark explaining which document was wrong.

### 6. Field Validation Against Application Form

Implemented in:

```text
backend/services/validation_service.py
```

Main function:

```python
validate_by_doc_type(doc_type, ocr_data, application)
```

This compares OCR-extracted values with the application form.

#### Aadhaar Validation

Compares:

- Aadhaar number
- Name
- Gender

Names are compared with a lightweight fuzzy token-overlap check.

#### Income Validation

Compares:

- Declared annual income in form
- Extracted income from income certificate

If the difference is too high, an issue is added.

#### Marksheet Validation

Compares:

- Percentage
- Passing year

#### Bank Passbook Validation

Compares:

- Account number
- IFSC code

If the form says one account number but OCR reads a different account number, the document fails verification.

### 7. Face Detection

Implemented in:

```text
backend/services/face_service.py
```

OpenCV Haar cascades are used:

```python
haarcascade_frontalface_default.xml
haarcascade_eye.xml
```

#### Passport Photo Validation

Function:

```python
validate_passport_photo(image_path)
```

Checks:

- Exactly one face is present.
- Face is centered.
- Face is not too small.
- Face is not too close.
- Eyes are visible.

If no face is detected, the photo fails verification.

#### Aadhaar Face Detection

For Aadhaar documents, the system tries to detect whether a face photo exists on the card.

#### Face Matching

Function:

```python
compare_faces_histogram(photo_path, aadhaar_path)
```

This is a basic histogram comparison, not a production-grade face-recognition model.

Steps:

1. Detect face in passport photo.
2. Detect face in Aadhaar image.
3. Crop both faces.
4. Resize to 100x100.
5. Compare grayscale histograms with Bhattacharyya distance.
6. Convert distance to a similarity score.

If similarity is too low, the system flags the photo for rejection or review.

### 8. Eligibility Check

Implemented in:

```text
backend/services/validation_service.py
```

Function:

```python
check_eligibility(application)
```

Current rules:

- Minimum 60 percent required in 10+2.
- Family income must be below or equal to INR 8,00,000.

Eligibility is checked during marksheet processing to avoid repeating the same rule on every document.

### 9. Confidence Score

Implemented in:

```text
backend/services/cv_pipeline.py
```

Function:

```python
_compute_confidence(result, doc_type)
```

The score starts at 100 and deductions are applied.

Deductions happen for:

- Blurry image.
- Dark image.
- Low resolution.
- Poor alignment.
- High tamper score.
- Low OCR extraction score.
- Validation failures.
- Missing face in photo.
- Low face match score.

Final confidence is clamped between 0 and 100.

### 10. Final Document Decision

The pipeline creates `overall_status`:

```text
passed
manual_review
failed
```

A document can pass only when:

- Confidence is high enough.
- No blocking issue exists.
- Wrong document was not detected.
- No mismatch was found.
- No OCR failure was found.
- No major face or eligibility failure exists.

Blocking issue keywords include:

```text
wrong document
mismatch
not match
tampered
ocr failed
low ocr
no face
minimum
exceeds
```

## Complete Verification Flow

### Upload-Time Flow

File:

```text
backend/routers/documents.py
```

Endpoint:

```text
POST /api/documents/upload
```

Flow:

1. Student uploads a document.
2. Backend validates file extension and file size.
3. File is saved to `backend/uploads/<document-folder>`.
4. A document record is inserted into MongoDB with `cv_status = pending`.
5. A FastAPI background task starts the CV pipeline.
6. The pipeline updates the document status to `processing`.
7. CV results are generated.
8. CV results are converted to BSON-safe Python values.
9. MongoDB stores the final document status and `cv_results`.
10. The frontend polls the document endpoint for status changes.

### Submit-Time Flow

File:

```text
backend/routers/applications.py
```

Endpoint:

```text
POST /api/applications/{application_id}/submit
```

Flow:

1. Student clicks submit.
2. Backend checks that the application belongs to the student.
3. Backend checks that all five required documents are uploaded.
4. `verify_application_documents()` runs.
5. Every required document is reprocessed to get fresh verification results.
6. If any document is not `passed`, the application is rejected.
7. If all documents are `passed`, the application is approved.
8. Application gets `reviewed_by = ai_verification`.
9. A clear remark is saved explaining approval or rejection.

This means the final submit action is the main source of truth for automatic approval or rejection.

## Backend Architecture

### `main.py`

Creates the FastAPI app, configures CORS, mounts uploaded files, registers routers, and seeds the admin user on startup.

### `config.py`

Loads environment variables and creates the MongoDB connection.

Important settings:

```text
MONGODB_URL
DB_NAME
SECRET_KEY
UPLOAD_DIR
MAX_FILE_SIZE_MB
TESSERACT_CMD
ADMIN_EMAIL
ADMIN_PASSWORD
```

### `routers/auth.py`

Handles:

- Student registration.
- Login.
- Current user lookup.
- JWT token generation.

### `routers/applications.py`

Handles:

- Create draft application.
- Get current student's applications.
- Get one application.
- Update draft application.
- Submit and auto-verify application.

### `routers/documents.py`

Handles:

- Upload document.
- List documents for application.
- Get one document.
- Reprocess document.
- Background CV analysis.

### `routers/admin.py`

Handles:

- List all applications.
- Get application detail.
- Admin review.
- Disbursement.
- Audit logs.
- User lists.

### `routers/dashboard.py`

Handles:

- Admin dashboard statistics.
- Student dashboard statistics.

## Frontend Architecture

The frontend is static HTML, CSS, and JavaScript.

### `frontend/js/api.js`

Central API client. All requests go to:

```text
http://localhost:8000/api
```

### `frontend/js/auth.js`

Handles:

- Token storage.
- User storage.
- Auth guards.
- Toast messages.
- Loader overlay.
- Formatting helpers.

### `frontend/js/application-form.js`

Controls the multi-step application form.

### `frontend/js/document-upload.js`

Controls:

- Upload cards.
- File input and drag-drop.
- Upload API call.
- CV status polling.
- Mini verification results.
- Submit button.

### `frontend/js/student-dashboard.js`

Shows student application status, document summary, and alerts.

### `frontend/js/cv-results.js`

Shows detailed CV results for admins and students.

## Database Collections

### `users`

Stores student and admin accounts.

Typical fields:

```text
name
email
password
role
created_at
is_active
```

### `applications`

Stores scholarship applications.

Typical fields:

```text
student_id
student_name
student_email
personal_info
academic_info
family_info
bank_info
status
scholarship_amount
submitted_at
reviewed_at
reviewed_by
reviewer_name
remarks
```

### `documents`

Stores metadata and CV results for uploaded files.

Typical fields:

```text
application_id
student_id
doc_type
doc_label
original_filename
file_path
file_size
content_type
cv_status
cv_results
uploaded_at
processed_at
```

### `verifications`

Stores historical verification results.

Each CV run inserts a verification record.

### `disbursements`

Stores scholarship payment/disbursement records.

### `audit_logs`

Stores system actions such as application creation, submission, approval, rejection, and disbursement.

## API Overview

### Auth

```text
POST /api/auth/register
POST /api/auth/login
GET  /api/auth/me
```

### Applications

```text
POST /api/applications/
GET  /api/applications/my
GET  /api/applications/{application_id}
PUT  /api/applications/{application_id}
POST /api/applications/{application_id}/submit
```

### Documents

```text
POST /api/documents/upload
GET  /api/documents/application/{application_id}
GET  /api/documents/{document_id}
POST /api/documents/{document_id}/reprocess
```

### Dashboard

```text
GET /api/dashboard/student/stats
GET /api/dashboard/admin/stats
```

### Admin

```text
GET  /api/admin/applications
GET  /api/admin/applications/{application_id}
PUT  /api/admin/applications/{application_id}/review
PUT  /api/admin/applications/{application_id}/status
POST /api/admin/applications/{application_id}/disburse
GET  /api/admin/disbursements
GET  /api/admin/audit-logs
GET  /api/admin/users
```

## Local Setup

### 1. Install Python

Python 3.11 is recommended.

Check:

```powershell
python --version
```

### 2. Install MongoDB

Install MongoDB Community Server and make sure it is running locally.

Default URL:

```text
mongodb://localhost:27017
```

### 3. Create Virtual Environment

From the backend folder:

```powershell
cd C:\Users\victus\OneDrive\Desktop\pmsss\backend
python -m venv venv
.\venv\Scripts\activate
```

### 4. Install Backend Requirements

```powershell
pip install -r requirements.txt
```

### 5. Configure Environment

Create or update `.env` in the project root:

```env
MONGODB_URL=mongodb://localhost:27017
DB_NAME=pmsss_db
SECRET_KEY=change-this-to-a-long-random-secret-key
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=1440
UPLOAD_DIR=uploads
MAX_FILE_SIZE_MB=10
TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe
ADMIN_EMAIL=admin@pmsss.gov.in
ADMIN_PASSWORD=Admin@1234
SEND_EMAILS=false
```

## Running The Project

### Start Backend

From:

```text
C:\Users\victus\OneDrive\Desktop\pmsss\backend
```

Run:

```powershell
.\venv\Scripts\python.exe -m uvicorn main:app --reload
```

Backend URL:

```text
http://localhost:8000
```

API docs:

```text
http://localhost:8000/api/docs
```

Health check:

```text
http://localhost:8000/api/health
```

### Start Frontend

From the project root:

```text
C:\Users\victus\OneDrive\Desktop\pmsss
```

Run:

```powershell
backend\venv\Scripts\python.exe -m http.server 5500
```

Frontend URL:

```text
http://localhost:5500/frontend/index.html
```

Student dashboard:

```text
http://localhost:5500/frontend/student/dashboard.html
```

Admin dashboard:

```text
http://localhost:5500/frontend/admin/dashboard.html
```

Default admin account:

```text
Email: admin@pmsss.gov.in
Password: Admin@1234
```

## Tesseract OCR Setup

OCR will not work unless Tesseract is installed on the machine and the backend points to the correct executable path.

### Install With Winget

Open PowerShell as Administrator:

```powershell
winget install -e --id UB-Mannheim.TesseractOCR
```

Verify:

```powershell
& "C:\Program Files\Tesseract-OCR\tesseract.exe" --version
```

Update `.env`:

```env
TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe
```

Restart the backend after installation.

### If OCR Still Fails

Check:

```powershell
Test-Path "C:\Program Files\Tesseract-OCR\tesseract.exe"
```

It should return:

```text
True
```

If it returns `False`, Tesseract is missing or installed in another folder.

## How Auto Approval And Rejection Works

Automatic application verification is implemented in:

```text
backend/services/application_verification.py
```

Function:

```python
verify_application_documents(db, application_id, application)
```

Decision rule:

1. Check all required documents exist.
2. Re-run CV for all documents.
3. If any document status is not `passed`, reject the application.
4. If every document status is `passed`, approve the application.

When rejected, the system stores a detailed remark, for example:

```text
AI verification rejected: Aadhaar Card: Wrong document uploaded.
Expected Aadhaar Card, detected Bank Passbook.
```

When approved, the system stores:

```text
AI verification approved all documents. Average confidence: 91%.
```

## BSON Safety

OpenCV and NumPy often return values like:

```text
numpy.bool_
numpy.int32
numpy.float64
numpy.ndarray
```

MongoDB cannot directly store some of these values.

The utility file:

```text
backend/utils/bson_utils.py
```

converts those values into normal Python types before saving:

```text
numpy.bool_ -> bool
numpy.int32 -> int
numpy.float64 -> float
numpy.ndarray -> list
ObjectId -> string
```

This prevents errors like:

```text
cannot encode object: False, of type: numpy.bool_
```

## Troubleshooting

### Frontend says it cannot connect to server

The backend is not running.

Start it:

```powershell
cd C:\Users\victus\OneDrive\Desktop\pmsss\backend
.\venv\Scripts\python.exe -m uvicorn main:app --reload
```

### OCR confidence is always zero

Most likely Tesseract is not installed or `TESSERACT_CMD` is wrong.

Verify:

```powershell
& "C:\Program Files\Tesseract-OCR\tesseract.exe" --version
```

### AI verification rejects every document

Common causes:

- Tesseract is missing.
- Uploaded image is blurry.
- Uploaded image is too dark.
- Wrong file was uploaded into the wrong document slot.
- PDF upload cannot be processed as an image.
- Aadhaar or bank details in the form do not match OCR output.
- Face is not detected in the passport photo.

### Upload works but status never changes

Possible causes:

- Backend background task crashed.
- MongoDB is not running.
- The file path is invalid.
- OpenCV cannot load the uploaded file.
- Tesseract is missing.

Check backend terminal logs.

### `cannot encode object` error

This happens when raw NumPy/OpenCV values are saved to MongoDB. The project includes `backend/utils/bson_utils.py` to prevent this. Restart the backend after pulling or applying the fix.

### Backend starts but MongoDB errors appear

Make sure MongoDB is running and `MONGODB_URL` is correct.

Default:

```text
mongodb://localhost:27017
```

### Admin login does not work

The admin user is seeded during backend startup if no admin exists.

Default:

```text
admin@pmsss.gov.in
Admin@1234
```

If you changed `.env`, restart the backend.

## Limitations

This project is a demonstration system. It is useful for learning and prototyping, but not production-grade government document verification.

Known limitations:

- Face matching is histogram-based, not deep biometric matching.
- Tamper detection is heuristic and can produce false positives or false negatives.
- OCR accuracy depends heavily on image quality and Tesseract setup.
- PDF documents are accepted by extension but are not fully converted into images before CV processing.
- Aadhaar OCR is regex-based and may fail on many real-world formats.
- Wrong-document detection is keyword and field based, not ML-classifier based.
- Application approval is automatic and strict; real systems should include manual appeal/review.
- Uploaded documents are stored on local disk, not cloud storage.
- No virus scanning is implemented.
- No production-grade audit, encryption-at-rest, or role-permission matrix is implemented.

## Future Improvements

Recommended next improvements:

- Add PDF-to-image conversion with Poppler or PyMuPDF.
- Add stronger OCR post-processing for Indian document formats.
- Add deep-learning document classification.
- Add better face recognition using embeddings.
- Add manual review queue instead of rejecting all non-passed documents.
- Add admin override with reason codes.
- Add email/SMS notifications.
- Add cloud storage for uploaded files.
- Add file virus scanning.
- Add per-document preview in admin verification.
- Add automated tests for upload, CV, submit, and admin review flows.
- Add Docker Compose for MongoDB, backend, and frontend.
- Add production deployment instructions.

## Summary

The system works like this:

1. Student fills the application.
2. Student uploads all five documents.
3. Each document is scanned by OCR, OpenCV quality checks, tamper heuristics, and face checks.
4. OCR values are compared with application form values.
5. Wrong document uploads are detected from OCR fields and keywords.
6. On final submit, all documents are re-verified.
7. If all pass, the application is approved.
8. If any document fails, the application is rejected with a clear reason.
9. Admin can view results and disburse scholarships for approved applications.

