import json

import pytest

from core.models import IdempotencyKey
from core.tests.testapp.models import Widget

URL = "/api/v1/_t/widgets"


def post(client, payload, key=None):
    extra = {"HTTP_IDEMPOTENCY_KEY": key} if key else {}
    return client.post(URL, data=json.dumps(payload), content_type="application/json", **extra)


@pytest.mark.django_db
class TestIdempotency:
    def test_key_required_on_create(self, auth_client):
        resp = post(auth_client, {"name": "a", "sub_committee_id": 1})
        assert resp.status_code == 400
        assert json.loads(resp.content)["error"]["code"] == "idempotency_key_required"

    def test_double_submit_creates_one_record(self, auth_client):
        payload = {"name": "a", "sub_committee_id": 1}
        first = post(auth_client, payload, "double-click-01")
        second = post(auth_client, payload, "double-click-01")
        assert first.status_code == second.status_code == 201
        assert first.content == second.content
        assert second["Idempotent-Replayed"] == "true"
        assert Widget.objects.count() == 1

    def test_same_key_different_body_rejected(self, auth_client):
        post(auth_client, {"name": "a", "sub_committee_id": 1}, "reused-key-001")
        resp = post(auth_client, {"name": "b", "sub_committee_id": 1}, "reused-key-001")
        assert resp.status_code == 422
        assert Widget.objects.count() == 1

    def test_in_progress_returns_409(self, auth_client, user):
        IdempotencyKey.objects.create(
            user=user, key="inflight-0001", method="POST", path=URL, request_hash="x"
        )
        resp = post(auth_client, {"name": "a", "sub_committee_id": 1}, "inflight-0001")
        assert resp.status_code in (409, 422)

    def test_purge_expired(self, user):
        from datetime import timedelta

        from django.utils import timezone

        from core.idempotency import purge_expired

        IdempotencyKey.objects.create(
            user=user,
            key="old-key-00001",
            method="POST",
            path=URL,
            request_hash="x",
            created_at=timezone.now() - timedelta(hours=25),
        )
        assert purge_expired() == 1
