import pytest
from django.db import connection

from core.errors import Conflict
from core.scoping import Scope, ScopeNotSet, use_scope
from core.tests.testapp.models import Widget


@pytest.mark.django_db
class TestScoping:
    def setup_method(self):
        Widget.objects.create(name="a", sub_committee_id=1)
        Widget.objects.create(name="b", sub_committee_id=2)

    def test_fails_closed_without_scope(self):
        with pytest.raises(ScopeNotSet):
            list(Widget.scoped.for_scope())

    def test_filters_to_allowed_subcommittees(self):
        with use_scope(Scope.of([2])):
            assert [w.name for w in Widget.scoped.for_scope()] == ["b"]
        with use_scope(Scope.none()):
            assert Widget.scoped.for_scope().count() == 0
        with use_scope(Scope.everything()):
            assert Widget.scoped.for_scope().count() == 2

    def test_scope_is_sent_to_postgres_for_rls(self):
        with use_scope(Scope.of([3, 1])), connection.cursor() as cur:
            cur.execute("SELECT current_setting('app.subcommittees', true)")
            assert cur.fetchone()[0] == "1,3"

    def test_scope_allows(self):
        assert Scope.of([1]).allows(1)
        assert not Scope.of([1]).allows(2)
        assert Scope.everything().allows(99)
        assert not Scope.none().allows(None)


@pytest.mark.django_db
class TestBaseModels:
    def test_soft_delete_and_restore(self):
        w = Widget.objects.create(name="a", sub_committee_id=1)
        w.soft_delete()
        assert not Widget.objects.filter(pk=w.pk).exists()
        assert Widget.all_objects.filter(pk=w.pk).exists()
        w.restore()
        assert Widget.objects.filter(pk=w.pk).exists()

    def test_optimistic_locking(self):
        w = Widget.objects.create(name="a", sub_committee_id=1)
        first = Widget.objects.get(pk=w.pk)
        second = Widget.objects.get(pk=w.pk)
        first.name = "first"
        first.save_versioned(1, ["name"])
        second.name = "second"
        with pytest.raises(Conflict):
            second.save_versioned(1, ["name"])
        assert Widget.objects.get(pk=w.pk).name == "first"
