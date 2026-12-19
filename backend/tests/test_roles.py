from __future__ import annotations

import json

import pytest
from allauth.account.models import EmailAddress
from allauth.mfa.totp.internal.auth import TOTP
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied
from django.test import Client, RequestFactory

from apps.accounts.admin import UserAdmin
from apps.accounts.admin_site import admin_site
from apps.accounts.models import User
from apps.accounts.services import (
    AccountPermissionError,
    LastSuperAdminError,
    delete_user,
    reactivate_user,
    set_user_access,
    suspend_user,
)

pytestmark = pytest.mark.django_db

PASSWORD = "Str0ng-Passw0rd!2026"
HEADLESS = "/api/v1/auth/browser/v1"


def make_user(username: str, *, superuser: bool = False, staff: bool = False) -> User:
    UserModel = get_user_model()
    email = f"{username}@example.com"
    if superuser:
        user = UserModel.objects.create_superuser(username=username, email=email, password=PASSWORD)
    else:
        user = UserModel.objects.create_user(username=username, email=email, password=PASSWORD)
        if staff:
            user.is_staff = True
            user.save(update_fields=["is_staff"])
    EmailAddress.objects.update_or_create(
        user=user, email=email, defaults={"primary": True, "verified": True}
    )
    return user


def headless_login(client: Client, username: str):
    client.get("/api/v1/auth/csrf")
    token = client.get("/api/v1/auth/csrf").json()["csrfToken"]
    return client.post(
        f"{HEADLESS}/auth/login",
        data=json.dumps({"username": username, "password": PASSWORD}),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=token,
    )


def admin_user(username: str = "adminuser") -> User:
    user = make_user(username, staff=True)
    user.groups.add(Group.objects.get(name="Admin"))
    TOTP.activate(user, "JBSWY3DPEHPK3PXP")
    return user


def test_admin_group_created_by_migration_with_native_permissions() -> None:
    group = Group.objects.get(name="Admin")
    codenames = set(group.permissions.values_list("codename", flat=True))
    assert {"view_user", "change_user"} <= codenames


def test_regular_user_cannot_call_privileged_services() -> None:
    attacker = make_user("attacker")
    target = make_user("target")

    with pytest.raises(AccountPermissionError):
        suspend_user(target.pk, actor=attacker)
    with pytest.raises(AccountPermissionError):
        reactivate_user(target.pk, actor=attacker)
    with pytest.raises(AccountPermissionError):
        set_user_access(target.pk, actor=attacker, is_superuser=True)
    with pytest.raises(AccountPermissionError):
        delete_user(target.pk, actor=attacker)

    target.refresh_from_db()
    assert target.is_active is True
    assert target.is_superuser is False
    assert target.status == User.Status.ACTIVE


def test_native_admin_group_can_suspend_and_reactivate_ordinary_users_with_revocation() -> None:
    admin = admin_user()
    target = make_user("ordinary")
    device_a = Client(enforce_csrf_checks=True)
    device_b = Client(enforce_csrf_checks=True)
    assert headless_login(device_a, "ordinary").status_code == 200
    assert headless_login(device_b, "ordinary").status_code == 200
    assert device_a.get("/api/v1/me").status_code == 200

    suspended = suspend_user(target.pk, actor=admin)
    assert suspended.is_active is False
    assert suspended.status == User.Status.SUSPENDED
    assert device_a.get("/api/v1/me").status_code == 401
    assert device_b.get("/api/v1/me").status_code == 401

    blocked_client = Client(enforce_csrf_checks=True)
    assert headless_login(blocked_client, "ordinary").status_code != 200
    assert blocked_client.get("/api/v1/me").status_code == 401

    reactivated = reactivate_user(target.pk, actor=admin)
    assert reactivated.is_active is True
    assert reactivated.status == User.Status.ACTIVE
    # Le vecchie sessioni non tornano valide.
    assert device_a.get("/api/v1/me").status_code == 401
    assert device_b.get("/api/v1/me").status_code == 401

    fresh = Client(enforce_csrf_checks=True)
    assert headless_login(fresh, "ordinary").status_code == 200


def test_admin_group_cannot_manage_staff_superuser_or_change_roles() -> None:
    owner = make_user("owner", superuser=True)
    admin = admin_user()
    colleague = make_user("colleague", staff=True)
    ordinary = make_user("ordinary")

    for operation in (
        lambda: suspend_user(owner.pk, actor=admin),
        lambda: suspend_user(colleague.pk, actor=admin),
        lambda: reactivate_user(owner.pk, actor=admin),
        lambda: set_user_access(ordinary.pk, actor=admin, is_staff=True),
        lambda: set_user_access(ordinary.pk, actor=admin, is_superuser=True),
        lambda: delete_user(ordinary.pk, actor=admin),
    ):
        with pytest.raises(AccountPermissionError):
            operation()

    owner.refresh_from_db()
    colleague.refresh_from_db()
    ordinary.refresh_from_db()
    assert owner.is_active is True
    assert colleague.is_active is True
    assert ordinary.is_staff is False
    assert ordinary.is_superuser is False


def test_last_super_admin_is_protected_from_suspension_demotion_and_deletion() -> None:
    owner = make_user("owner", superuser=True)

    with pytest.raises(LastSuperAdminError):
        suspend_user(owner.pk, actor=owner)
    with pytest.raises(LastSuperAdminError):
        set_user_access(owner.pk, actor=owner, is_superuser=False)
    with pytest.raises(LastSuperAdminError):
        set_user_access(owner.pk, actor=owner, is_staff=False)
    with pytest.raises(LastSuperAdminError):
        delete_user(owner.pk, actor=owner)

    owner.refresh_from_db()
    assert owner.is_superuser is True
    assert owner.is_staff is True
    assert owner.is_active is True

    # Con un secondo Super Admin attivo la retrocessione è consentita.
    second = make_user("second", superuser=True)
    demoted = set_user_access(second.pk, actor=owner, is_superuser=False, is_staff=False)
    assert demoted.is_superuser is False
    assert demoted.is_staff is False

    # Ora owner è l'ultimo Super Admin attivo: protetto di nuovo.
    with pytest.raises(LastSuperAdminError):
        suspend_user(owner.pk, actor=owner)
    with pytest.raises(LastSuperAdminError):
        delete_user(owner.pk, actor=owner)


def test_set_user_access_updates_groups_revokes_sessions_and_rejects_unknown_groups() -> None:
    owner = make_user("owner", superuser=True)
    target = make_user("target")
    device = Client(enforce_csrf_checks=True)
    assert headless_login(device, "target").status_code == 200
    assert device.get("/api/v1/me").status_code == 200

    updated = set_user_access(
        target.pk, actor=owner, is_staff=True, group_names=["Admin", "Admin"]
    )
    assert updated.is_staff is True
    assert updated.is_superuser is False
    assert list(updated.groups.values_list("name", flat=True)) == ["Admin"]
    # Il cambio permessi revoca tutte le sessioni del target.
    assert device.get("/api/v1/me").status_code == 401

    with pytest.raises(ValueError, match="non esistono"):
        set_user_access(target.pk, actor=owner, group_names=["NonEsiste"])
    updated.refresh_from_db()
    assert list(updated.groups.values_list("name", flat=True)) == ["Admin"]


def test_django_admin_restricts_admin_group_to_ordinary_users() -> None:
    owner = make_user("rootowner", superuser=True)
    admin = admin_user()
    ordinary = make_user("ordinary")

    client = Client()
    client.force_login(admin)
    changelist = client.get("/admin/accounts/user/")
    assert changelist.status_code == 200
    content = changelist.content.decode()
    assert f"/admin/accounts/user/{ordinary.pk}/change/" in content
    assert f"/admin/accounts/user/{owner.pk}/change/" not in content
    assert f"/admin/accounts/user/{admin.pk}/change/" not in content

    forbidden = client.get(f"/admin/accounts/user/{owner.pk}/change/")
    assert forbidden.status_code in (302, 403, 404)
    assert forbidden.status_code != 200

    request = RequestFactory().get("/")
    request.user = admin
    admin_model = UserAdmin(User, admin_site)
    readonly = admin_model.get_readonly_fields(request, ordinary)
    assert {"is_superuser", "is_staff", "groups", "user_permissions"} <= set(readonly)
    assert admin_model.has_change_permission(request, owner) is False


def test_django_admin_blocks_last_super_admin_demotion_or_deletion() -> None:
    owner = make_user("owner", superuser=True)
    request = RequestFactory().post("/")
    request.user = owner
    admin_model = UserAdmin(User, admin_site)

    disabled = User.objects.get(pk=owner.pk)
    disabled.is_active = False
    with pytest.raises(PermissionDenied):
        admin_model.save_model(request, disabled, form=None, change=True)

    with pytest.raises(PermissionDenied):
        admin_model.delete_model(request, owner)
    assert User.objects.filter(pk=owner.pk, is_active=True, is_superuser=True).exists()
