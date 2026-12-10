"""Image uploads for creative tests (task M1-19, blueprint 16.1 "secure file upload handling").

The body is the raw image (Content-Type image/png, image/jpeg or image/webp). The declared type must match the
file's own signature bytes, the size is capped, and files are stored under a random name outside the web
root and served back only with their checked type and nosniff.
"""
import hashlib
import os
import re
import uuid
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

from services.api.app import schemas as S

router = APIRouter(tags=["uploads"])
ROOT = Path(__file__).resolve().parents[5]
SIGNATURES = {"image/png": (b"\x89PNG\r\n\x1a\n",), "image/jpeg": (b"\xff\xd8\xff",), "image/webp": (b"RIFF",)}
EXT = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}
ID = re.compile(r"^up-[0-9a-f]{32}$")


def upload_dir() -> Path:
    d = Path(os.environ.get("SES_UPLOAD_DIR") or ("/tmp/uploads" if os.environ.get("VERCEL") else ROOT / "state" / "uploads"))
    d.mkdir(parents=True, exist_ok=True)
    return d


def max_bytes() -> int:
    return int(os.environ.get("SES_MAX_UPLOAD_BYTES", 5_000_000))


def sniff(data: bytes) -> str | None:
    for media, sigs in SIGNATURES.items():
        if any(data.startswith(sig) for sig in sigs):
            if media == "image/webp" and data[8:12] != b"WEBP":
                continue
            return media
    return None


@router.post("/uploads", response_model=S.Upload, status_code=201)
async def upload(request: Request):
    from .deps import org_settings
    if not org_settings().allow_uploads:
        raise HTTPException(403, "Your organisation does not allow uploads (organisation settings)")
    declared = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if declared not in SIGNATURES:
        raise HTTPException(415, f"Upload an image as image/png, image/jpeg or image/webp (got '{declared or 'none'}')")
    length = request.headers.get("content-length")
    if length and length.isdigit() and int(length) > max_bytes():
        raise HTTPException(413, f"Image larger than {max_bytes()} bytes")
    data = b""
    async for chunk in request.stream():
        data += chunk
        if len(data) > max_bytes():
            raise HTTPException(413, f"Image larger than {max_bytes()} bytes")
    if not data:
        raise HTTPException(422, "Empty upload")
    actual = sniff(data)
    if actual != declared:
        raise HTTPException(415, f"File content is {actual or 'not a supported image'}, not {declared}")
    uid = f"up-{uuid.uuid4().hex}"
    (upload_dir() / f"{uid}{EXT[actual]}").write_bytes(data)
    return S.Upload(id=uid, media_type=actual, bytes=len(data), sha256=hashlib.sha256(data).hexdigest())


@router.get("/uploads/{upload_id}", response_class=FileResponse, responses={200: {"content": {"image/png": {}, "image/jpeg": {}, "image/webp": {}}}})
def get_upload(upload_id: str):
    if not ID.match(upload_id):  # ids are generated; nothing else can reach the filesystem
        raise HTTPException(404, "Upload not found")
    for media, ext in EXT.items():
        p = upload_dir() / f"{upload_id}{ext}"
        if p.exists():
            return FileResponse(p, media_type=media, headers={"X-Content-Type-Options": "nosniff",
                                                              "Content-Disposition": "inline"})
    raise HTTPException(404, "Upload not found")
