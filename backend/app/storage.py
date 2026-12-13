"""Private file storage for photos and evidence.

STORAGE_BACKEND=local keeps files on disk (UPLOAD_DIR); STORAGE_BACKEND=supabase keeps them in a private
Supabase Storage bucket, reached with the service-role key from the backend only. Files are never public:
staff download them through the API, which checks the role first.
"""
import os
import uuid

import httpx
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


def validate_bytes(data: bytes, ctype: str) -> tuple[bytes, str]:
    """Check type, size and content signature of a file from any source (website upload, WhatsApp)."""
    ctype = (ctype or "").split(";")[0].strip().lower()
    if ctype not in ALLOWED:
        raise HTTPException(400, "Only JPEG, PNG, WebP images or PDF documents are accepted")
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(400, f"File too large (max {settings.max_upload_bytes // (1024 * 1024)} MB)")
    if not any(data.startswith(sig) for sig in _SIGNATURES[ctype]):
        raise HTTPException(400, "The file content does not match its type")
    return data, ctype


def validate_upload(file: UploadFile) -> tuple[bytes, str]:
    return validate_bytes(file.file.read(settings.max_upload_bytes + 1), file.content_type or "")


class LocalStorage:
    def put(self, key: str, data: bytes, ctype: str) -> None:
        os.makedirs(settings.upload_dir, exist_ok=True)
        with open(self._path(key), "wb") as fh:
            fh.write(data)

    def get(self, key: str) -> bytes:
        try:
            with open(self._path(key), "rb") as fh:
                return fh.read()
        except FileNotFoundError:
            raise HTTPException(404, "File not found") from None

    @staticmethod
    def _path(key: str) -> str:
        return os.path.join(settings.upload_dir, os.path.basename(key))


class SupabaseStorage:
    """Supabase Storage REST API. The bucket must exist and be private (see docs/VERCEL_SUPABASE.md)."""

    def __init__(self, transport: httpx.BaseTransport | None = None):
        self.transport = transport

    def _client(self) -> httpx.Client:
        key = settings.supabase_service_key
        headers = {"apikey": key}
        if key.startswith("eyJ"):  # legacy service_role JWT; new sb_secret_ keys go in apikey only
            headers["Authorization"] = f"Bearer {key}"
        return httpx.Client(base_url=f"{settings.supabase_url}/storage/v1", timeout=20, transport=self.transport,
                            headers=headers)

    def _url(self, key: str) -> str:
        return f"/object/{settings.supabase_bucket}/{os.path.basename(key)}"

    def put(self, key: str, data: bytes, ctype: str) -> None:
        with self._client() as c:
            r = c.post(self._url(key), content=data, headers={"Content-Type": ctype, "x-upsert": "false"})
        if r.status_code >= 300:
            raise HTTPException(502, "Could not store the file; please try again")

    def get(self, key: str) -> bytes:
        with self._client() as c:
            r = c.get(self._url(key))
        if r.status_code in (400, 404):
            raise HTTPException(404, "File not found")
        if r.status_code >= 300:
            raise HTTPException(502, "Could not load the file; please try again")
        return r.content


backend = SupabaseStorage() if settings.storage_backend == "supabase" else LocalStorage()


def save_bytes(data: bytes, ctype: str) -> tuple[str, str]:
    data, ctype = validate_bytes(data, ctype)
    key = f"{uuid.uuid4().hex}{ALLOWED[ctype]}"
    backend.put(key, data, ctype)
    return key, ctype


def save_upload(file: UploadFile) -> tuple[str, str]:
    data, ctype = validate_upload(file)
    key = f"{uuid.uuid4().hex}{ALLOWED[ctype]}"
    backend.put(key, data, ctype)
    return key, ctype


def read_file(key: str) -> bytes:
    return backend.get(key)
