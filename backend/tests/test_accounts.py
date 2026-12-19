from __future__ import annotations

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import FieldDoesNotExist

from apps.accounts.models import User

pytestmark = pytest.mark.django_db


def test_custom_user_model_is_configured() -> None:
    assert get_user_model() is User


def test_user_has_no_parallel_role_column() -> None:
    with pytest.raises(FieldDoesNotExist):
        User._meta.get_field("role")


def test_user_defaults_and_fields() -> None:
    user = User.objects.create_user(
        username="alice",
        email="alice@example.com",
        password="Not-A-Real-Password-123",
    )
    assert user.status == User.Status.ACTIVE
    assert user.locale == "it"
    assert user.timezone == "UTC"
    assert user.public_name == "alice"
    assert user.role_label == "User"
    assert user.check_password("Not-A-Real-Password-123")
    assert str(user) == "alice"


def test_role_label_is_derived_from_native_flags() -> None:
    user = User.objects.create_user(
        username="bob", email="bob@example.com", password="Not-A-Real-Password-123"
    )
    assert user.role_label == "User"

    user.is_staff = True
    assert user.role_label == "Admin"

    user.is_superuser = True
    assert user.role_label == "Super Admin"
