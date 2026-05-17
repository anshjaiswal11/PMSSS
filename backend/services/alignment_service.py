"""
Alignment Service — OpenCV document boundary detection & perspective correction.
"""
import cv2
import numpy as np
from typing import Tuple, Optional


def _order_points(pts: np.ndarray) -> np.ndarray:
    """Sort corner points: top-left, top-right, bottom-right, bottom-left."""
    rect = np.zeros((4, 2), dtype="float32")
    s = pts.sum(axis=1)
    diff = np.diff(pts, axis=1)
    rect[0] = pts[np.argmin(s)]
    rect[2] = pts[np.argmax(s)]
    rect[1] = pts[np.argmin(diff)]
    rect[3] = pts[np.argmax(diff)]
    return rect


def _four_point_transform(image: np.ndarray, pts: np.ndarray) -> np.ndarray:
    """Apply perspective transform to crop and straighten the document."""
    rect = _order_points(pts)
    (tl, tr, br, bl) = rect

    widthA = np.linalg.norm(br - bl)
    widthB = np.linalg.norm(tr - tl)
    maxWidth = max(int(widthA), int(widthB))

    heightA = np.linalg.norm(tr - br)
    heightB = np.linalg.norm(tl - bl)
    maxHeight = max(int(heightA), int(heightB))

    dst = np.array([
        [0, 0], [maxWidth - 1, 0],
        [maxWidth - 1, maxHeight - 1], [0, maxHeight - 1]
    ], dtype="float32")

    M = cv2.getPerspectiveTransform(rect, dst)
    return cv2.warpPerspective(image, M, (maxWidth, maxHeight))


def detect_document_contour(image: np.ndarray) -> Optional[np.ndarray]:
    """Find the largest rectangular contour — assumed to be the document."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edged = cv2.Canny(blurred, 75, 200)

    # Dilate to close gaps
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
    dilated = cv2.dilate(edged, kernel, iterations=2)

    contours, _ = cv2.findContours(dilated, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    contours = sorted(contours, key=cv2.contourArea, reverse=True)

    for contour in contours[:5]:
        peri = cv2.arcLength(contour, True)
        approx = cv2.approxPolyDP(contour, 0.02 * peri, True)
        if len(approx) == 4:
            area = cv2.contourArea(approx)
            img_area = image.shape[0] * image.shape[1]
            # Document should occupy at least 15% of the image
            if area > 0.15 * img_area:
                return approx.reshape(4, 2)
    return None


def align_document(image_path: str) -> Tuple[float, dict]:
    """
    Attempt to detect and align the document in the image.
    Returns (alignment_score 0-100, metadata dict).
    """
    img = cv2.imread(image_path)
    if img is None:
        return 0.0, {"error": "Could not load image", "aligned": False}

    h, w = img.shape[:2]
    contour = detect_document_contour(img)

    if contour is None:
        # No clear document boundary — still passable if image is clear
        return 60.0, {
            "aligned": False,
            "note": "Document boundary not clearly detected",
            "image_size": f"{w}x{h}",
        }

    # Calculate alignment quality
    transformed = _four_point_transform(img, contour)
    th, tw = transformed.shape[:2]

    # Score based on aspect ratio (documents are typically rectangular)
    aspect = max(tw, th) / min(tw, th)
    # Most documents: A4 ≈ 1.41, Aadhaar ≈ 1.58
    aspect_score = 100 - min(abs(aspect - 1.5) * 30, 50)

    # Score based on area coverage
    doc_area = cv2.contourArea(contour)
    coverage = (doc_area / (w * h)) * 100
    coverage_score = min(coverage * 1.5, 100)

    alignment_score = (aspect_score * 0.4 + coverage_score * 0.6)

    return round(alignment_score, 2), {
        "aligned": True,
        "document_width": tw,
        "document_height": th,
        "aspect_ratio": round(aspect, 2),
        "coverage_percent": round(coverage, 2),
        "image_size": f"{w}x{h}",
    }


def check_image_quality(image_path: str) -> dict:
    """Check basic image quality — blur, brightness, resolution."""
    img = cv2.imread(image_path)
    if img is None:
        return {"quality_ok": False, "error": "Cannot load image"}

    h, w = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    # Laplacian variance for blur detection
    blur_score = cv2.Laplacian(gray, cv2.CV_64F).var()
    is_blurry = blur_score < 50

    # Brightness
    brightness = gray.mean()
    too_dark = brightness < 40
    too_bright = brightness > 220

    # Resolution check (minimum 300x300)
    low_res = w < 300 or h < 300

    quality_ok = not is_blurry and not too_dark and not too_bright and not low_res

    return {
        "quality_ok": quality_ok,
        "resolution": f"{w}x{h}",
        "blur_score": round(float(blur_score), 2),
        "is_blurry": is_blurry,
        "brightness": round(float(brightness), 2),
        "too_dark": too_dark,
        "too_bright": too_bright,
        "low_resolution": low_res,
    }
