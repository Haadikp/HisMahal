import pytest
from django.db import DatabaseError, transaction

from core import audit
from core.context import RequestContext, reset_context, set_context
from core.models import AuditEvent


@pytest.mark.django_db
class TestAudit:
    def test_record_masks_sensitive_fields_and_uses_context(self, user):
        token = set_context(RequestContext(request_id="req-1234", user_id=user.pk, ip="10.0.0.5"))
        try:
            event = audit.record(
                "update",
                table="users",
                record_id=7,
                old={"password": "old-secret", "name": "A"},
                new={"password": "new-secret", "name": "B", "account_no": "1234567890"},
            )
        finally:
            reset_context(token)
        assert event.old_values == {"password": "***", "name": "A"}
        assert event.new_values is not None
        assert event.new_values["account_no"] == "***"
        assert event.actor_id == user.pk
        assert event.ip == "10.0.0.5"
        assert event.request_id == "req-1234"

    def test_audit_log_is_append_only_in_database(self, user):
        event = audit.record("create", table="t", record_id=1)
        with pytest.raises(DatabaseError), transaction.atomic():
            AuditEvent.objects.filter(pk=event.pk).update(note="tampered")
        with pytest.raises(DatabaseError), transaction.atomic():
            AuditEvent.objects.filter(pk=event.pk).delete()

    def test_diff_keeps_only_changes(self):
        old, new = audit.diff({"a": 1, "b": 2}, {"a": 1, "b": 3})
        assert old == {"b": 2}
        assert new == {"b": 3}
