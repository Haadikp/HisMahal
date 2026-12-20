"""Fill a scratch database with realistic-size data for the k6 load test (FR-4.4, NFR targets).

    python manage.py seed_loadtest --families 12000 --vouchers 20000

Goes through the normal services, so every rule, trigger and audit row is the real thing. That
makes it slow for very large runs (roughly 1,000 vouchers a minute on a small server); the full
target (50,000 members, 1 million vouchers) is an overnight run. Never run it on the live
database: it refuses unless --yes-this-is-a-scratch-database is given or DEBUG is on.
"""

import random
from datetime import date, timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from core.scoping import Scope, use_scope
from modules.accounts import services as acc
from modules.accounts.models import AccountHead
from modules.families import services as fam
from modules.masters.models import Area
from modules.organisation import services as org
from modules.organisation.models import SubCommittee

FIRST = ["Muhammed", "Abdul", "Ali", "Ashraf", "Basheer", "Faisal", "Hamza", "Ibrahim", "Jaleel"]
FEMALE = ["Ayisha", "Fathima", "Khadeeja", "Mariyam", "Nafeesa", "Ramla", "Safiya", "Zainaba"]
LAST = ["K", "P", "M", "T", "V", "C", "A", "N"]
HOUSES = ["Puthanpurayil", "Kizhakkethil", "Valiyaveettil", "Thekkethil", "Padinjattil"]


class Command(BaseCommand):
    help = "Seed a scratch database for load testing (never the live one)."

    def add_arguments(self, parser):
        parser.add_argument("--families", type=int, default=12_000)
        parser.add_argument("--members-per-family", type=int, default=4)
        parser.add_argument("--vouchers", type=int, default=20_000)
        parser.add_argument("--areas", type=int, default=25)
        parser.add_argument("--seed", type=int, default=7)
        parser.add_argument("--yes-this-is-a-scratch-database", action="store_true")

    def handle(self, *args, **opts):
        if not (settings.DEBUG or opts["yes_this_is_a_scratch_database"]):
            raise CommandError(
                "This fills the database with test data. Run it only on a scratch copy, "
                "with --yes-this-is-a-scratch-database."
            )
        user = get_user_model().objects.filter(is_superuser=True, is_active=True).first()
        if user is None:
            raise CommandError("Create a Super Admin first (manage.py createsuperuser).")
        rnd = random.Random(opts["seed"])  # noqa: S311  # nosec B311 - test data only
        with use_scope(Scope.everything()):
            areas = self._areas(opts["areas"], user)
            made = self._families(rnd, opts["families"], opts["members_per_family"], areas, user)
            self.stdout.write(f"families: {made}")
            vouchers = self._vouchers(rnd, opts["vouchers"], user)
            self.stdout.write(f"vouchers: {vouchers}")
        self.stdout.write(self.style.SUCCESS("Seed complete."))

    # ------------------------------------------------------------ people

    def _areas(self, n: int, user) -> list[Area]:
        out = []
        for i in range(1, n + 1):
            area, _ = Area.objects.get_or_create(
                name=f"Load area {i:02d}",
                defaults={"ward_no": i, "created_by": user, "updated_by": user},
            )
            out.append(area)
        return out

    def _families(self, rnd, n: int, per: int, areas: list[Area], user) -> int:
        today = timezone.localdate()
        for i in range(n):
            with transaction.atomic():
                family = fam.create_family(
                    {
                        "house_name": f"{rnd.choice(HOUSES)} {i}",
                        "area_id": areas[i % len(areas)].public_id,
                        "ward_no": (i % 20) + 1,
                        "confirm_duplicate": True,
                        "head": {
                            "name": f"{rnd.choice(FIRST)} {rnd.choice(LAST)}",
                            "gender": "male",
                            "dob": today - timedelta(days=rnd.randint(30 * 365, 75 * 365)),
                            "phone": f"+919{rnd.randint(100_000_000, 999_999_999)}",
                        },
                    },
                    user=user,
                )
                for _ in range(max(per - 1, 0)):
                    girl = rnd.random() < 0.5
                    fam.add_member(
                        family,
                        {
                            "name": f"{rnd.choice(FEMALE if girl else FIRST)} {rnd.choice(LAST)}",
                            "relation": "daughter" if girl else "son",
                            "gender": "female" if girl else "male",
                            "dob": today - timedelta(days=rnd.randint(1, 30 * 365)),
                        },
                        user=user,
                    )
            if i and i % 1000 == 0:
                self.stdout.write(f"  {i} families")
        return n

    # ------------------------------------------------------------ accounts

    def _vouchers(self, rnd, n: int, user) -> int:
        if n <= 0:
            return 0
        today = timezone.localdate()
        fy = org.year_for_date(today)
        if fy is None:
            start_month = org.get_profile().fy_start_month
            year = today.year if today.month >= start_month else today.year - 1
            fy = org.create_financial_year(date(year, start_month, 1), user=user)
        sc = SubCommittee.objects.filter(code="LOAD").first() or org.create_subcommittee(
            {"name": "Load test", "kind": "other", "code": "LOAD"}, user=user
        )
        heads = {}
        for kind, code in (("income", "LDI"), ("expense", "LDE")):
            head = AccountHead.objects.filter(code=code, sub_committee=sc).first()
            heads[kind] = head or acc.create_head(
                {
                    "code": code,
                    "name": f"Load {kind}",
                    "kind": kind,
                    "sub_committee_id": sc.public_id,
                },
                user=user,
            )
        span = max((today - fy.start_date).days, 0)
        for i in range(n):
            kind = "income" if rnd.random() < 0.7 else "expense"
            with transaction.atomic():
                acc.create_voucher(
                    kind,
                    {
                        "sub_committee_id": sc.public_id,
                        "voucher_date": fy.start_date + timedelta(days=rnd.randint(0, span)),
                        "head_id": heads[kind].public_id,
                        "amount": Decimal(rnd.randint(100, 500_000)) / 100,
                        "mode": "cash",
                        "party_name": f"Load party {i % 500}",
                    },
                    user=user,
                )
            if i and i % 5000 == 0:
                self.stdout.write(f"  {i} vouchers")
        return n
