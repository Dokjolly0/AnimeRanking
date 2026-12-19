from __future__ import annotations

import json
from datetime import datetime
from typing import NoReturn

from django.http import RawPostDataException
from ninja import File, Form, Router, Status, UploadedFile
from ninja.errors import HttpError
from ninja.security import SessionAuth
from pydantic import Field

from api.schemas import APISchema
from apps.library.importing import (
    MAX_IMPORT_BYTES,
    ImportJobError,
    ImportNotFoundError,
    ImportValidationError,
    commit_import_job,
    create_import_preview,
    get_import_job,
)
from apps.library.models import ImportJob

router = Router(tags=["imports"], by_alias=True)
session_auth = SessionAuth()


class ImportCountsOut(APISchema):
    total: int
    new: int
    duplicates: int
    conflicts: int
    unmatched: int
    invalid: int


class ImportRowOut(APISchema):
    row: int
    title: str
    category: str
    anime_id: int | None = None
    anime_title: str | None = None
    reason: str | None = None
    differences: list[str] = Field(default_factory=list)
    existing_version: int | None = None


class ImportErrorOut(APISchema):
    row: int | None = None
    title: str = ""
    message: str


class ImportPreviewOut(APISchema):
    id: int
    status: str
    source_format: str
    filename: str
    conflict_strategy: str
    counts: ImportCountsOut
    rows: list[ImportRowOut]
    errors: list[ImportErrorOut]
    created_at: datetime


class ImportCommitCountsOut(APISchema):
    created: int
    updated: int
    kept_local: int
    duplicates: int
    skipped_unmatched: int
    skipped_invalid: int
    errors: int


class ImportCommitResultOut(APISchema):
    counts: ImportCommitCountsOut
    errors: list[ImportErrorOut]
    committed_at: datetime | None = None


class ImportCommitOut(APISchema):
    id: int
    status: str
    source_format: str
    filename: str
    result: ImportCommitResultOut


def _raise_import_error(exc: Exception) -> NoReturn:
    if isinstance(exc, ImportNotFoundError):
        raise HttpError(404, "Non trovato.") from exc
    if isinstance(exc, ImportValidationError):
        raise HttpError(
            400, {"code": "VALIDATION_ERROR", "message": str(exc)}
        ) from exc
    if isinstance(exc, ImportJobError):
        raise HttpError(400, {"code": "VALIDATION_ERROR", "message": str(exc)}) from exc
    raise exc


def _preview_out(job: ImportJob) -> ImportPreviewOut:
    return ImportPreviewOut(
        id=job.pk,
        status=job.status,
        source_format=job.source_format,
        filename=job.filename,
        conflict_strategy=job.conflict_strategy,
        counts=ImportCountsOut.model_validate(job.counts),
        rows=[ImportRowOut.model_validate(row) for row in job.preview_rows],
        errors=[ImportErrorOut.model_validate(error) for error in job.errors],
        created_at=job.created_at,
    )


def _commit_out(job: ImportJob) -> ImportCommitOut:
    result = job.commit_result or {}
    return ImportCommitOut(
        id=job.pk,
        status=job.status,
        source_format=job.source_format,
        filename=job.filename,
        result=ImportCommitResultOut(
            counts=ImportCommitCountsOut.model_validate(result.get("counts", {})),
            errors=[ImportErrorOut.model_validate(error) for error in result.get("errors", [])],
            committed_at=result.get("committedAt"),
        ),
    )


@router.post("/preview", response={201: ImportPreviewOut}, auth=session_auth)
def preview_import_view(
    request,
    file: File[UploadedFile],
    conflict_strategy: str = Form("keep_local", alias="conflictStrategy"),
):
    try:
        content = file.read(MAX_IMPORT_BYTES + 1)
        job = create_import_preview(
            request.user,
            filename=getattr(file, "name", "import") or "import",
            content=content,
            conflict_strategy=conflict_strategy,
        )
    except ImportJobError as exc:
        _raise_import_error(exc)
    return Status(201, _preview_out(job))


@router.get("/{job_id}", response=ImportPreviewOut, auth=session_auth)
def get_import_job_view(request, job_id: int):
    try:
        job = get_import_job(request.user, job_id)
    except ImportJobError as exc:
        _raise_import_error(exc)
    return _preview_out(job)


@router.post("/{job_id}/commit", response=ImportCommitOut, auth=session_auth)
def commit_import_job_view(request, job_id: int):
    # Corpo JSON opzionale: {} oppure {"resolutions": {"<riga>": "overwrite"}}.
    # Letto manualmente per accettare anche richieste senza corpo.
    resolutions: dict[str, str] = {}
    try:
        raw_body = request.body
    except RawPostDataException:
        # Richieste senza corpo (es. multipart vuoto del client di test): nessuna risoluzione.
        raw_body = b""
    if raw_body and raw_body.strip():
        try:
            data = json.loads(raw_body)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise HttpError(
                400, {"code": "VALIDATION_ERROR", "message": "Corpo JSON non valido."}
            ) from exc
        if not isinstance(data, dict):
            raise HttpError(
                400,
                {
                    "code": "VALIDATION_ERROR",
                    "message": "Il corpo deve essere un oggetto JSON.",
                },
            )
        unknown = sorted(set(data) - {"resolutions"})
        if unknown:
            raise HttpError(
                400,
                {
                    "code": "VALIDATION_ERROR",
                    "message": "Campi non supportati: " + ", ".join(unknown),
                },
            )
        raw_resolutions = data.get("resolutions", {})
        if raw_resolutions is None:
            raw_resolutions = {}
        if not isinstance(raw_resolutions, dict):
            raise HttpError(
                400,
                {
                    "code": "VALIDATION_ERROR",
                    "message": "resolutions deve essere un oggetto riga → strategia.",
                },
            )
        resolutions = {str(key): str(value) for key, value in raw_resolutions.items()}
    try:
        job = commit_import_job(request.user, job_id, resolutions=resolutions)
    except ImportJobError as exc:
        _raise_import_error(exc)
    return _commit_out(job)
