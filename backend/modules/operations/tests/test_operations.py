"""M14: audit log viewer, backup status and requests, outbox delivery, retention."""

import json
from datetime import timedelta

import pytest
from django.contrib.sessions.models import Session
from django.core import mail
from django.test import Client
from django.utils import timezone

from core import audit
from core.models import AuditEvent, NotificationOutbox
from modules.identity.models import Role
from modules.operations import notify, services, tasks

pytestmark = pytest.mark.django_db

_counter = iter(range(10**6))


def call(client: Client, method: str, url: str):
    kwargs: dict = {"content_type": "application/json"}
    if method == "post":
        kwargs["HTTP_IDEMPOTENCY_KEY"] = f"m14-key-{next(_counter):08d}"
    resp = getattr(client, method)(f"/api/v1{url}", **kwargs)
    if not resp.streaming and resp.content and "json" in resp.get("Content-Type", ""):
        return resp, json.loads(resp.content)
    return resp, None


@pytest.fixture
def admin(admin_user_obj):
    admin_user_obj.email = "root@example.org"
    admin_user_obj.save()
    c = Client()
    c.force_login(admin_user_obj)
    return c


def _client(django_user_model, username, role_code):
    user = django_user_model.objects.create_user(username=username, password="x" * 14)
    user.role = Role.objects.get(code=role_code)
    user.save()
    c = Client()
    c.force_login(user)
    return c


@pytest.fixture
def mahal_admin(django_user_model):
    return _client(django_user_model, "madmin14", "mahal_admin")


@pytest.fixture
def treasurer(django_user_model):
    return _client(django_user_model, "treas14", "treasurer")


@pytest.fixture
def events(admin_user_obj):
    audit.record("create", table="families", record_id="f1", new={"house_name": "(changed)"})
    audit.record("update", table="vouchers", record_id="v1", note="amount corrected")
    old = audit.record("login", table="users", record_id="u1", actor_id=admin_user_obj.pk)
    return old


class TestAuditLog:
    def test_list_and_filter(self, mahal_admin, events):
        resp, body = call(mahal_admin, "get", "/audit-events")
        assert resp.status_code == 200
        assert body["total"] >= 3
        _resp, body = call(mahal_admin, "get", "/audit-events?table=vouchers")
        assert [e["record_id"] for e in body["items"]] == ["v1"]
        assert body["items"][0]["note"] == "amount corrected"
        _resp, body = call(mahal_admin, "get", "/audit-events?user=root1")
        assert {e["action"] for e in body["items"]} == {"login"}
        _resp, body = call(mahal_admin, "get", "/audit-events?q=corrected")
        assert body["total"] == 1
        today = timezone.localdate().isoformat()
        _resp, body = call(mahal_admin, "get", f"/audit-events?date_from={today}&date_to={today}")
        assert body["total"] >= 3

    def test_tables(self, mahal_admin, events):
        _resp, body = call(mahal_admin, "get", "/audit-events/tables")
        assert {"families", "vouchers", "users"} <= set(body)

    def test_treasurer_cannot_view(self, treasurer, events):
        resp, _ = call(treasurer, "get", "/audit-events")
        assert resp.status_code == 403

    def test_export_needs_export_right_and_is_audited(self, admin, mahal_admin, events):
        resp, _ = call(mahal_admin, "get", "/audit-events/export.csv")
        assert resp.status_code == 403  # Mahal Admin has view only
        resp, _ = call(admin, "get", "/audit-events/export.csv?table=vouchers")
        assert resp.status_code == 200
        text = b"".join(resp.streaming_content).decode("utf-8-sig")
        assert "amount corrected" in text
        assert AuditEvent.objects.filter(action="export", table="audit_events").exists()

    def test_no_way_to_change_the_log(self, admin, events):
        resp = admin.delete(f"/api/v1/audit-events/{events.pk}")
        assert resp.status_code in (404, 405)


@pytest.fixture
def backup_dirs(tmp_path, settings):
    root = tmp_path / "backups"
    req = tmp_path / "requests"
    for d in ("daily", "weekly", "monthly", "status"):
        (root / d).mkdir(parents=True)
    req.mkdir()
    settings.BACKUP_DIR = str(root)
    settings.BACKUP_REQUEST_DIR = str(req)
    return root, req


def _status(root, name, finished):
    (root / "status" / name).write_text(
        json.dumps({"status": "ok", "finished_at": finished.isoformat(), "message": "done"})
    )


class TestBackups:
    def test_not_configured(self, admin, settings):
        settings.BACKUP_DIR = ""
        _resp, body = call(admin, "get", "/backups")
        assert body["configured"] is False
        resp, body = call(admin, "post", "/backups")
        assert resp.status_code == 503

    def test_status_lists_backups(self, admin, backup_dirs):
        root, _ = backup_dirs
        (root / "daily" / "mahal-20261218-013000.db.age").write_bytes(b"x" * 2048)
        (root / "daily" / "mahal-20261218-013000.files.age").write_bytes(b"y" * 10)
        (root / "daily" / "notes.txt").write_text("ignored")
        _status(root, "last.json", timezone.now())
        _status(root, "last-ok.json", timezone.now())
        resp, body = call(admin, "get", "/backups")
        assert resp.status_code == 200
        assert body["configured"] is True
        assert {f["name"] for f in body["files"]} == {
            "mahal-20261218-013000.db.age",
            "mahal-20261218-013000.files.age",
        }
        assert body["last_ok"]["status"] == "ok"
        assert body["stale"] is False

    def test_request_backup_super_admin_only(self, admin, mahal_admin, backup_dirs):
        _root, req = backup_dirs
        resp, _ = call(mahal_admin, "post", "/backups")
        assert resp.status_code == 403
        resp, body = call(admin, "post", "/backups")
        assert resp.status_code == 202
        assert (req / f"{body['request_id']}.req").exists()
        assert AuditEvent.objects.filter(table="backups", action="other").exists()
        resp, body = call(admin, "post", "/backups")
        assert resp.status_code == 409
        _resp, body = call(admin, "get", "/backups")
        assert body["pending"] == 1

    def test_backup_menu_hidden_from_mahal_admin(self, mahal_admin, backup_dirs):
        resp, _ = call(mahal_admin, "get", "/backups")
        assert resp.status_code == 403

    def test_stale_backup_emails_super_admins_once_a_day(self, admin, backup_dirs):
        root, _ = backup_dirs
        _status(root, "last-ok.json", timezone.now() - timedelta(hours=30))
        assert tasks.check_backups() is True
        assert tasks.check_backups() is True
        msgs = NotificationOutbox.objects.filter(template="backup_stale")
        assert msgs.count() == 1
        assert notify.deliver_due() == 1
        assert mail.outbox[-1].subject == "Mahal Manager: backup overdue"
        assert mail.outbox[-1].to == ["root@example.org"]

    def test_fresh_backup_is_quiet(self, admin, backup_dirs):
        root, _ = backup_dirs
        _status(root, "last-ok.json", timezone.now() - timedelta(hours=2))
        assert tasks.check_backups() is False


class FailingProvider:
    def send(self, message):
        raise ConnectionError("provider down")


class TestOutbox:
    def test_enqueue_is_idempotent(self):
        a = notify.enqueue("sms", "+919847012345", "backup_stale", {}, key="k-1")
        b = notify.enqueue("sms", "+919847012345", "backup_stale", {}, key="k-1")
        assert a.pk == b.pk

    def test_sms_without_provider_is_logged_not_sent(self, caplog):
        notify.enqueue("sms", "+919847012345", "backup_stale", {}, key="k-2")
        assert notify.deliver_due() == 1
        assert "9847012345" not in caplog.text

    def test_failures_back_off_then_stop(self, settings):
        settings.NOTIFY_PROVIDERS = {"sms": f"{__name__}.FailingProvider"}
        msg = notify.enqueue("sms", "+919847012345", "backup_stale", {}, key="k-3")
        for _ in range(notify.MAX_ATTEMPTS):
            NotificationOutbox.objects.filter(pk=msg.pk).update(next_attempt_at=timezone.now())
            notify.deliver_due()
        msg.refresh_from_db()
        assert msg.status == "failed"
        assert msg.attempts == notify.MAX_ATTEMPTS
        assert msg.last_error == "ConnectionError"


class TestRetention:
    def test_sweep(self, admin_user_obj):
        Session.objects.create(
            session_key="old", session_data="x", expire_date=timezone.now() - timedelta(days=1)
        )
        old = notify.enqueue("email", "a@example.org", "backup_stale", {}, key="r-1")
        NotificationOutbox.objects.filter(pk=old.pk).update(
            status="sent", created_at=timezone.now() - timedelta(days=100)
        )
        notify.enqueue("email", "a@example.org", "backup_stale", {}, key="r-2")
        result = services.retention_sweep()
        assert result["sessions"] >= 1
        assert result["outbox"] == 1
        assert NotificationOutbox.objects.filter(dedupe_key="r-2").exists()
        assert not Session.objects.filter(session_key="old").exists()


def test_public_mahal_contact_needs_no_login(db):
    resp = Client().get("/api/v1/public/mahal")
    assert resp.status_code == 200
    assert set(json.loads(resp.content)) == {
        "name",
        "name_ml",
        "address",
        "pin_code",
        "phone",
        "email",
    }


def test_old_report_downloads_are_removed(admin_user_obj, settings, tmp_path):
    from core import files
    from modules.reports.models import ReportJob

    settings.FILE_STORAGE_ROOT = tmp_path
    stored = files.store_generated(
        b"a,b\n", name="x.csv", content_type="text/csv", extension=".csv"
    )
    path = files.absolute_path(stored)
    job = ReportJob.objects.create(
        user=admin_user_obj, name="member-list", format="csv", file=stored
    )
    ReportJob.objects.filter(pk=job.pk).update(created_at=timezone.now() - timedelta(days=8))
    fresh = ReportJob.objects.create(user=admin_user_obj, name="member-list", format="csv")
    assert services.retention_sweep()["report_jobs"] == 1
    assert not path.exists()
    assert list(ReportJob.objects.values_list("pk", flat=True)) == [fresh.pk]
