"""Sincronizza i permessi nativi del gruppo Admin dopo le migrazioni.

I permessi di Django vengono creati dal framework dopo l'esecuzione delle
migrazioni (segnale post_migrate): questo receiver assegna al gruppo ``Admin``
i permessi espliciti sui soli utenti ordinari, in modo idempotente.
"""

from __future__ import annotations

from django.db.models.signals import post_migrate

ADMIN_GROUP_NAME = "Admin"
ADMIN_GROUP_PERMISSIONS = ("view_user", "change_user")


def ensure_admin_group_permissions(sender, **kwargs) -> None:
    from django.contrib.auth.models import Group, Permission

    group, _ = Group.objects.get_or_create(name=ADMIN_GROUP_NAME)
    permissions = Permission.objects.filter(
        content_type__app_label="accounts",
        codename__in=ADMIN_GROUP_PERMISSIONS,
    )
    group.permissions.add(*permissions)


def connect_post_migrate_receiver(app_config) -> None:
    post_migrate.connect(
        ensure_admin_group_permissions,
        sender=app_config,
        dispatch_uid="accounts.ensure_admin_group_permissions",
        weak=False,
    )
