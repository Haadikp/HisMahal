from django.apps import AppConfig


class AccountsConfig(AppConfig):
    name = "modules.accounts"
    label = "accounts"
    verbose_name = "Accounts"

    def ready(self) -> None:
        from modules.masters.services import register_bank_account_listener

        from .services import post_bank_opening

        register_bank_account_listener(post_bank_opening)
