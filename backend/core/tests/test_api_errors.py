import json

import pytest


def body(resp):
    return json.loads(resp.content)


@pytest.mark.django_db
class TestErrorFormat:
    def test_unauthenticated_returns_401_in_standard_format(self, client):
        resp = client.get("/api/v1/_t/widgets")
        assert resp.status_code == 401
        err = body(resp)["error"]
        assert err["code"] == "not_authenticated"
        assert err["request_id"] == resp["X-Request-ID"]

    def test_unexpected_error_hides_internals(self, auth_client):
        resp = auth_client.get("/api/v1/_t/boom")
        assert resp.status_code == 500
        text = resp.content.decode()
        assert "/etc/passwd" not in text
        assert "Traceback" not in text
        assert body(resp)["error"]["code"] == "server_error"

    def test_conflict_and_business_rule(self, auth_client):
        assert auth_client.get("/api/v1/_t/conflict").status_code == 409
        resp = auth_client.get("/api/v1/_t/rule")
        assert resp.status_code == 422
        assert body(resp)["error"]["fields"] == {"amount": ["Must be greater than 0."]}

    def test_validation_error_lists_fields(self, auth_client):
        resp = auth_client.post(
            "/api/v1/_t/widgets",
            data=json.dumps({"name": "a"}),
            content_type="application/json",
            HTTP_IDEMPOTENCY_KEY="key-validation-1",
        )
        assert resp.status_code == 422
        assert "sub_committee_id" in body(resp)["error"]["fields"]

    def test_extra_fields_rejected_no_mass_assignment(self, auth_client):
        resp = auth_client.post(
            "/api/v1/_t/widgets",
            data=json.dumps({"name": "a", "sub_committee_id": 1, "is_deleted": True}),
            content_type="application/json",
            HTTP_IDEMPOTENCY_KEY="key-extra-0001",
        )
        assert resp.status_code == 422
        assert body(resp)["error"]["fields"]["is_deleted"] == ["This field is not allowed."]

    def test_duplicate_query_params_rejected(self, client):
        resp = client.get("/api/v1/_t/public?q=a&q=b")
        assert resp.status_code == 400
        assert body(resp)["error"]["code"] == "duplicate_parameter"

    def test_malformed_json(self, auth_client):
        resp = auth_client.post(
            "/api/v1/_t/widgets",
            data="{not json",
            content_type="application/json",
            HTTP_IDEMPOTENCY_KEY="key-badjson-01",
        )
        assert resp.status_code in (400, 422)
        assert "error" in body(resp)

    def test_csrf_enforced_for_session_writes(self, user):
        from django.test import Client

        client = Client(enforce_csrf_checks=True)
        client.force_login(user)
        resp = client.post(
            "/api/v1/_t/widgets",
            data=json.dumps({"name": "a", "sub_committee_id": 1}),
            content_type="application/json",
            HTTP_IDEMPOTENCY_KEY="key-csrf-00001",
        )
        assert resp.status_code in (401, 403)

    def test_csrf_endpoint_sets_cookie(self, client):
        resp = client.get("/api/v1/csrf")
        assert resp.status_code == 200
        assert "mm_csrftoken" in resp.cookies


@pytest.mark.django_db
def test_pagination_shape_and_limits(auth_client):
    from core.tests.testapp.models import Widget

    Widget.objects.bulk_create([Widget(name=f"w{i}", sub_committee_id=1) for i in range(30)])
    resp = auth_client.get("/api/v1/_t/widgets?page=2&page_size=25")
    data = body(resp)
    assert resp.status_code == 200
    assert data["page"] == 2
    assert data["total"] == 30
    assert len(data["items"]) == 5
    assert auth_client.get("/api/v1/_t/widgets?page_size=500").status_code == 422
    assert auth_client.get("/api/v1/_t/widgets?page=9").status_code == 404
