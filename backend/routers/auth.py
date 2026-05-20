from fastapi import APIRouter, HTTPException, Depends, status
from passlib.context import CryptContext
from datetime import datetime

from config import get_db
from models.user import UserCreate, UserLogin, UserOut, Token
from utils.jwt_utils import create_access_token, get_current_user
from utils.response_utils import serialize_doc, success_response

router = APIRouter()
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


@router.post("/register", response_model=dict, status_code=201)
async def register(user_data: UserCreate):
    """Register a new student account."""
    db = get_db()
    existing = await db.users.find_one({"email": user_data.email})
    if existing:
        raise HTTPException(status_code=409, detail="Email already registered")

    user_doc = {
        "name": user_data.name,
        "email": user_data.email,
        "password": hash_password(user_data.password),
        "phone": user_data.phone,
        "state": user_data.state,
        "dob": user_data.dob,
        "gender": user_data.gender,
        "role": "student",
        "is_active": True,
        "created_at": datetime.utcnow(),
    }
    result = await db.users.insert_one(user_doc)

    token = create_access_token({"sub": str(result.inserted_id), "role": "student"})

    user_out = {
        "id": str(result.inserted_id),
        "name": user_data.name,
        "email": user_data.email,
        "role": "student",
        "phone": user_data.phone,
        "state": user_data.state,
        "created_at": datetime.utcnow().isoformat(),
    }

    return success_response(
        data={"access_token": token, "token_type": "bearer", "user": user_out},
        message="Registration successful",
    )


@router.post("/login", response_model=dict)
async def login(credentials: UserLogin):
    """Authenticate user and return JWT token."""
    db = get_db()
    user = await db.users.find_one({"email": credentials.email})
    if not user or not verify_password(credentials.password, user["password"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    if not user.get("is_active", True):
        raise HTTPException(status_code=403, detail="Account deactivated")

    token = create_access_token({
        "sub": str(user["_id"]),
        "role": user["role"],
    })

    user_out = {
        "id": str(user["_id"]),
        "name": user["name"],
        "email": user["email"],
        "role": user["role"],
        "phone": user.get("phone"),
        "state": user.get("state"),
        "created_at": user["created_at"].isoformat() if user.get("created_at") else None,
    }

    return success_response(
        data={"access_token": token, "token_type": "bearer", "user": user_out},
        message="Login successful",
    )


@router.get("/me", response_model=dict)
async def get_me(current_user=Depends(get_current_user)):
    """Get current authenticated user profile."""
    return success_response(data=serialize_doc(current_user))


@router.put("/me", response_model=dict)
async def update_profile(updates: dict, current_user=Depends(get_current_user)):
    """Update own profile (non-sensitive fields only)."""
    from bson import ObjectId
    db = get_db()
    allowed = {"name", "phone", "state", "dob", "gender"}
    filtered = {k: v for k, v in updates.items() if k in allowed}
    if not filtered:
        raise HTTPException(status_code=400, detail="No valid fields to update")

    await db.users.update_one(
        {"_id": ObjectId(current_user["id"])},
        {"$set": {**filtered, "updated_at": datetime.utcnow()}},
    )
    return success_response(message="Profile updated")
