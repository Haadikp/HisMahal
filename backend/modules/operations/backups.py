"""App side of backups (FR-14.2). The backup container does the work (deploy/backup); the app
only reads its status files and drops a request file for an on-demand run. The app never holds
the database superuser password or any decryption key, and cannot delete backups."""

import json
import re
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from django.conf import settings
from django.utils import timezone

from core.errors import Conflict, ServiceUnavailable

NAME_RE = re.compile(r"^mahal-\d{8}-\d{6}\.(db|files)\.age$")
TIERS = ("daily", "weekly", "monthly")


def _dir(setting: str) -> Path | None:
    value = getattr(settings, setting, "")
    return Path(value) if value else None


def _read_json(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _parse_time(value) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value))
    except ValueError:
        return None


def status() -> dict:
    root = _dir("BACKUP_DIR")
    requests = _dir("BACKUP_REQUEST_DIR")
    if root is None:
        return {
            "configured": False,
            "last": None,
            "last_ok": None,
            "files": [],
            "pending": 0,
            "stale": False,
        }
    files = []
    for tier in TIERS:
        folder = root / tier
        if not folder.is_dir():
            continue
        for f in folder.iterdir():
            if NAME_RE.match(f.name):
                stat = f.stat()
                files.append(
                    {
                        "tier": tier,
                        "name": f.name,
                        "size": stat.st_size,
                        "modified_at": datetime.fromtimestamp(stat.st_mtime, tz=UTC),
                    }
                )
    files.sort(key=lambda x: (x["modified_at"], x["name"]), reverse=True)
    pending = len(list(requests.glob("*.req"))) if requests and requests.is_dir() else 0
    return {
        "configured": True,
        "last": _read_json(root / "status" / "last.json"),
        "last_ok": _read_json(root / "status" / "last-ok.json"),
        "files": files,
        "pending": pending,
        "stale": is_stale(),
    }


def last_ok_at() -> datetime | None:
    root = _dir("BACKUP_DIR")
    if root is None:
        return None
    data = _read_json(root / "status" / "last-ok.json") or {}
    return _parse_time(data.get("finished_at"))


def is_stale(now: datetime | None = None, hours: int = 26) -> bool:
    """True when backups are configured and the last good one is older than `hours`."""
    if _dir("BACKUP_DIR") is None:
        return False
    last = last_ok_at()
    return last is None or (now or timezone.now()) - last > timedelta(hours=hours)


def request_backup() -> str:
    folder = _dir("BACKUP_REQUEST_DIR")
    if folder is None or not folder.is_dir():
        raise ServiceUnavailable("Backups are not set up on this server.")
    if any(folder.glob("*.req")):
        raise Conflict("A backup is already waiting to run.", code="backup_pending")
    request_id = uuid.uuid4().hex[:16]
    (folder / f"{request_id}.req").write_text(timezone.now().isoformat(), encoding="utf-8")
    return request_id
