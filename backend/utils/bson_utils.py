from datetime import date, datetime
from typing import Any

from bson import ObjectId


def make_bson_safe(value: Any) -> Any:
    """Convert OpenCV/NumPy values into plain Python types MongoDB can store."""
    if value is None or isinstance(value, (str, int, float, bool, datetime, date)):
        return value

    if isinstance(value, ObjectId):
        return str(value)

    if isinstance(value, dict):
        return {str(key): make_bson_safe(item) for key, item in value.items()}

    if isinstance(value, (list, tuple, set)):
        return [make_bson_safe(item) for item in value]

    if hasattr(value, "item"):
        try:
            return make_bson_safe(value.item())
        except Exception:
            pass

    if hasattr(value, "tolist"):
        try:
            return make_bson_safe(value.tolist())
        except Exception:
            pass

    return str(value)
