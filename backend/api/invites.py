from __future__ import annotations

from datetime import datetime
from typing import NoReturn

from django.middleware.csrf import CsrfViewMiddleware
from ninja import Router, Status
from ninja.errors import HttpError
from ninja.security import SessionAuth
from pydantic import Field

from api.schemas import APISchema
from apps.accounts.throttling import DatabaseRateThrottle
from apps.social.services import (
    InviteInvalidError,
    InviteNotFoundError,
    InviteRegistrationClosedError,
    InviteValidationError,
    SocialError,
    SocialPermissionError,
    create_invite,
    list_invites,
    redeem_invite,
    revoke_invite,
    serialize_invite,
)

router = Router(tags=["invites"], by_alias=True)
session_auth = SessionAuth()
invite_throttle = DatabaseRateThrottle(scope="invite", methods=None)


class InviteCreateRequest(APISchema):
    email: str = Field(default="", max_length=254)
    expires_in_days: int = Field(default=7, ge=1, le=90)


class InviteCreatedOut(APISchema):
    id: int
    token: str
    email_binding: str
    expires_at: datetime
    created_at: datetime


class InviteOut(APISchema):
    id: int
    status: str
    email_binding: str
    expires_at: datetime
    created_at: datetime
    redeemed_at: datetime | None = None
    revoked_at: datetime | None = None
    created_by: str | None = None
    redeemed_by: str | None = None


class InviteRedeemRequest(APISchema):
    token: str = Field(min_length=1, max_length=256)
    username: str = Field(min_length=1, max_length=150)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=256)
    display_name: str = Field(default="", max_length=150)


class InviteRedeemOut(APISchema):
    detail: str
    username: str
    user_id: int


def _raise_social_error(exc: Exception) -> NoReturn:
    if isinstance(exc, SocialPermissionError):
        raise HttpError(403, {"code": "FORBIDDEN", "message": str(exc)}) from exc
    if isinstance(exc, InviteNotFoundError):
        raise HttpError(404, {"code": "NOT_FOUND", "message": str(exc)}) from exc
    if isinstance(exc, InviteRegistrationClosedError):
        raise HttpError(403, {"code": "FORBIDDEN", "message": str(exc)}) from exc
    if isinstance(exc, (InviteValidationError, InviteInvalidError)):
        raise HttpError(400, {"code": "VALIDATION_ERROR", "message": str(exc)}) from exc
    if isinstance(exc, SocialError):
        raise HttpError(400, {"code": "VALIDATION_ERROR", "message": str(exc)}) from exc
    raise exc


@router.post("", response={201: InviteCreatedOut}, auth=session_auth)
def create_invite_view(request, payload: InviteCreateRequest):
    try:
        invite, raw_token = create_invite(
            request.user, email=payload.email, expires_in_days=payload.expires_in_days
        )
    except SocialError as exc:
        _raise_social_error(exc)
    return Status(
        201,
        InviteCreatedOut(
            id=invite.pk,
            token=raw_token,
            email_binding=invite.email_binding,
            expires_at=invite.expires_at,
            created_at=invite.created_at,
        ),
    )


@router.get("", response=list[InviteOut], auth=session_auth)
def list_invites_view(request):
    try:
        invites = list_invites(request.user)
    except SocialError as exc:
        _raise_social_error(exc)
    return [InviteOut.model_validate(serialize_invite(invite)) for invite in invites]


@router.post("/{invite_id}/revoke", response=InviteOut, auth=session_auth)
def revoke_invite_view(request, invite_id: int):
    try:
        invite = revoke_invite(request.user, invite_id)
    except SocialError as exc:
        _raise_social_error(exc)
    return InviteOut.model_validate(serialize_invite(invite))


@router.post(
    "/redeem",
    response={201: InviteRedeemOut},
    auth=None,
    throttle=invite_throttle,
)
def redeem_invite_view(request, payload: InviteRedeemRequest):
    # Endpoint pubblico (auth=None): la protezione CSRF va applicata esplicitamente
    # perché Ninja non la impone alle operazioni senza autenticazione di sessione.
    def _noop_view(req):  # pragma: no cover - callback richiesto dal middleware
        return None

    csrf_response = CsrfViewMiddleware(_noop_view).process_view(request, _noop_view, (), {})
    if csrf_response is not None:
        raise HttpError(
            403,
            {
                "code": "CSRF_FAILED",
                "message": "CSRF token mancante o non valido.",
            },
        )
    try:
        user = redeem_invite(
            token=payload.token,
            username=payload.username,
            email=payload.email,
            password=payload.password,
            display_name=payload.display_name,
        )
    except SocialError as exc:
        _raise_social_error(exc)
    return Status(
        201,
        InviteRedeemOut(
            detail="Account creato. Ora puoi accedere con le tue credenziali.",
            username=user.username,
            user_id=user.pk,
        ),
    )
