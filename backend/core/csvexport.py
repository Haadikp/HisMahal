"""CSV downloads that are safe to open in Excel or LibreOffice.

A cell starting with = + - @ (or a tab / carriage return) can run as a formula when the file is
opened, so such cells are prefixed with an apostrophe (OWASP "CSV injection")."""

import csv
import io
from collections.abc import Iterable, Sequence
from typing import Any

from django.http import StreamingHttpResponse

DANGEROUS = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(value: Any) -> str:
    if value is None:
        return ""
    text = str(value)
    if text.startswith(DANGEROUS):
        return "'" + text
    return text


def _rows(header: Sequence[str], rows: Iterable[Sequence[Any]]):
    buf = io.StringIO()
    writer = csv.writer(buf)
    buf.write("\ufeff")  # BOM so Excel reads Malayalam text as UTF-8
    writer.writerow([safe_cell(h) for h in header])
    yield buf.getvalue()
    for row in rows:
        buf.seek(0)
        buf.truncate()
        writer.writerow([safe_cell(v) for v in row])
        yield buf.getvalue()


def csv_response(filename: str, header: Sequence[str], rows: Iterable[Sequence[Any]]):
    resp = StreamingHttpResponse(_rows(header, rows), content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="{filename}"'
    resp["Cache-Control"] = "no-store"
    return resp


def csv_bytes(header: Sequence[str], rows: Iterable[Sequence[Any]]) -> bytes:
    return "".join(_rows(header, rows)).encode("utf-8")
