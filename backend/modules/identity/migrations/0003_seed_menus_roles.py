"""Install the default menus and the five roles of the Phase 1 permission matrix.

Existing superusers are given the Super Admin role so the role column is never empty for them.
"""

from django.db import migrations

from modules.identity.seed import LETTERS, MENUS, ROLES


def seed(apps, schema_editor):
    Menu = apps.get_model("identity", "Menu")  # noqa: N806
    Role = apps.get_model("identity", "Role")  # noqa: N806
    RolePermission = apps.get_model("identity", "RolePermission")  # noqa: N806
    User = apps.get_model("identity", "User")  # noqa: N806

    by_code = {}
    for code, parent, label_en, label_ml, route, icon, order in MENUS:
        by_code[code] = Menu.objects.create(
            code=code,
            parent=by_code[parent] if parent else None,
            label_en=label_en,
            label_ml=label_ml,
            route=route,
            icon=icon,
            order=order,
            is_system=True,
        )
    for code, (name, description, all_sc, mfa, groups, grid) in ROLES.items():
        role = Role.objects.create(
            code=code,
            name=name,
            description=description,
            is_system=code == "super_admin",
            all_subcommittees=all_sc,
            mfa_required=mfa,
            field_groups=groups,
        )
        for menu_code, letters in grid.items():
            RolePermission.objects.create(
                role=role,
                menu=by_code[menu_code],
                **{f"can_{LETTERS[ch]}": True for ch in letters},
            )
    super_admin = Role.objects.get(code="super_admin")
    User.objects.filter(is_superuser=True).update(role=super_admin)


def unseed(apps, schema_editor):
    User = apps.get_model("identity", "User")  # noqa: N806
    User.objects.update(role=None)
    apps.get_model("identity", "RolePermission").objects.all().delete()
    apps.get_model("identity", "Role").objects.all().delete()
    apps.get_model("identity", "Menu").objects.filter(parent__isnull=False).delete()
    apps.get_model("identity", "Menu").objects.all().delete()


class Migration(migrations.Migration):
    dependencies = [("identity", "0002_roles_menus_sessions")]

    operations = [migrations.RunPython(seed, unseed)]
