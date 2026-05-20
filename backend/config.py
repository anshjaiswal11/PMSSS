from motor.motor_asyncio import AsyncIOMotorClient
from pydantic_settings import BaseSettings
from dotenv import load_dotenv
import os

load_dotenv()


class Settings(BaseSettings):
    mongodb_url: str = "mongodb://localhost:27017"
    db_name: str = "pmsss_db"
    secret_key: str = "change-this-in-production-super-secret-key-123456"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 1440
    upload_dir: str = "uploads"
    max_file_size_mb: int = 10
    tesseract_cmd: str = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
    admin_email: str = "admin@pmsss.gov.in"
    admin_password: str = "Admin@1234"
    send_emails: bool = False

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()

client: AsyncIOMotorClient = None
db = None


async def connect_db():
    global client, db
    client = AsyncIOMotorClient(settings.mongodb_url)
    db = client[settings.db_name]
    # Create indexes for performance
    await db.users.create_index("email", unique=True)
    await db.applications.create_index("student_id")
    await db.applications.create_index("status")
    await db.documents.create_index("application_id")
    await db.verifications.create_index("document_id")
    await db.disbursements.create_index("application_id")
    await db.audit_logs.create_index([("timestamp", -1)])
    print(f"[OK] Connected to MongoDB: {settings.db_name}")


def get_db():
    """Return the current database reference. Use this instead of importing db directly."""
    return db


async def close_db():
    global client
    if client:
        client.close()
        print("[--] MongoDB connection closed")
