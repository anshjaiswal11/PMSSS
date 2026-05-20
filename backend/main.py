from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager
from passlib.context import CryptContext
from datetime import datetime
import os

from config import settings, connect_db, close_db
from routers import auth, applications, documents, admin, dashboard

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


async def seed_admin():
    from config import get_db
    db = get_db()
    admin_exists = await db.users.find_one({"role": "admin"})
    if not admin_exists:
        await db.users.insert_one({
            "name": "PMSSS Administrator",
            "email": settings.admin_email,
            "password": pwd_context.hash(settings.admin_password),
            "role": "admin",
            "created_at": datetime.utcnow(),
            "is_active": True,
            "phone": "011-23381093",
            "state": "Delhi",
        })
        print(f"[OK] Admin seeded -> {settings.admin_email} / {settings.admin_password}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    await connect_db()
    await seed_admin()
    # Create upload directories
    for folder in ["photos", "aadhaar", "income_certificates", "marksheets", "bank_passbooks"]:
        os.makedirs(os.path.join(settings.upload_dir, folder), exist_ok=True)
    yield
    # Shutdown
    await close_db()


app = FastAPI(
    title="PMSSS Paperless Scholarship System",
    description=(
        "Prime Minister's Special Scholarship Scheme — Automated Document Verification "
        "& Disbursement Platform using Classical Computer Vision"
    ),
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve uploaded files
os.makedirs(settings.upload_dir, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=settings.upload_dir), name="uploads")

# Include all routers
app.include_router(auth.router,         prefix="/api/auth",         tags=["Authentication"])
app.include_router(applications.router, prefix="/api/applications",  tags=["Applications"])
app.include_router(documents.router,    prefix="/api/documents",     tags=["Documents"])
app.include_router(admin.router,        prefix="/api/admin",         tags=["Admin"])
app.include_router(dashboard.router,    prefix="/api/dashboard",     tags=["Dashboard"])


@app.get("/", tags=["Root"])
async def root():
    return {
        "message": "Welcome to the PMSSS Paperless Scholarship System Backend API",
        "docs_url": "/api/docs",
        "health_check": "/api/health",
        "version": "1.0.0",
    }


@app.get("/api/health", tags=["Health"])
async def health_check():
    return {
        "status": "healthy",
        "service": "PMSSS Scholarship API",
        "version": "1.0.0",
    }
