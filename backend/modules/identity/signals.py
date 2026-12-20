"""Keep the Super Admin role and the superuser flag together, including for accounts made
with `manage.py createsuperuser` (the documented way to create the first account)."""

from django.db.models.signals import pre_save
from django.dispatch import receiver

from .models import Role, User


@receiver(pre_save, sender=User)
def _superuser_gets_super_admin_role(sender, instance: User, raw: bool = False, **kwargs) -> None:
    if raw or not instance.is_superuser or instance.role_id:
        return
    role = Role.objects.filter(code="super_admin").only("pk").first()
    if role is not None:
        instance.role_id = role.pk
