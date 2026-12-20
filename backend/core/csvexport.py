"""CSV downloads that are safe to open in Excel or LibreOffice.

A cell starting with = + - @ (or a tab / carriage return) can run as a formula when the file is
opened, so such cells are prefixed with an apostrophe (OWASP "CSV injection")."""

import csv
import io
from collections.abc import Iterable, Sequence
from typing import Any

from django.http import HttpResponse, StreamingHttpResponse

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


XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def xlsx_bytes(header: Sequence[str], rows: Iterable[Sequence[Any]], *, title: str = "") -> bytes:
    """The same rows as an Excel file. Text that could run as a formula gets the same
    apostrophe prefix as in CSV; numbers stay numbers."""
    from openpyxl import Workbook
    from openpyxl.styles import Font

    wb = Workbook(write_only=False)
    ws = wb.active
    ws.title = (title or "Export")[:31]
    ws.append([safe_cell(h) for h in header])
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for row in rows:
        ws.append([v if isinstance(v, int | float) else safe_cell(v) for v in row])
    ws.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def xlsx_response(
    filename: str, header: Sequence[str], rows: Iterable[Sequence[Any]], *, title: str = ""
) -> HttpResponse:
    resp = HttpResponse(xlsx_bytes(header, rows, title=title), content_type=XLSX_TYPE)
    resp["Content-Disposition"] = f'attachment; filename="{filename}"'
    resp["Cache-Control"] = "no-store"
    return resp


def pick_columns(columns: Sequence[tuple[str, str]], wanted: str | None) -> list[tuple[int, str]]:
    """FR-0.2 column chooser for exports: `wanted` is a comma-separated list of column keys
    (unknown keys are ignored). Returns (index, label) pairs in the order of `columns`."""
    keys = {k.strip() for k in (wanted or "").split(",") if k.strip()}
    chosen = [(i, label) for i, (key, label) in enumerate(columns) if not keys or key in keys]
    return chosen or [(i, label) for i, (_, label) in enumerate(columns)]


def export_response(
    fmt: str,
    stem: str,
    columns: Sequence[tuple[str, str]],
    rows: Iterable[Sequence[Any]],
    *,
    wanted: str | None = None,
    title: str = "",
):
    """CSV or Excel download of `rows`, keeping only the chosen columns."""
    chosen = pick_columns(columns, wanted)
    header = [label for _, label in chosen]
    picked = ([row[i] for i, _ in chosen] for row in rows)
    if fmt == "xlsx":
        return xlsx_response(f"{stem}.xlsx", header, picked, title=title)
    return csv_response(f"{stem}.csv", header, picked)
