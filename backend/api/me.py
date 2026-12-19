from __future__ import annotations

from datetime import date, datetime

from django.http import HttpResponse, JsonResponse
from ninja import Router, Schema
from ninja.security import SessionAuth
from pydantic import Field

from api.schemas import APISchema
from apps.accounts.throttling import DatabaseRateThrottle
from apps.library.export import build_user_export, build_user_export_csv

router = Router(tags=["me"], by_alias=True)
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
    canInvite: bool = False


class ExportExternalRef(APISchema):
    provider: str
    external_id: str
    source_url: str | None = None


class ExportAnimeRef(APISchema):
    internal_id: int
    external_refs: list[ExportExternalRef]


class ExportTag(APISchema):
    id: int
    name: str
    color: str
    spoiler: bool
    normalized_name: str


class ExportSecondaryRating(APISchema):
    criterion_key: str
    score: float


class ExportWatchCycle(APISchema):
    cycle_number: int
    progress: int
    started_on: date | None = None
    completed_on: date | None = None


class ExportReview(APISchema):
    body: str
    spoiler: bool
    visibility: str
    created_at: datetime
    updated_at: datetime


class ExportEntry(APISchema):
    anime_ref: ExportAnimeRef
    title: str
    title_original: str
    format: str = ""
    year: int | None = None
    status: str
    progress: int
    score: float | None = None
    started_on: date | None = None
    completed_on: date | None = None
    favorite: bool
    priority: str
    private_note: str
    tags: list[ExportTag] = Field(default_factory=list)
    secondary_ratings: list[ExportSecondaryRating] = Field(default_factory=list)
    secondary_ratings_average: float | None = None
    review: ExportReview | None = None
    watch_cycles: list[ExportWatchCycle] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class ExportUser(APISchema):
    id: int
    username: str
    email: str
    display_name: str
    locale: str
    timezone: str


class ExportCollectionItem(APISchema):
    position: int
    anime_ref: ExportAnimeRef
    title: str


class ExportCollection(APISchema):
    id: int
    name: str
    description: str
    kind: str
    visibility: str
    filter_config: dict | None = None
    version: int
    items: list[ExportCollectionItem] = Field(default_factory=list)


class ExportPayload(APISchema):
    schema_version: int
    exported_at: datetime
    user: ExportUser
    entries: list[ExportEntry]
    collections: list[ExportCollection] = Field(default_factory=list)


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
        canInvite=bool(
            user.is_superuser
            or (user.is_active and user.has_perm("social.add_invite"))
        ),
    )


@router.get(
    "/export",
    response=ExportPayload,
    auth=session_auth,
    throttle=DatabaseRateThrottle(scope="export", methods=None),
)
def export_me(request):
    """Export JSON completo dei propri dati, come download allegato."""
    payload = build_user_export(request.user)
    response = JsonResponse(
        payload,
        json_dumps_params={"ensure_ascii": False, "indent": 2},
    )
    response["Content-Disposition"] = 'attachment; filename="animerank-export.json"'
    response["Cache-Control"] = "private, no-store"
    return response


@router.get(
    "/export/csv",
    auth=session_auth,
    throttle=DatabaseRateThrottle(scope="export", methods=None),
)
def export_me_csv(request):
    """Export CSV UTF-8 dei propri record, con neutralizzazione formule."""
    content = build_user_export_csv(request.user)
    response = HttpResponse(content, content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="animerank-export.csv"'
    response["Cache-Control"] = "private, no-store"
    return response
