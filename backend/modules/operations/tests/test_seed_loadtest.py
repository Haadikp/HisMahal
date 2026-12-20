"""The load-test seed command fills a scratch database through the real services."""

import pytest
from django.core.management import CommandError, call_command
from django.test import override_settings

from modules.accounts.models import Voucher
from modules.families.models import Family, Member

pytestmark = pytest.mark.django_db


@override_settings(DEBUG=False)
def test_refuses_without_scratch_flag(admin_user_obj):
    with pytest.raises(CommandError, match="scratch"):
        call_command("seed_loadtest", families=1, vouchers=0)


def test_needs_a_super_admin():
    with pytest.raises(CommandError, match="Super Admin"):
        call_command("seed_loadtest", "--yes-this-is-a-scratch-database", families=1)


def test_seeds_families_members_and_vouchers(admin_user_obj):
    call_command(
        "seed_loadtest",
        "--yes-this-is-a-scratch-database",
        families=3,
        members_per_family=3,
        vouchers=5,
        areas=2,
    )
    assert Family.objects.count() == 3
    assert Member.objects.count() == 9
    assert Voucher.objects.count() == 5
    # Running it again adds more without clashing on areas, heads or the sub-committee.
    call_command(
        "seed_loadtest", "--yes-this-is-a-scratch-database", families=1, vouchers=1, areas=2
    )
    assert Voucher.objects.count() == 6
