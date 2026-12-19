from django.apps import AppConfig


class AccountsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.accounts"
    label = "accounts"
    verbose_name = "Account"

    def ready(self) -> None:
        from apps.accounts.permissions import connect_post_migrate_receiver
        from apps.accounts.signals import connect_signal_receivers

        connect_signal_receivers()
        connect_post_migrate_receiver(self)
