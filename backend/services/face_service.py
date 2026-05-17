"""
Face Detection Service — OpenCV Haar Cascade based.
Detects faces in passport photos and Aadhaar cards.
"""
import cv2
import numpy as np
import os
from typing import Tuple, List, Optional

# Load Haar cascade (bundled with OpenCV)
_CASCADE_PATH = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
_EYE_CASCADE_PATH = cv2.data.haarcascades + "haarcascade_eye.xml"

face_cascade = cv2.CascadeClassifier(_CASCADE_PATH)
eye_cascade = cv2.CascadeClassifier(_EYE_CASCADE_PATH)


def detect_faces(image_path: str) -> dict:
    """Detect faces in an image and return count + bounding boxes."""
    img = cv2.imread(image_path)
    if img is None:
        return {"face_count": 0, "faces": [], "error": "Cannot load image"}

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    # Equalize histogram for better detection under varied lighting
    gray = cv2.equalizeHist(gray)

    faces = face_cascade.detectMultiScale(
        gray,
        scaleFactor=1.1,
        minNeighbors=4,
        minSize=(60, 60),
        flags=cv2.CASCADE_SCALE_IMAGE,
    )

    face_list = []
    for (x, y, w, h) in (faces if len(faces) > 0 else []):
        face_roi = gray[y:y + h, x:x + w]
        eyes = eye_cascade.detectMultiScale(face_roi, scaleFactor=1.1, minNeighbors=3)
        face_list.append({
            "x": int(x), "y": int(y), "w": int(w), "h": int(h),
            "eyes_detected": len(eyes),
            "area": int(w * h),
        })

    return {
        "face_count": len(face_list),
        "faces": face_list,
        "image_area": img.shape[0] * img.shape[1],
    }


def validate_passport_photo(image_path: str) -> Tuple[bool, float, dict]:
    """
    Validate passport photo: exactly 1 face, clear, centered.
    Returns (is_valid, confidence_score, details).
    """
    result = detect_faces(image_path)
    img = cv2.imread(image_path)

    if img is None:
        return False, 0.0, {"error": "Cannot load image"}

    h, w = img.shape[:2]
    img_area = h * w

    issues = []
    score = 100.0

    if result["face_count"] == 0:
        issues.append("No face detected in photo")
        score -= 60
    elif result["face_count"] > 1:
        issues.append(f"{result['face_count']} faces detected — only 1 allowed")
        score -= 40
    else:
        face = result["faces"][0]
        # Check face is centered
        cx = face["x"] + face["w"] // 2
        cy = face["y"] + face["h"] // 2
        off_x = abs(cx - w // 2) / w
        off_y = abs(cy - h // 2) / h
        if off_x > 0.25:
            issues.append("Face is not centered horizontally")
            score -= 15
        if off_y > 0.25:
            issues.append("Face is not centered vertically")
            score -= 10

        # Check face size relative to image (should be 60-80% of photo height)
        face_ratio = face["h"] / h
        if face_ratio < 0.4:
            issues.append("Face too small — move camera closer")
            score -= 15
        elif face_ratio > 0.95:
            issues.append("Face too close — step back slightly")
            score -= 10

        # Check eyes visible
        if face.get("eyes_detected", 0) < 1:
            issues.append("Eyes not clearly visible")
            score -= 10

    score = max(0.0, score)
    is_valid = score >= 60 and result["face_count"] == 1

    return is_valid, round(score, 2), {
        "face_count": result["face_count"],
        "issues": issues,
        "image_size": f"{w}x{h}",
        "faces": result["faces"],
    }


def compare_faces_histogram(photo_path: str, aadhaar_path: str) -> Tuple[float, dict]:
    """
    Basic face similarity using histogram comparison.
    (No deep learning — classical approach for demo purposes.)
    Returns (similarity_score 0-100, details).
    """
    def extract_face_crop(path: str) -> Optional[np.ndarray]:
        img = cv2.imread(path)
        if img is None:
            return None
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        gray = cv2.equalizeHist(gray)
        faces = face_cascade.detectMultiScale(gray, 1.1, 4, minSize=(40, 40))
        if len(faces) == 0:
            return None
        x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
        return cv2.resize(gray[y:y + h, x:x + w], (100, 100))

    photo_face = extract_face_crop(photo_path)
    aadhaar_face = extract_face_crop(aadhaar_path)

    if photo_face is None or aadhaar_face is None:
        return 0.0, {
            "compared": False,
            "reason": "Could not extract face from one or both images",
        }

    # Histogram comparison (Bhattacharyya distance)
    hist1 = cv2.calcHist([photo_face], [0], None, [256], [0, 256])
    hist2 = cv2.calcHist([aadhaar_face], [0], None, [256], [0, 256])
    cv2.normalize(hist1, hist1)
    cv2.normalize(hist2, hist2)

    # Bhattacharyya: 0 = identical, 1 = completely different
    dist = cv2.compareHist(hist1, hist2, cv2.HISTCMP_BHATTACHARYYA)
    similarity = round((1 - dist) * 100, 2)

    return similarity, {
        "compared": True,
        "similarity_score": similarity,
        "method": "Histogram Bhattacharyya",
        "threshold": 50,
        "likely_same_person": similarity >= 50,
    }
