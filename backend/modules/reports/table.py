"""One table model for every report, rendered as JSON (screen), CSV, Excel or PDF."""

import io
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

from django.http import HttpResponse
from django.utils import timezone

from core.csvexport import csv_bytes, csv_response
from core.money import format_inr
from core.pdf import pdf_response, render_pdf

MAX_PDF_ROWS = 5000
# Larger CSV and Excel downloads are built in the background (FR-10.4).
MAX_SYNC_ROWS = 5000
# The screen shows at most this many rows; the download has them all.
MAX_SCREEN_ROWS = 1000
XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@dataclass
class Column:
    key: str
    label: str
    type: str = "text"  # text | money | date | int


@dataclass
class Table:
    title: str
    columns: list[Column]
    rows: list[dict[str, Any]]
    subtitle: str = ""
    totals: dict[str, Any] | None = None
    notes: list[str] = field(default_factory=list)
    filename: str = "report"
    # Rows that are headings or subtotals (bold in PDF/Excel), by index.
    strong_rows: set[int] = field(default_factory=set)

    def as_json(self) -> dict:
        shown = self.rows[:MAX_SCREEN_ROWS]
        notes = list(self.notes)
        if len(self.rows) > MAX_SCREEN_ROWS:
            notes.append(
                f"Showing the first {MAX_SCREEN_ROWS} of {len(self.rows)} rows. "
                "Download the report to see all of them."
            )
        return {
            "title": self.title,
            "subtitle": self.subtitle,
            "columns": [{"key": c.key, "label": c.label, "type": c.type} for c in self.columns],
            "rows": [{k: _json(v) for k, v in r.items()} for r in shown],
            "row_count": len(self.rows),
            "totals": {k: _json(v) for k, v in self.totals.items()} if self.totals else None,
            "notes": notes,
            "strong_rows": sorted(i for i in self.strong_rows if i < MAX_SCREEN_ROWS),
        }


def _json(v: Any) -> Any:
    if isinstance(v, Decimal):
        return str(v.quantize(Decimal("0.01")))
    if isinstance(v, date):
        return v.isoformat()
    return v


def _display(v: Any, col: Column) -> str:
    if v is None or v == "":
        return ""
    if col.type == "money":
        return format_inr(v)
    if col.type == "date" and isinstance(v, date):
        return f"{v:%d-%m-%Y}"
    return str(v)


def _csv_rows(t: Table):
    rows = [[_display(r.get(c.key), c) for c in t.columns] for r in t.rows]
    if t.totals:
        rows.append([_display(t.totals.get(c.key), c) for c in t.columns])
    return rows


def to_csv(t: Table):
    return csv_response(f"{t.filename}.csv", [c.label for c in t.columns], _csv_rows(t))


def csv_file(t: Table) -> bytes:
    return csv_bytes([c.label for c in t.columns], _csv_rows(t))


def to_xlsx(t: Table) -> HttpResponse:
    resp = HttpResponse(xlsx_file(t), content_type=XLSX_TYPE)
    resp["Content-Disposition"] = f'attachment; filename="{t.filename}.xlsx"'
    resp["Cache-Control"] = "private, no-store"
    return resp


def xlsx_file(t: Table) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font

    wb = Workbook()
    ws = wb.create_sheet(t.title[:31], 0)
    del wb[wb.sheetnames[1]]
    ws.append([t.title])
    ws["A1"].font = Font(bold=True, size=13)
    if t.subtitle:
        ws.append([t.subtitle])
    ws.append([])
    ws.append([c.label for c in t.columns])
    header_row = ws.max_row
    for cell in ws[header_row]:
        cell.font = Font(bold=True)

    def put(r: dict, bold: bool) -> None:
        values: list[Any] = []
        for c in t.columns:
            v = r.get(c.key)
            if c.type == "money" and v not in (None, ""):
                values.append(float(Decimal(v)))
            elif isinstance(v, str) and v.startswith(("=", "+", "-", "@")):
                values.append("'" + v)  # never let text become a formula
            else:
                values.append(v)
        ws.append(values)
        for i, c in enumerate(t.columns, start=1):
            cell = ws.cell(row=ws.max_row, column=i)
            if c.type == "money":
                cell.number_format = "#,##,##0.00"
            elif c.type == "date":
                cell.number_format = "DD-MM-YYYY"
            if bold:
                cell.font = Font(bold=True)

    for i, r in enumerate(t.rows):
        put(r, i in t.strong_rows)
    if t.totals:
        put(t.totals, True)
    for note in t.notes:
        ws.append([note])
    for i, c in enumerate(t.columns, start=1):
        ws.column_dimensions[ws.cell(row=header_row, column=i).column_letter].width = (
            16 if c.type in ("money", "date") else 28
        )
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def to_pdf(t: Table, *, mahal, user) -> HttpResponse:
    from core.errors import PayloadTooLarge

    if len(t.rows) > MAX_PDF_ROWS:
        raise PayloadTooLarge(
            f"This report has {len(t.rows)} rows, too many for a PDF. "
            "Narrow the filters or download Excel or CSV."
        )
    now = timezone.localtime()
    rows = [
        {
            "cells": [(_display(r.get(c.key), c), c.type) for c in t.columns],
            "strong": i in t.strong_rows,
        }
        for i, r in enumerate(t.rows)
    ]
    totals = [(_display(t.totals.get(c.key), c), c.type) for c in t.columns] if t.totals else None
    data = render_pdf(
        "pdf/table.html",
        {
            "t": t,
            "rows": rows,
            "totals": totals,
            "mahal": mahal,
            "landscape": len(t.columns) > 6,
            "printed_note": f"Printed {now:%d-%m-%Y %H:%M} by {user.get_username()}",
        },
    )
    return pdf_response(f"{t.filename}.pdf", data, inline=False)
