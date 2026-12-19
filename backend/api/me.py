from __future__ import annotations

from ninja import Router, Schema
from ninja.security import SessionAuth

router = Router(tags=["me"])
session_auth = SessionAuth()


class MeResponse(Schema):
    id: int
    username: str
    displayName: str
    email: str
    roleLabel: str
    status: str
    locale: str
    timezone: str


@router.get("", response=MeResponse, auth=session_auth)
def get_me(request) -> MeResponse:
    user = request.user
    return MeResponse(
        id=user.pk,
        username=user.username,
        displayName=user.public_name,
        email=user.email,
        roleLabel=user.role_label,
        status=user.status,
        locale=user.locale,
        timezone=user.timezone,
    )
