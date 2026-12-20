import pytest
from django.test import Client


@pytest.fixture
def user(db, django_user_model):
    return django_user_model.objects.create_user(username="staff1", password="x" * 14)


@pytest.fixture
def admin_user_obj(db, django_user_model):
    return django_user_model.objects.create_superuser(username="root1", password="x" * 14)


@pytest.fixture
def auth_client(user) -> Client:
    client = Client(enforce_csrf_checks=False)
    client.force_login(user)
    return client
