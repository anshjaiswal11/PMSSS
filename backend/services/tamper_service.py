"""
Tamper Detection Service — Error Level Analysis (ELA).
ELA detects image manipulation by re-saving at lower JPEG quality
and analyzing where high differences remain (manipulated areas).
"""
import cv2
import numpy as np
from PIL import Image, ImageChops, ImageEnhance
import tempfile
import os
from typing import Tuple


def error_level_analysis(image_path: str, quality: int = 90) -> Tuple[float, dict]:
    """
    Perform ELA on an image.
    Returns (tamper_score 0-100, details). Lower = less likely tampered.
    """
    try:
        original = Image.open(image_path).convert("RGB")

        # Save at reduced quality
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
            tmp_path = tmp.name

        original.save(tmp_path, "JPEG", quality=quality)
        resaved = Image.open(tmp_path)

        # Compute difference
        diff = ImageChops.difference(original, resaved)

        # Enhance for visibility
        enhancer = ImageEnhance.Brightness(diff)
        diff_enhanced = enhancer.enhance(20)

        # Convert to numpy for analysis
        diff_arr = np.array(diff_enhanced).astype(float)

        # Calculate statistics
        mean_diff = diff_arr.mean()
        max_diff = diff_arr.max()
        std_diff = diff_arr.std()

        os.unlink(tmp_path)

        # Heuristic: high mean/std difference suggests manipulation
        # Authentic images: low ELA values. Manipulated: high localized values.
        tamper_score = min(mean_diff * 2.5 + std_diff * 0.5, 100)

        is_suspicious = tamper_score > 35

        return round(tamper_score, 2), {
            "ela_mean": round(float(mean_diff), 2),
            "ela_max": round(float(max_diff), 2),
            "ela_std": round(float(std_diff), 2),
            "is_suspicious": is_suspicious,
            "quality_used": quality,
            "interpretation": (
                "Likely authentic" if not is_suspicious else
                "Possible manipulation detected — manual review recommended"
            ),
        }

    except Exception as e:
        return 50.0, {"error": str(e), "is_suspicious": False}


def check_metadata_consistency(image_path: str) -> dict:
    """Check if EXIF metadata indicates tampering (e.g., software edits)."""
    try:
        img = Image.open(image_path)
        exif = img._getexif() if hasattr(img, "_getexif") and img._getexif() else {}

        suspicious_software = ["photoshop", "gimp", "paint.net", "inkscape", "illustrator"]
        software_used = None
        is_edited = False

        if exif:
            # Tag 305 = Software
            software_tag = exif.get(305, "")
            if software_tag:
                software_used = str(software_tag)
                if any(s in software_used.lower() for s in suspicious_software):
                    is_edited = True

        return {
            "exif_available": bool(exif),
            "software_used": software_used,
            "is_edited": is_edited,
            "format": img.format,
            "mode": img.mode,
        }
    except Exception as e:
        return {"error": str(e), "exif_available": False}


def analyze_copy_move(image_path: str) -> dict:
    """
    Simple copy-move forgery detection using keypoint matching (ORB).
    Looks for internally repeated regions.
    """
    try:
        img = cv2.imread(image_path, cv2.IMREAD_GRAYSCALE)
        if img is None:
            return {"copy_move_detected": False, "error": "Cannot load"}

        orb = cv2.ORB_create(nfeatures=500)
        kp, des = orb.detectAndCompute(img, None)

        if des is None or len(kp) < 10:
            return {"copy_move_detected": False, "keypoints": 0}

        bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
        matches = bf.match(des, des)

        # Filter out self-matches (same keypoint)
        valid = [m for m in matches if m.distance > 0 and m.distance < 25]
        copy_move_detected = len(valid) > 30

        return {
            "copy_move_detected": copy_move_detected,
            "matching_keypoints": len(valid),
            "total_keypoints": len(kp),
        }
    except Exception as e:
        return {"copy_move_detected": False, "error": str(e)}


def full_tamper_analysis(image_path: str) -> Tuple[float, dict]:
    """
    Combined tamper analysis: ELA + metadata + copy-move.
    Returns (overall_tamper_score 0-100, full details dict).
    """
    ela_score, ela_details = error_level_analysis(image_path)
    metadata = check_metadata_consistency(image_path)
    copy_move = analyze_copy_move(image_path)

    # Weighted composite score
    meta_penalty = 20 if metadata.get("is_edited", False) else 0
    cm_penalty = 25 if copy_move.get("copy_move_detected", False) else 0

    combined = min(ela_score * 0.6 + meta_penalty + cm_penalty, 100)

    return round(combined, 2), {
        "ela": ela_details,
        "metadata": metadata,
        "copy_move": copy_move,
        "combined_score": round(combined, 2),
        "verdict": "suspicious" if combined > 40 else "authentic",
    }
