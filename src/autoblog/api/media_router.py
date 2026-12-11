"""FastAPI router for user-uploaded images and local media listing."""

from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, File, HTTPException, UploadFile

from autoblog.config.logging import get_logger

logger = get_logger(__name__)

UPLOAD_DIR = Path("media/uploads")
ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB

router = APIRouter(prefix="/api/v1/media", tags=["Media"])


@router.post("/upload")
async def upload_image(file: UploadFile = File(...)) -> dict:
    """Upload a user-owned image for placement in the newspaper layout editor."""
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported image type '{ext}'. Allowed: {sorted(ALLOWED_EXTENSIONS)}",
        )

    content = await file.read()
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail="File exceeds 10 MB limit.")

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    file_id = str(uuid4())
    stored_name = f"{file_id}{ext}"
    dest = UPLOAD_DIR / stored_name
    dest.write_bytes(content)

    logger.info("Uploaded user image %s (%d bytes)", stored_name, len(content))
    return {
        "id": file_id,
        "filename": file.filename,
        "url": f"/media/uploads/{stored_name}",
        "size_bytes": len(content),
    }


@router.get("/uploads")
async def list_uploaded_images() -> list[dict]:
    """List user-uploaded images available for the layout toolbar."""
    if not UPLOAD_DIR.exists():
        return []
    items = []
    for path in sorted(UPLOAD_DIR.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if path.is_file() and path.suffix.lower() in ALLOWED_EXTENSIONS:
            items.append(
                {
                    "id": path.stem,
                    "filename": path.name,
                    "url": f"/media/uploads/{path.name}",
                    "size_bytes": path.stat().st_size,
                }
            )
    return items
