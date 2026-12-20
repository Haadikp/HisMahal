import threading

import pytest
from django.db import connection, transaction

from core import numbering
from core.errors import ValidationFailed


def test_format_number():
    assert (
        numbering.format_number("{SC}/{FY}/{TYPE}/{SEQ:4}", 7, SC="MSJ", FY="2026-27", TYPE="INC")
        == "MSJ/2026-27/INC/0007"
    )


@pytest.mark.parametrize(
    "pattern", ["{SC}/{FOO}/{SEQ}", "{SC}/{FY}", "{SEQ}{SEQ}", "X" * 70 + "{SEQ}"]
)
def test_invalid_patterns(pattern):
    with pytest.raises(ValidationFailed):
        numbering.validate_pattern(pattern)


@pytest.mark.django_db
def test_allocate_is_sequential_and_scoped():
    with transaction.atomic():
        assert numbering.allocate("income", "sc:1:fy:1") == 1
        assert numbering.allocate("income", "sc:1:fy:1") == 2
        assert numbering.allocate("income", "sc:2:fy:1") == 1


@pytest.mark.django_db(transaction=True)
def test_allocate_requires_transaction():
    with pytest.raises(RuntimeError):
        numbering.allocate("income", "x")


@pytest.mark.django_db
def test_rollback_returns_the_number():
    with pytest.raises(ZeroDivisionError), transaction.atomic():
        numbering.allocate("expense", "sc:1")
        1 / 0  # noqa: B018
    with transaction.atomic():
        assert numbering.allocate("expense", "sc:1") == 1


@pytest.mark.django_db(transaction=True)
def test_concurrent_allocations_are_unique_and_gap_free():
    results: list[int] = []
    lock = threading.Lock()

    def worker():
        try:
            for _ in range(5):
                with transaction.atomic():
                    value = numbering.allocate("receipt", "sc:9")
                with lock:
                    results.append(value)
        finally:
            connection.close()

    threads = [threading.Thread(target=worker) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == list(range(1, 31))
