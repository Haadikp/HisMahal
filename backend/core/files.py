"""Secure file storage.

Uploads are checked by size, extension AND real content (magic bytes), images are re-encoded
to strip metadata and hidden payloads, PDFs with active content are refused, and files are
stored outside the web root under random names. Downloads are always permission-checked by
the calling module and then served through nginx (X-Accel-Redirect) or Django in development.
"""

import hashlib
import io
import os
import re
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path

from django.conf import settings
from django.core.files.uploadedfile import UploadedFile
from django.http import FileResponse, HttpResponse
from django.utils import timezone
from django.utils.module_loading import import_string
from PIL import Image, UnidentifiedImageError

from core.errors import PayloadTooLarge, ValidationFailed
from core.models import StoredFile


@dataclass(frozen=True)
class FileKind:
    name: str
    extensions: tuple[str, ...]
    content_type: str


PDF = FileKind("pdf", (".pdf",), "application/pdf")
JPEG = FileKind("jpeg", (".jpg", ".jpeg"), "image/jpeg")
PNG = FileKind("png", (".png",), "image/png")
WEBP = FileKind("webp", (".webp",), "image/webp")
DEFAULT_KINDS = (PDF, JPEG, PNG, WEBP)

PDF_ACTIVE_CONTENT = (b"/JavaScript", b"/JS", b"/Launch", b"/EmbeddedFile", b"/OpenAction")
SAFE_NAME_RE = re.compile(r"[^\w.\- ()]+", re.UNICODE)
FIELD = "file"


def detect_kind(head: bytes) -> FileKind | None:
    if head.startswith(b"%PDF-"):
        return PDF
    if head.startswith(b"\xff\xd8\xff"):
        return JPEG
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return PNG
    if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return WEBP
    return None


def safe_display_name(name: str) -> str:
    base = os.path.basename(name.replace("\\", "/")).strip() or "file"
    base = SAFE_NAME_RE.sub("_", base)
    return base[:150]


def _reject(message: str) -> ValidationFailed:
    return ValidationFailed(message, fields={FIELD: [message]})


def _clean_image(data: bytes, kind: FileKind) -> bytes:
    Image.MAX_IMAGE_PIXELS = settings.FILE_MAX_IMAGE_PIXELS
    try:
        with Image.open(io.BytesIO(data)) as probe:
            probe.verify()
        with Image.open(io.BytesIO(data)) as opened:
            opened.load()
            img: Image.Image = opened
            if img.width * img.height > settings.FILE_MAX_IMAGE_PIXELS:
                raise _reject("The image dimensions are too large.")
            out = io.BytesIO()
            fmt = {"jpeg": "JPEG", "png": "PNG", "webp": "WEBP"}[kind.name]
            if fmt == "JPEG" and img.mode not in ("RGB", "L"):
                img = img.convert("RGB")
            # Saving without the original info drops EXIF/GPS metadata and trailing payloads.
            if fmt == "PNG":
                img.save(out, format=fmt)
            else:
                img.save(out, format=fmt, quality=88)
            return out.getvalue()
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise _reject("The image file is damaged or not a real image.") from exc


def validate_upload(upload: UploadedFile, kinds=DEFAULT_KINDS) -> tuple[FileKind, bytes]:
    max_bytes = settings.FILE_MAX_BYTES
    if upload.size is None or upload.size == 0:
        raise _reject("The file is empty.")
    if upload.size > max_bytes:
        raise PayloadTooLarge(
            f"Files can be at most {max_bytes // (1024 * 1024)} MB.",
            fields={FIELD: [f"Files can be at most {max_bytes // (1024 * 1024)} MB."]},
        )
    data = upload.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise PayloadTooLarge(fields={FIELD: ["The file is too large."]})
    allowed = ", ".join(k.name.upper() for k in kinds)
    kind = detect_kind(data[:16])
    ext = Path(upload.name or "").suffix.lower()
    if kind is None or kind not in kinds or ext not in kind.extensions:
        raise _reject(
            f"Only {allowed} files are allowed, and the extension must match the content."
        )
    if kind is PDF:
        if any(marker in data for marker in PDF_ACTIVE_CONTENT):
            raise _reject("PDFs with scripts, attachments or auto-actions are not allowed.")
    else:
        data = _clean_image(data, kind)
    return kind, data


def _scan(path: Path) -> None:
    hook = settings.FILE_SCAN_HOOK
    if hook and not import_string(hook)(path):
        path.unlink(missing_ok=True)
        raise _reject("The file failed the malware scan.")


def store_upload(upload: UploadedFile, *, user=None, kinds=DEFAULT_KINDS) -> StoredFile:
    kind, data = validate_upload(upload, kinds)
    root: Path = settings.FILE_STORAGE_ROOT
    now = timezone.now()
    rel = Path(f"{now:%Y}/{now:%m}/{uuid.uuid4().hex}{kind.extensions[0]}")
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o750)
    # Write to a temp file and rename, so an interrupted upload never leaves a partial file.
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=".upload-")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.chmod(tmp, 0o640)
        os.replace(tmp, target)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    _scan(target)
    return StoredFile.objects.create(
        original_name=safe_display_name(upload.name or "file"),
        content_type=kind.content_type,
        size=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        storage_path=str(rel),
        uploaded_by=user if getattr(user, "is_authenticated", False) else None,
    )


def store_generated(
    data: bytes, *, name: str, content_type: str, extension: str, user=None
) -> StoredFile:
    """Store a file the server made itself (for example a report export). Not for uploads:
    those must go through store_upload and its checks."""
    root: Path = settings.FILE_STORAGE_ROOT
    now = timezone.now()
    rel = Path(f"generated/{now:%Y}/{now:%m}/{uuid.uuid4().hex}{extension}")
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o750)
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=".gen-")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.chmod(tmp, 0o640)
        os.replace(tmp, target)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return StoredFile.objects.create(
        original_name=safe_display_name(name),
        content_type=content_type,
        size=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        storage_path=str(rel),
        uploaded_by=user if getattr(user, "is_authenticated", False) else None,
    )


def absolute_path(stored: StoredFile) -> Path:
    root = Path(settings.FILE_STORAGE_ROOT).resolve()
    path = (root / stored.storage_path).resolve()
    if root not in path.parents:
        raise ValueError("Stored path escapes the storage root.")
    return path


def serve(stored: StoredFile) -> HttpResponse | FileResponse:
    """Serve a file the caller has ALREADY authorised. Always as a download, never inline."""
    disposition = f'attachment; filename="{stored.original_name}"'
    response: HttpResponse | FileResponse
    if settings.FILE_SERVE_WITH_X_ACCEL:
        response = HttpResponse(content_type=stored.content_type)
        response["X-Accel-Redirect"] = settings.FILE_X_ACCEL_PREFIX + stored.storage_path
    else:
        response = FileResponse(absolute_path(stored).open("rb"), content_type=stored.content_type)
    response["Content-Disposition"] = disposition
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-store"
    return response
