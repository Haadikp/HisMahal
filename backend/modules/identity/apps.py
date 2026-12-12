from django.apps import AppConfig


class IdentityConfig(AppConfig):
    name = "modules.identity"
    label = "identity"
    verbose_name = "Identity and access"

    def ready(self) -> None:
        from . import sessions, signals  # noqa: F401  (connect signal handlers)
