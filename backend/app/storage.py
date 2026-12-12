"""Private file storage for photos and evidence. Local disk for the pilot; swap for object storage."""
import os
import uuid

from fastapi import HTTPException, UploadFile

from .config import settings

ALLOWED = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "application/pdf": ".pdf",
}
# Magic bytes: do not trust the declared content type alone.
_SIGNATURES = {
    "image/jpeg": [b"\xff\xd8\xff"],
    "image/png": [b"\x89PNG\r\n\x1a\n"],
    "image/webp": [b"RIFF"],
    "application/pdf": [b"%PDF"],
}


def save_upload(file: UploadFile) -> tuple[str, str]:
    ctype = file.content_type or ""
    if ctype not in ALLOWED:
        raise HTTPException(400, "Only JPEG, PNG, WebP images or PDF documents are accepted")
    data = file.file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(400, f"File too large (max {settings.max_upload_bytes // (1024 * 1024)} MB)")
    if not any(data.startswith(sig) for sig in _SIGNATURES[ctype]):
        raise HTTPException(400, "The file content does not match its type")
    os.makedirs(settings.upload_dir, exist_ok=True)
    key = f"{uuid.uuid4().hex}{ALLOWED[ctype]}"
    with open(os.path.join(settings.upload_dir, key), "wb") as fh:
        fh.write(data)
    return key, ctype


def path_for(key: str) -> str:
    safe = os.path.basename(key)
    return os.path.join(settings.upload_dir, safe)
