"""
OCR Service — Tesseract + OpenCV preprocessing
Extracts structured text fields from each document type.
"""
import re
import cv2
import numpy as np
import pytesseract
from PIL import Image
from config import settings
from typing import Dict, Any, Optional

# Set Tesseract path (Windows)
try:
    pytesseract.pytesseract.tesseract_cmd = settings.tesseract_cmd
except Exception:
    pass  # Use system PATH on Linux/Mac


def _preprocess_image(img: np.ndarray) -> np.ndarray:
    """Standard preprocessing pipeline for better OCR accuracy."""
    # Convert to grayscale
    if len(img.shape) == 3:
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    else:
        gray = img.copy()

    # Denoise
    denoised = cv2.fastNlMeansDenoising(gray, h=10)

    # Adaptive thresholding for uneven lighting
    thresh = cv2.adaptiveThreshold(
        denoised, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY, 11, 2
    )

    # Morphological cleanup
    kernel = np.ones((1, 1), np.uint8)
    processed = cv2.morphologyEx(thresh, cv2.MORPH_CLOSE, kernel)

    return processed


def _deskew(img: np.ndarray) -> np.ndarray:
    """Correct image skew using Hough line detection."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if len(img.shape) == 3 else img
    edges = cv2.Canny(gray, 50, 150, apertureSize=3)
    lines = cv2.HoughLines(edges, 1, np.pi / 180, threshold=100)

    if lines is None:
        return img

    angles = []
    for line in lines[:20]:
        rho, theta = line[0]
        angle = (theta * 180 / np.pi) - 90
        if -45 < angle < 45:
            angles.append(angle)

    if not angles:
        return img

    median_angle = np.median(angles)
    if abs(median_angle) < 0.5:
        return img

    h, w = img.shape[:2]
    center = (w // 2, h // 2)
    M = cv2.getRotationMatrix2D(center, median_angle, 1.0)
    rotated = cv2.warpAffine(img, M, (w, h), flags=cv2.INTER_CUBIC,
                              borderMode=cv2.BORDER_REPLICATE)
    return rotated


def extract_text(image_path: str) -> str:
    """Extract raw text from an image using Tesseract."""
    try:
        img = cv2.imread(image_path)
        if img is None:
            img_pil = Image.open(image_path).convert("RGB")
            img = np.array(img_pil)
            img = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)

        deskewed = _deskew(img)
        processed = _preprocess_image(deskewed)

        # OCR with best accuracy config
        custom_config = r"--oem 3 --psm 6 -l eng"
        text = pytesseract.image_to_string(processed, config=custom_config)
        return text.strip()
    except Exception as e:
        return f"OCR_ERROR: {str(e)}"


def extract_aadhaar_data(image_path: str) -> Dict[str, Any]:
    """Extract name, DOB, UID from Aadhaar card."""
    text = extract_text(image_path)
    data: Dict[str, Any] = {"raw_text": text, "fields_extracted": []}

    # Extract 12-digit Aadhaar number
    uid_match = re.findall(r"\b\d{4}\s?\d{4}\s?\d{4}\b", text)
    if uid_match:
        data["aadhaar_number"] = uid_match[0].replace(" ", "")
        data["fields_extracted"].append("aadhaar_number")

    # Extract DOB
    dob_match = re.search(
        r"(?:DOB|Date of Birth|D\.O\.B)[:\s]*(\d{2}[/\-]\d{2}[/\-]\d{4})", text, re.I
    )
    if dob_match:
        data["dob"] = dob_match.group(1)
        data["fields_extracted"].append("dob")

    # Extract gender
    if re.search(r"\bMALE\b", text, re.I):
        data["gender"] = "male"
        data["fields_extracted"].append("gender")
    elif re.search(r"\bFEMALE\b", text, re.I):
        data["gender"] = "female"
        data["fields_extracted"].append("gender")

    # Look for name (usually first prominent line before UID)
    lines = [l.strip() for l in text.split("\n") if len(l.strip()) > 3]
    for line in lines:
        if re.match(r"^[A-Za-z\s\.]+$", line) and 4 < len(line) < 60:
            if not any(kw in line.lower() for kw in
                       ["government", "india", "aadhaar", "unique", "authority"]):
                data["name"] = line
                data["fields_extracted"].append("name")
                break

    data["extraction_score"] = len(data["fields_extracted"]) / 3 * 100
    return data


def extract_income_certificate_data(image_path: str) -> Dict[str, Any]:
    """Extract income amount, name, date from income certificate."""
    text = extract_text(image_path)
    data: Dict[str, Any] = {"raw_text": text, "fields_extracted": []}

    # Extract income amount (Rs./INR followed by number)
    income_match = re.search(
        r"(?:Rs\.?|INR|₹|income)[:\s]*([0-9,]+(?:\.[0-9]{2})?)", text, re.I
    )
    if income_match:
        data["annual_income"] = income_match.group(1).replace(",", "")
        data["fields_extracted"].append("annual_income")

    # Extract date
    date_match = re.search(r"\b(\d{1,2}[/\-]\d{1,2}[/\-]\d{4})\b", text)
    if date_match:
        data["issue_date"] = date_match.group(1)
        data["fields_extracted"].append("issue_date")

    # Certificate number
    cert_match = re.search(r"(?:No\.|Number|Certificate)[:\s#]*([A-Z0-9\-/]+)", text, re.I)
    if cert_match:
        data["cert_number"] = cert_match.group(1)
        data["fields_extracted"].append("cert_number")

    data["extraction_score"] = len(data["fields_extracted"]) / 3 * 100
    return data


def extract_marksheet_data(image_path: str) -> Dict[str, Any]:
    """Extract percentage, school name, year from marksheet."""
    text = extract_text(image_path)
    data: Dict[str, Any] = {"raw_text": text, "fields_extracted": []}

    # Extract percentage
    pct_match = re.search(r"(\d{2,3}(?:\.\d{1,2})?)\s*%", text)
    if pct_match:
        data["percentage"] = float(pct_match.group(1))
        data["fields_extracted"].append("percentage")

    # Extract year
    year_match = re.search(r"\b(20\d{2})\b", text)
    if year_match:
        data["year"] = year_match.group(1)
        data["fields_extracted"].append("year")

    # Extract roll number
    roll_match = re.search(r"(?:Roll|Reg|Enrollment)[:\s#]*([A-Z0-9\-]+)", text, re.I)
    if roll_match:
        data["roll_number"] = roll_match.group(1)
        data["fields_extracted"].append("roll_number")

    # Look for board name
    for board in ["CBSE", "ICSE", "ISC", "CISCE", "RBSE", "BSEB", "MP Board"]:
        if board.lower() in text.lower():
            data["board"] = board
            data["fields_extracted"].append("board")
            break

    data["extraction_score"] = len(data["fields_extracted"]) / 4 * 100
    return data


def extract_bank_passbook_data(image_path: str) -> Dict[str, Any]:
    """Extract account number, IFSC, bank name from passbook."""
    text = extract_text(image_path)
    data: Dict[str, Any] = {"raw_text": text, "fields_extracted": []}

    # Account number (9-18 digits)
    acc_match = re.findall(r"\b\d{9,18}\b", text)
    if acc_match:
        data["account_number"] = acc_match[0]
        data["fields_extracted"].append("account_number")

    # IFSC code (4 alpha + 7 alphanumeric)
    ifsc_match = re.search(r"\b([A-Z]{4}0[A-Z0-9]{6})\b", text)
    if ifsc_match:
        data["ifsc_code"] = ifsc_match.group(1)
        data["fields_extracted"].append("ifsc_code")

    # Bank name keywords
    for bank in ["SBI", "PNB", "BOB", "HDFC", "ICICI", "AXIS", "CANARA",
                 "UCO", "UNION", "CENTRAL", "INDIAN", "ALLAHABAD"]:
        if bank.lower() in text.lower():
            data["bank_name"] = bank
            data["fields_extracted"].append("bank_name")
            break

    data["extraction_score"] = len(data["fields_extracted"]) / 3 * 100
    return data


def extract_by_doc_type(image_path: str, doc_type: str) -> Dict[str, Any]:
    """Route extraction to the correct function based on document type."""
    extractors = {
        "aadhaar": extract_aadhaar_data,
        "income_certificate": extract_income_certificate_data,
        "marksheet": extract_marksheet_data,
        "bank_passbook": extract_bank_passbook_data,
        "photo": lambda p: {"raw_text": "", "note": "No OCR for passport photo", "extraction_score": 100},
    }
    fn = extractors.get(doc_type)
    if fn:
        return fn(image_path)
    return {"raw_text": extract_text(image_path), "extraction_score": 50}
