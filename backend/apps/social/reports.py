"""Segnalazioni contenuti pubblici e moderazione (plan.md §12.1, v0.5)."""

from __future__ import annotations

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.ops.services import log_audit
from apps.ratings.models import Review
from apps.social import graph
from apps.social.models import ContentReport

REPORT_REASON_MAX = 1000


class ReportError(graph.GraphError):
    """Errore di dominio delle segnalazioni."""


class ReportNotFoundError(ReportError):
    """Contenuto o segnalazione non trovata (messaggio neutro)."""


class ReportPermissionError(ReportError, PermissionError):
    """Permesso di moderazione mancante."""


class ReportValidationError(ReportError):
    """Dati segnalazione/azione non validi."""


def serialize_report(report: ContentReport) -> dict:
    return {
        "id": report.pk,
        "target_type": report.target_type,
        "target_id": report.target_id,
        "reason": report.reason,
        "status": report.status,
        "created_at": report.created_at.isoformat(),
        "updated_at": report.updated_at.isoformat(),
        "resolved_at": report.resolved_at.isoformat() if report.resolved_at else None,
    }


def _resolve_visible_review(actor, report_target_id: int) -> Review:
    review = (
        Review.objects.filter(pk=report_target_id, hidden_by_moderation=False)
        .select_related("user_anime__user")
        .first()
    )
    if review is None:
        raise ReportNotFoundError("Contenuto non trovato.")
    owner = review.user_anime.user
    privacy = graph.get_privacy(owner)
    if not graph.can_view(actor, owner, privacy.reviews_visibility) or not graph.can_view(
        actor, owner, review.visibility
    ):
        raise ReportNotFoundError("Contenuto non trovato.")
    return review


@transaction.atomic
def create_report(
    actor,
    *,
    target_type: str,
    target_id: int,
    reason: str,
) -> ContentReport:
    if target_type not in ContentReport.TargetType.values:
        raise ReportValidationError("Tipo di contenuto segnalabile non valido.")
    if isinstance(target_id, bool) or not isinstance(target_id, int) or target_id < 1:
        raise ReportValidationError("targetId non valido.")
    cleaned_reason = (reason or "").strip()
    if not cleaned_reason:
        raise ReportValidationError("Il motivo della segnalazione è obbligatorio.")
    if len(cleaned_reason) > REPORT_REASON_MAX:
        raise ReportValidationError("Motivo troppo lungo (massimo 1000 caratteri).")
    if target_type == ContentReport.TargetType.REVIEW:
        _resolve_visible_review(actor, target_id)
    if ContentReport.objects.filter(
        reporter=actor,
        target_type=target_type,
        target_id=target_id,
        status=ContentReport.Status.OPEN,
    ).exists():
        raise ReportValidationError("Hai già segnalato questo contenuto.")
    try:
        report = ContentReport.objects.create(
            reporter=actor,
            target_type=target_type,
            target_id=target_id,
            reason=cleaned_reason,
            status=ContentReport.Status.OPEN,
        )
    except IntegrityError as exc:
        raise ReportValidationError("Hai già segnalato questo contenuto.") from exc
    log_audit(
        actor=actor,
        action="REPORT_CREATED",
        target_type="content_report",
        target_id=report.pk,
    )
    return report


def can_moderate(actor) -> bool:
    return bool(
        actor is not None
        and getattr(actor, "is_authenticated", False)
        and getattr(actor, "is_active", False)
        and actor.is_staff
        and actor.has_perm("social.change_contentreport")
    )


@transaction.atomic
def moderate_report(actor, report_id: int, *, action: str) -> ContentReport:
    if not can_moderate(actor):
        raise ReportPermissionError("Permesso social.change_contentreport richiesto.")
    if action not in ("dismiss", "action_taken"):
        raise ReportValidationError("Azione di moderazione non valida.")
    report = ContentReport.objects.select_for_update().filter(pk=report_id).first()
    if report is None:
        raise ReportNotFoundError("Segnalazione non trovata.")
    if report.status != ContentReport.Status.OPEN:
        raise ReportValidationError("La segnalazione è già stata risolta.")
    now = timezone.now()
    if action == "dismiss":
        report.status = ContentReport.Status.DISMISSED
    else:
        report.status = ContentReport.Status.ACTION_TAKEN
        if report.target_type == ContentReport.TargetType.REVIEW:
            Review.objects.filter(pk=report.target_id).update(hidden_by_moderation=True)
    report.moderator = actor
    report.resolved_at = now
    report.save(update_fields=["status", "moderator", "resolved_at", "updated_at"])
    log_audit(
        actor=actor,
        action="REPORT_DISMISSED" if action == "dismiss" else "REPORT_ACTION_TAKEN",
        target_type="content_report",
        target_id=report.pk,
    )
    return report
