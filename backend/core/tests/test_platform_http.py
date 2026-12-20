import json
import logging
from unittest import mock

import pytest

from core.logging import JsonFormatter, PiiFilter, scrub_text


@pytest.mark.django_db
class TestHealthAndHeaders:
    def test_healthz(self, client):
        resp = client.get("/healthz")
        assert resp.status_code == 200
        assert json.loads(resp.content)["status"] == "ok"

    def test_readyz_ok(self, client):
        assert client.get("/readyz").status_code == 200

    def test_readyz_reports_database_down(self, client):
        with mock.patch("core.views.connection.cursor", side_effect=Exception("down")):
            resp = client.get("/readyz")
        assert resp.status_code == 503
        assert json.loads(resp.content)["checks"]["database"] == "fail"
        assert resp["Retry-After"] == "30"

    def test_security_headers(self, client):
        resp = client.get("/healthz")
        assert "default-src 'self'" in resp["Content-Security-Policy"]
        assert "frame-ancestors 'none'" in resp["Content-Security-Policy"]
        assert resp["X-Frame-Options"] == "DENY"
        assert resp["X-Content-Type-Options"] == "nosniff"
        assert resp["Referrer-Policy"] == "same-origin"
        assert resp["X-Robots-Tag"].startswith("noindex")
        assert "camera=()" in resp["Permissions-Policy"]

    def test_robots_disallows_everything(self, client):
        assert client.get("/robots.txt").content == b"User-agent: *\nDisallow: /\n"

    def test_request_id_round_trip(self, client):
        resp = client.get("/healthz", HTTP_X_REQUEST_ID="abc123def456")
        assert resp["X-Request-ID"] == "abc123def456"
        bad = client.get("/healthz", HTTP_X_REQUEST_ID="<script>")
        assert bad["X-Request-ID"] != "<script>"


def test_logs_never_contain_personal_data():
    record = logging.makeLogRecord(
        {
            "msg": "login failed for amina@example.com from 9876543210",
            "phone": "9876543210",
            "password": "hunter2hunter2",
            "family_count": 4,
        }
    )
    PiiFilter().filter(record)
    line = JsonFormatter().format(record)
    for secret in ("amina@example.com", "9876543210", "hunter2hunter2"):
        assert secret not in line
    assert '"family_count": 4' in line


def test_scrub_text_keeps_amounts():
    assert scrub_text("Paid 1500000 rupees") == "Paid 1500000 rupees"
