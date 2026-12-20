"""HTML to PDF with WeasyPrint (Pango/HarfBuzz shaping, so Malayalam renders correctly when a
Malayalam font such as Noto Sans Malayalam is installed; the Docker image installs it).

Templates are rendered by Django with auto-escaping, and WeasyPrint is not allowed to fetch
anything over the network: only `data:` URLs and files under the static root load."""

import logging

from django.http import HttpResponse
from django.template.loader import render_to_string

# fontTools logs every font subset at INFO; keep the logs for things that matter.
logging.getLogger("fontTools").setLevel(logging.WARNING)


def _no_network_fetcher(url: str, *args, **kwargs):
    from weasyprint import default_url_fetcher

    if url.startswith("data:"):
        return default_url_fetcher(url, *args, **kwargs)
    raise ValueError(f"Blocked resource in PDF: {url[:40]}")


def render_pdf(template: str, context: dict) -> bytes:
    from weasyprint import HTML

    html = render_to_string(template, context)
    return HTML(string=html, url_fetcher=_no_network_fetcher).write_pdf()


def pdf_response(filename: str, data: bytes, *, inline: bool = True) -> HttpResponse:
    resp = HttpResponse(data, content_type="application/pdf")
    kind = "inline" if inline else "attachment"
    resp["Content-Disposition"] = f'{kind}; filename="{filename}"'
    resp["Cache-Control"] = "private, no-store"
    resp["X-Content-Type-Options"] = "nosniff"
    return resp
