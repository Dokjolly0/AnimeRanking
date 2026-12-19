"""Importazione di liste personali JSON/CSV (plan.md §19.2, v0.3).

Flusso in due fasi: preview persistita senza scritture sui dati personali, poi
commit confermato con transazione per riga, resoconto ed errori. Nessun file
temporaneo su disco: il contenuto normalizzato dell'anteprima vive nel job e
viene eliminato dopo il commit; il job scade con cleanup_import_jobs.
"""

from __future__ import annotations

import csv
import io
import json
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.db import transaction
from django.utils import timezone

from apps.catalog.models import Anime, AnimeExternalRef, AnimeTitle
from apps.catalog.normalization import normalize_title
from apps.library.export import CSV_HEADERS
from apps.library.models import ImportJob, UserAnime, WatchCycle
from apps.library.services import (
    LibraryError,
    create_library_entry,
    update_library_entry,
)
from apps.ratings.models import RatingCriterion, Review, UserAnimeRating
from apps.ratings.services import RatingsError, set_review, set_secondary_ratings
from apps.tags.models import PersonalTag
from apps.tags.services import TagsError, set_entry_tags

MAX_IMPORT_BYTES = 2_000_000
MAX_IMPORT_ROWS = 5000
MAX_EXTERNAL_REFS = 20
CORE_FIELD_KEYS = (
    "status",
    "progress",
    "score_tenths",
    "favorite",
    "priority",
    "started_on",
    "completed_on",
    "private_note",
)
CORE_COLUMNS = {
    "status": "status",
    "progress": "progress",
    "score": "score",
    "favorite": "favorite",
    "priority": "priority",
    "startedOn": "startedOn",
    "completedOn": "completedOn",
    "privateNote": "privateNote",
}
LOWER_HEADERS = {header.lower(): header for header in CSV_HEADERS}
COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")


class ImportJobError(Exception):
    """Errore di dominio dei job di importazione."""


class ImportValidationError(ImportJobError):
    """File, formato, mapping o richiesta di commit non validi."""


class ImportNotFoundError(ImportJobError):
    """Job di importazione non trovato o non appartenente all'utente."""


def sanitize_filename(name: object) -> str:
    cleaned = Path(str(name or "")).name.replace("\x00", "").strip()
    return cleaned[:255] or "import"


def _parse_score_tenths(value: object, *, label: str = "score") -> int | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError(f"{label} non valido.")
    if isinstance(value, str):
        raw = value.strip().replace(",", ".")
        if not raw:
            return None
    else:
        raw = str(value)
    try:
        score = Decimal(raw)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{label} non valido.") from exc
    if not score.is_finite():
        raise ValueError(f"{label} non valido.")
    tenths = score * Decimal("10")
    if tenths != tenths.to_integral_value():
        raise ValueError(f"{label} può avere al massimo una cifra decimale.")
    integer = int(tenths)
    if integer < 10 or integer > 100:
        raise ValueError(f"{label} deve essere compreso tra 1,0 e 10,0.")
    return integer


def _parse_bool(value: object, *, label: str) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in ("true", "1", "yes", "si", "sì"):
            return True
        if lowered in ("false", "0", "no"):
            return False
    raise ValueError(f"{label} deve essere booleano (true/false).")


def _parse_date_value(value: object, *, label: str) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            return None
    else:
        raw = str(value).strip()
    try:
        parsed = date.fromisoformat(raw)
    except ValueError as exc:
        raise ValueError(f"{label} deve essere una data ISO YYYY-MM-DD.") from exc
    return parsed.isoformat()


def _parse_status(value: object) -> str:
    raw = str(value or "").strip().upper()
    if raw not in UserAnime.Status.values:
        raise ValueError(f"Stato di visione non valido: {value!r}.")
    return raw


def _parse_priority(value: object) -> str:
    raw = str(value or "").strip().upper()
    if raw not in UserAnime.Priority.values:
        raise ValueError(f"Priorità non valida: {value!r}.")
    return raw


def _parse_progress(value: object) -> int:
    if isinstance(value, bool):
        raise ValueError("progress non valido.")
    try:
        parsed = int(str(value).strip())
    except (TypeError, ValueError) as exc:
        raise ValueError("progress deve essere un intero non negativo.") from exc
    if parsed < 0:
        raise ValueError("progress deve essere un intero non negativo.")
    return parsed


def _parse_visibility(value: object) -> str:
    raw = str(value or "").strip().upper() or Review.Visibility.PRIVATE
    if raw not in Review.Visibility.values:
        raise ValueError(f"Visibilità recensione non valida: {value!r}.")
    return raw


def _parse_tags(raw: object) -> list[dict]:
    if not isinstance(raw, list):
        raise ValueError("tags deve essere una lista.")
    cleaned: list[dict] = []
    seen: set[str] = set()
    for item in raw:
        if isinstance(item, str):
            name, color, spoiler = item, "", False
        elif isinstance(item, dict):
            name = str(item.get("name") or "")
            color = str(item.get("color") or "").strip()
            spoiler = False
            if "spoiler" in item and item["spoiler"] is not None:
                spoiler = _parse_bool(item["spoiler"], label="tag spoiler")
        else:
            raise ValueError("Tag non valido.")
        name = name.strip()
        normalized = normalize_title(name)
        if not name or len(name) > 60 or not normalized:
            raise ValueError("Nome tag non valido (obbligatorio, massimo 60 caratteri).")
        if color and not COLOR_RE.fullmatch(color):
            raise ValueError("Colore tag non valido: usare #RRGGBB.")
        if normalized in seen:
            continue
        seen.add(normalized)
        cleaned.append(
            {
                "name": name,
                "normalized_name": normalized,
                "color": color.upper(),
                "spoiler": bool(spoiler),
            }
        )
    return cleaned


def _parse_secondary(raw: object) -> dict[str, int | None]:
    if raw is None:
        return {}
    mapping: dict[str, int | None] = {}
    if isinstance(raw, dict):
        items = list(raw.items())
    elif isinstance(raw, list):
        if all(isinstance(item, tuple) and len(item) == 2 for item in raw):
            items = list(raw)
        else:
            pairs: list[tuple[str, object]] = []
            for item in raw:
                if not isinstance(item, dict):
                    raise ValueError("secondaryRatings deve essere una lista di oggetti.")
                key = str(item.get("criterionKey") or item.get("criterion") or "").strip()
                pairs.append((key, item.get("score")))
            items = pairs
    else:
        raise ValueError("secondaryRatings non valido.")
    known = set(RatingCriterion.objects.filter(active=True).values_list("key", flat=True))
    for raw_key, raw_score in items:
        key = str(raw_key).strip()
        if not key or key not in known:
            raise ValueError(f"Criterio secondario sconosciuto o non attivo: {key!r}.")
        if key in mapping:
            raise ValueError(f"Criterio secondario duplicato: {key}.")
        mapping[key] = _parse_score_tenths(raw_score, label=f"score {key}")
    return mapping


def _parse_review(raw: object) -> dict | None:
    if raw is None:
        return {"delete": True}
    if not isinstance(raw, dict):
        raise ValueError("review deve essere un oggetto o null.")
    body = str(raw.get("body") or "").strip()
    if not body:
        raise ValueError("Il corpo della recensione è obbligatorio.")
    if len(body) > 10_000:
        raise ValueError("La recensione è troppo lunga (massimo 10000 caratteri).")
    spoiler = False
    if raw.get("spoiler") is not None:
        spoiler = _parse_bool(raw.get("spoiler"), label="review spoiler")
    return {
        "body": body,
        "spoiler": spoiler,
        "visibility": _parse_visibility(raw.get("visibility")),
    }


def _parse_watch_cycles(raw: object) -> list[dict]:
    if not isinstance(raw, list) or not raw:
        raise ValueError("watchCycles deve essere una lista non vuota.")
    if len(raw) > 200:
        raise ValueError("Troppi cicli di visione (massimo 200).")
    cycles: list[dict] = []
    seen: set[int] = set()
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError("Ciascun ciclo di visione deve essere un oggetto.")
        raw_number = item.get("cycleNumber")
        if isinstance(raw_number, bool) or raw_number is None:
            raise ValueError("cycleNumber deve essere un intero positivo.")
        try:
            number = int(raw_number)
        except (TypeError, ValueError) as exc:
            raise ValueError("cycleNumber deve essere un intero positivo.") from exc
        if number < 1 or number in seen:
            raise ValueError("cycleNumber deve essere positivo e univoco.")
        seen.add(number)
        cycles.append(
            {
                "cycle_number": number,
                "progress": _parse_progress(item.get("progress", 0)),
                "started_on": _parse_date_value(item.get("startedOn"), label="startedOn"),
                "completed_on": _parse_date_value(item.get("completedOn"), label="completedOn"),
            }
        )
    cycles.sort(key=lambda cycle: cycle["cycle_number"])
    return cycles


def _parse_external_refs(raw: object) -> list[dict]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ValueError("externalRefs deve essere una lista.")
    refs: list[dict] = []
    for item in raw[:MAX_EXTERNAL_REFS]:
        if not isinstance(item, dict):
            continue
        provider = str(item.get("provider") or "").strip()
        external_id = str(item.get("externalId") or item.get("external_id") or "").strip()
        if provider and external_id:
            refs.append({"provider": provider[:50], "external_id": external_id[:100]})
    return refs


def _normalize_json_row(index: int, raw: object) -> dict:
    if not isinstance(raw, dict):
        raise ValueError("La riga deve essere un oggetto JSON.")
    title = str(raw.get("title") or "").strip()
    if not title:
        raise ValueError("Il titolo è obbligatorio.")
    normalized = normalize_title(title)
    if not normalized:
        raise ValueError("Il titolo non è valido.")
    fields: dict = {}
    provided: list[str] = []
    if "status" in raw:
        fields["status"] = _parse_status(raw["status"])
        provided.append("status")
    if "progress" in raw:
        fields["progress"] = _parse_progress(raw["progress"])
        provided.append("progress")
    if "score" in raw:
        fields["score_tenths"] = _parse_score_tenths(raw["score"])
        provided.append("score_tenths")
    if "favorite" in raw:
        fields["favorite"] = _parse_bool(raw["favorite"], label="favorite")
        provided.append("favorite")
    if "priority" in raw:
        fields["priority"] = _parse_priority(raw["priority"])
        provided.append("priority")
    for source_key, target in (("startedOn", "started_on"), ("started_on", "started_on")):
        if source_key in raw:
            fields[target] = _parse_date_value(raw[source_key], label=target)
            described = "startedOn"
            if described not in provided:
                provided.append(described)
    for source_key, target in (("completedOn", "completed_on"), ("completed_on", "completed_on")):
        if source_key in raw:
            fields[target] = _parse_date_value(raw[source_key], label=target)
            described = "completedOn"
            if described not in provided:
                provided.append(described)
    # I nomi in `provided` coincidono con le chiavi di `fields` per il confronto.
    provided = [key for key in fields]
    for source_key, target in (("privateNote", "private_note"), ("private_note", "private_note")):
        if source_key in raw:
            value = raw[source_key]
            if value is not None and not isinstance(value, str):
                raise ValueError("privateNote deve essere una stringa o null.")
            fields[target] = (value or "").strip()
    provided = list(fields.keys())

    hints: dict = {}
    raw_format = str(raw.get("format") or "").strip().upper()
    if raw_format:
        hints["format"] = raw_format
    raw_year = raw.get("year")
    if raw_year not in (None, ""):
        try:
            hints["year"] = int(raw_year)
        except (TypeError, ValueError) as exc:
            raise ValueError("year deve essere un anno intero.") from exc

    external_refs: list[dict] = []
    anime_ref = raw.get("animeRef")
    if isinstance(anime_ref, dict):
        external_refs = _parse_external_refs(anime_ref.get("externalRefs"))
    tags = _parse_tags(raw["tags"]) if "tags" in raw and raw["tags"] is not None else None
    secondary = (
        _parse_secondary(raw["secondaryRatings"])
        if "secondaryRatings" in raw and raw["secondaryRatings"] is not None
        else None
    )
    review = _parse_review(raw["review"]) if "review" in raw else None
    watch_cycles = (
        _parse_watch_cycles(raw["watchCycles"])
        if "watchCycles" in raw and raw["watchCycles"] is not None
        else None
    )
    if watch_cycles is not None:
        if "progress" not in fields:
            raise ValueError("watchCycles richiede il campo progress della riga.")
        if watch_cycles[-1]["progress"] != fields["progress"]:
            raise ValueError(
                "Il progresso del ciclo più recente deve coincidere con progress della riga."
            )
    return {
        "row": index,
        "title": title,
        "normalized_title": normalized,
        "external_refs": external_refs,
        "match_hints": hints,
        "fields": fields,
        "provided": provided,
        "tags": tags,
        "secondary_ratings": secondary,
        "review": review,
        "watch_cycles": watch_cycles,
        "errors": [],
    }


def _parse_csv_rows(text: str) -> tuple[list[dict], dict[str, str]]:
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        raise ImportValidationError("File CSV senza intestazioni.")
    canonical_by_original: dict[str, str | None] = {}
    canonical_headers: list[str] = []
    for original in reader.fieldnames:
        cleaned = (original or "").strip()
        canonical = LOWER_HEADERS.get(cleaned.lower())
        canonical_by_original[original] = canonical
        if canonical and canonical not in canonical_headers:
            canonical_headers.append(canonical)
    if "title" not in canonical_headers:
        raise ImportValidationError("Colonna 'title' mancante nel CSV.")
    mapping = {
        original: canonical
        for original, canonical in canonical_by_original.items()
        if canonical is not None
    }
    rows: list[dict] = []
    for index, raw_row in enumerate(reader, start=1):
        if len(rows) > MAX_IMPORT_ROWS:
            raise ImportValidationError(
                f"Troppe righe nel file (massimo {MAX_IMPORT_ROWS})."
            )
        values: dict[str, str] = {}
        for original, canonical in mapping.items():
            value = raw_row.get(original)
            if canonical is not None and value is not None:
                values[canonical] = value
        if not any(str(value).strip() for value in values.values()):
            continue
        try:
            row = _normalize_csv_row(index, values)
        except ValueError as exc:
            title = str(values.get("title") or "").strip()
            row = {
                "row": index,
                "title": title,
                "normalized_title": normalize_title(title),
                "external_refs": [],
                "match_hints": {},
                "fields": {},
                "provided": [],
                "tags": None,
                "secondary_ratings": None,
                "review": None,
                "watch_cycles": None,
                "errors": [str(exc)],
            }
        rows.append(row)
    return rows, mapping


def _normalize_csv_row(index: int, values: dict[str, str]) -> dict:
    title = str(values.get("title") or "").strip()
    if not title:
        raise ValueError("Il titolo è obbligatorio.")
    normalized = normalize_title(title)
    if not normalized:
        raise ValueError("Il titolo non è valido.")
    fields: dict = {}
    if str(values.get("status", "")).strip():
        fields["status"] = _parse_status(values["status"])
    if str(values.get("progress", "")).strip():
        fields["progress"] = _parse_progress(values["progress"])
    if str(values.get("score", "")).strip():
        fields["score_tenths"] = _parse_score_tenths(values["score"])
    if str(values.get("favorite", "")).strip():
        fields["favorite"] = _parse_bool(values["favorite"], label="favorite")
    if str(values.get("priority", "")).strip():
        fields["priority"] = _parse_priority(values["priority"])
    if str(values.get("startedOn", "")).strip():
        fields["started_on"] = _parse_date_value(values["startedOn"], label="startedOn")
    if str(values.get("completedOn", "")).strip():
        fields["completed_on"] = _parse_date_value(values["completedOn"], label="completedOn")
    if str(values.get("privateNote", "")).strip():
        fields["private_note"] = str(values["privateNote"]).strip()

    hints: dict = {}
    raw_format = str(values.get("format", "")).strip().upper()
    if raw_format:
        hints["format"] = raw_format
    raw_year = str(values.get("year", "")).strip()
    if raw_year:
        try:
            hints["year"] = int(raw_year)
        except ValueError as exc:
            raise ValueError("year deve essere un anno intero.") from exc

    external_refs: list[dict] = []
    provider = str(values.get("externalProvider", "")).strip()
    external_id = str(values.get("externalId", "")).strip()
    if provider and external_id:
        external_refs.append({"provider": provider[:50], "external_id": external_id[:100]})

    tags = None
    if str(values.get("tags", "")).strip():
        names = [part.strip() for part in str(values["tags"]).split(";") if part.strip()]
        tags = _parse_tags(names)

    secondary = None
    raw_secondary = str(values.get("secondaryRatings", "")).strip()
    if raw_secondary:
        pairs: list[tuple[str, object]] = []
        for part in raw_secondary.split(";"):
            if not part.strip():
                continue
            key, sep, score = part.partition("=")
            if not sep:
                raise ValueError("secondaryRatings CSV deve usare formato criterio=valore;…")
            pairs.append((key.strip(), score.strip()))
        secondary = _parse_secondary(pairs)

    review = None
    raw_body = str(values.get("reviewBody", "")).strip()
    if raw_body:
        review = _parse_review(
            {
                "body": raw_body,
                "spoiler": str(values.get("reviewSpoiler", "")).strip() or False,
                "visibility": str(values.get("reviewVisibility", "")).strip() or "PRIVATE",
            }
        )
    return {
        "row": index,
        "title": title,
        "normalized_title": normalized,
        "external_refs": external_refs,
        "match_hints": hints,
        "fields": fields,
        "provided": list(fields.keys()),
        "tags": tags,
        "secondary_ratings": secondary,
        "review": review,
        "watch_cycles": None,
        "errors": [],
    }


def parse_import_content(
    filename: str, content: bytes
) -> tuple[str, dict, list[dict]]:
    if not content:
        raise ImportValidationError("Il file di importazione è vuoto.")
    if len(content) > MAX_IMPORT_BYTES:
        raise ImportValidationError(
            f"Il file supera la dimensione massima consentita ({MAX_IMPORT_BYTES} byte)."
        )
    if b"\x00" in content:
        raise ImportValidationError("Il file contiene byte NUL non consentiti.")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ImportValidationError("Il file deve essere codificato in UTF-8.") from exc
    extension = Path(filename).suffix.lower()
    if extension == ".json":
        source_format = ImportJob.SourceFormat.JSON
    elif extension == ".csv":
        source_format = ImportJob.SourceFormat.CSV
    else:
        first = text.lstrip()[:1]
        source_format = (
            ImportJob.SourceFormat.JSON
            if first in ("{", "[")
            else ImportJob.SourceFormat.CSV
        )
    if source_format == ImportJob.SourceFormat.JSON:
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ImportValidationError("File JSON non valido.") from exc
        if not isinstance(data, dict) or data.get("schemaVersion") != 1:
            raise ImportValidationError(
                "Formato JSON non supportato: è richiesto schemaVersion 1 dell'export AnimeRank."
            )
        entries = data.get("entries")
        if not isinstance(entries, list):
            raise ImportValidationError("Il campo 'entries' deve essere una lista.")
        if len(entries) > MAX_IMPORT_ROWS:
            raise ImportValidationError(
                f"Troppe righe nel file (massimo {MAX_IMPORT_ROWS})."
            )
        rows: list[dict] = []
        for index, raw_entry in enumerate(entries, start=1):
            try:
                rows.append(_normalize_json_row(index, raw_entry))
            except ValueError as exc:
                title = (
                    str(raw_entry.get("title") or "").strip()
                    if isinstance(raw_entry, dict)
                    else ""
                )
                rows.append(
                    {
                        "row": index,
                        "title": title,
                        "normalized_title": normalize_title(title),
                        "external_refs": [],
                        "match_hints": {},
                        "fields": {},
                        "provided": [],
                        "tags": None,
                        "secondary_ratings": None,
                        "review": None,
                        "watch_cycles": None,
                        "errors": [str(exc)],
                    }
                )
        mapping = {
            "format": "animerank-json",
            "schemaVersion": 1,
            "scoreScale": {"min": 1, "max": 10},
            "dateFormat": "ISO-8601",
            "fields": "native",
        }
    else:
        rows, mapping = _parse_csv_rows(text)
        mapping = {
            "format": "csv",
            "version": 1,
            "scoreScale": {"min": 1, "max": 10},
            "dateFormat": "ISO-8601",
            "columns": mapping,
        }
    return source_format.value, mapping, rows


def _match_catalog(row: dict) -> tuple[Anime | None, str | None]:
    matched_ids: set[int] = set()
    for ref in row.get("external_refs", []):
        ref_row = (
            AnimeExternalRef.objects.filter(
                provider=ref["provider"], external_id=ref["external_id"]
            )
            .only("anime_id")
            .first()
        )
        if ref_row is not None:
            matched_ids.add(ref_row.anime_id)
    if len(matched_ids) == 1:
        return Anime.objects.get(pk=next(iter(matched_ids))), None
    if len(matched_ids) > 1:
        return None, "Riferimenti esterni ambigui: associazione manuale richiesta."

    candidates = AnimeTitle.objects.filter(
        normalized_title=row["normalized_title"]
    ).values_list("anime_id", flat=True)
    queryset = Anime.objects.filter(pk__in=candidates)
    hints = row.get("match_hints") or {}
    year = hints.get("year")
    if isinstance(year, int) and not isinstance(year, bool):
        queryset = queryset.filter(start_date__year=year)
    raw_format = str(hints.get("format") or "").strip()
    if raw_format in Anime.Format.values:
        queryset = queryset.filter(format=raw_format)
    ids = list(queryset.values_list("pk", flat=True)[:2])
    if len(ids) == 1:
        return Anime.objects.get(pk=ids[0]), None
    if len(ids) > 1:
        return None, "Corrispondenza ambigua per titolo/anno/formato: non unita automaticamente."
    return None, "Nessun anime corrispondente nel catalogo locale."


def _differences(entry: UserAnime, row: dict) -> list[str]:
    local = {
        "status": entry.status,
        "progress": entry.progress,
        "score_tenths": entry.score_tenths,
        "favorite": entry.favorite,
        "priority": entry.priority,
        "started_on": entry.started_on.isoformat() if entry.started_on else None,
        "completed_on": entry.completed_on.isoformat() if entry.completed_on else None,
        "private_note": entry.private_note,
    }
    diffs: list[str] = []
    for field in row.get("provided", []):
        if local.get(field) != row["fields"].get(field):
            diffs.append(field)
    return diffs


@transaction.atomic
def create_import_preview(
    user,
    *,
    filename: str,
    content: bytes,
    conflict_strategy: str = "keep_local",
) -> ImportJob:
    clean_name = sanitize_filename(filename)
    if conflict_strategy not in ImportJob.ConflictStrategy.values:
        raise ImportValidationError(
            "conflictStrategy deve essere keep_local, overwrite oppure manual."
        )
    source_format, mapping, rows = parse_import_content(clean_name, content)
    counts = {
        "total": len(rows),
        "new": 0,
        "duplicates": 0,
        "conflicts": 0,
        "unmatched": 0,
        "invalid": 0,
    }
    preview_rows: list[dict] = []
    preview_errors: list[dict] = []
    for row in rows:
        if row.get("errors"):
            row["category"] = "invalid"
            row["anime_id"] = None
            reason = "; ".join(row["errors"])
            counts["invalid"] += 1
            preview_errors.append({"row": row["row"], "title": row["title"], "message": reason})
            preview_rows.append(
                {
                    "row": row["row"],
                    "title": row["title"],
                    "category": "invalid",
                    "anime_id": None,
                    "anime_title": None,
                    "reason": reason,
                    "differences": [],
                    "existing_version": None,
                }
            )
            continue
        anime, reason = _match_catalog(row)
        if anime is None:
            row["category"] = "unmatched"
            row["anime_id"] = None
            counts["unmatched"] += 1
            preview_rows.append(
                {
                    "row": row["row"],
                    "title": row["title"],
                    "category": "unmatched",
                    "anime_id": None,
                    "anime_title": None,
                    "reason": reason,
                    "differences": [],
                    "existing_version": None,
                }
            )
            continue
        row["anime_id"] = anime.pk
        entry = UserAnime.objects.filter(user=user, anime=anime).first()
        if entry is None:
            category, diffs, existing_version, reason = "new", [], None, None
            counts["new"] += 1
        else:
            diffs = _differences(entry, row)
            existing_version = entry.version
            if diffs:
                category = "conflict"
                reason = "Campi diversi dal record locale: " + ", ".join(diffs)
                counts["conflicts"] += 1
            else:
                category = "duplicate"
                reason = None
                counts["duplicates"] += 1
        row["category"] = category
        preview_rows.append(
            {
                "row": row["row"],
                "title": row["title"],
                "category": category,
                "anime_id": anime.pk,
                "anime_title": anime.title_display,
                "reason": reason,
                "differences": diffs,
                "existing_version": existing_version,
            }
        )
    job = ImportJob.objects.create(
        user=user,
        status=ImportJob.Status.PREVIEWED,
        source_format=source_format,
        filename=clean_name,
        conflict_strategy=conflict_strategy,
        mapping_config={
            **mapping,
            "conflictStrategy": conflict_strategy,
        },
        counts=counts,
        errors=preview_errors,
        preview_rows=preview_rows,
        preview_data={"rows": rows, "conflict_strategy": conflict_strategy},
        commit_result={},
    )
    return job


def get_import_job(user, job_id: int) -> ImportJob:
    job = ImportJob.objects.filter(pk=job_id, user=user).first()
    if job is None:
        raise ImportNotFoundError("Job di importazione non trovato.")
    return job


def _score_decimal(tenths: int | None) -> Decimal | None:
    if tenths is None:
        return None
    return Decimal(tenths) / Decimal("10")


def _create_entry_from_row(user, anime: Anime, row: dict) -> None:
    fields = row["fields"]
    create_library_entry(
        user,
        anime.pk,
        status=fields.get("status", UserAnime.Status.PLANNING),
        progress=fields.get("progress", 0),
        score=_score_decimal(fields.get("score_tenths")),
        favorite=fields.get("favorite", False),
        priority=fields.get("priority", UserAnime.Priority.NORMAL),
        started_on=(
            date.fromisoformat(fields["started_on"]) if fields.get("started_on") else None
        ),
        completed_on=(
            date.fromisoformat(fields["completed_on"]) if fields.get("completed_on") else None
        ),
        private_note=fields.get("private_note", ""),
    )


def _overwrite_entry_from_row(user, entry: UserAnime, row: dict) -> None:
    fields = row["fields"]
    kwargs: dict = {}
    if "status" in fields:
        kwargs["status"] = fields["status"]
    if "progress" in fields:
        kwargs["progress"] = fields["progress"]
    if "score_tenths" in fields:
        kwargs["score"] = _score_decimal(fields["score_tenths"])
    if "favorite" in fields:
        kwargs["favorite"] = fields["favorite"]
    if "priority" in fields:
        kwargs["priority"] = fields["priority"]
    if "started_on" in fields:
        kwargs["started_on"] = (
            date.fromisoformat(fields["started_on"]) if fields["started_on"] else None
        )
    if "completed_on" in fields:
        kwargs["completed_on"] = (
            date.fromisoformat(fields["completed_on"]) if fields["completed_on"] else None
        )
    if "private_note" in fields:
        kwargs["private_note"] = fields["private_note"]
    update_library_entry(user, entry.anime_id, version=entry.version, **kwargs)


def _apply_extras(user, row: dict, *, overwrite: bool) -> None:
    anime_id = int(row["anime_id"])
    tags = row.get("tags")
    if tags is not None:
        tag_ids: list[int] = []
        for spec in tags:
            tag, _created = PersonalTag.objects.get_or_create(
                user=user,
                normalized_name=spec["normalized_name"],
                defaults={
                    "name": spec["name"],
                    "color": spec.get("color", ""),
                    "spoiler": bool(spec.get("spoiler", False)),
                },
            )
            tag_ids.append(tag.pk)
        set_entry_tags(user, anime_id, tag_ids)
    secondary = row.get("secondary_ratings")
    if secondary is not None:
        scores = {
            key: _score_decimal(tenths) if tenths is not None else None
            for key, tenths in secondary.items()
        }
        set_secondary_ratings(user, anime_id, scores)
        if overwrite:
            entry = UserAnime.objects.get(user=user, anime_id=anime_id)
            UserAnimeRating.objects.filter(user_anime=entry).exclude(
                criterion__key__in=list(secondary.keys())
            ).delete()
    review = row.get("review")
    if review is not None:
        if review.get("delete"):
            Review.objects.filter(user_anime__user=user, user_anime__anime_id=anime_id).delete()
        else:
            set_review(
                user,
                anime_id,
                body=review["body"],
                spoiler=bool(review.get("spoiler", False)),
                visibility=review.get("visibility", Review.Visibility.PRIVATE),
            )
    watch_cycles = row.get("watch_cycles")
    if watch_cycles is not None:
        entry = UserAnime.objects.get(user=user, anime_id=anime_id)
        WatchCycle.objects.filter(user_anime=entry).delete()
        WatchCycle.objects.bulk_create(
            [
                WatchCycle(
                    user_anime=entry,
                    cycle_number=cycle["cycle_number"],
                    progress=cycle["progress"],
                    started_on=(
                        date.fromisoformat(cycle["started_on"])
                        if cycle.get("started_on")
                        else None
                    ),
                    completed_on=(
                        date.fromisoformat(cycle["completed_on"])
                        if cycle.get("completed_on")
                        else None
                    ),
                )
                for cycle in watch_cycles
            ]
        )


@transaction.atomic
def commit_import_job(
    user, job_id: int, *, resolutions: dict[str, str] | None = None
) -> ImportJob:
    job = (
        ImportJob.objects.select_for_update().filter(pk=job_id, user=user).first()
    )
    if job is None:
        raise ImportNotFoundError("Job di importazione non trovato.")
    if job.status == ImportJob.Status.COMMITTED:
        # Commit idempotente: restituisce lo stesso resoconto senza riapplicare nulla.
        return job
    if job.status != ImportJob.Status.PREVIEWED:
        raise ImportValidationError("Il job non è più in anteprima e non può essere confermato.")
    resolutions = resolutions or {}
    if not isinstance(resolutions, dict):
        raise ImportValidationError("resolutions deve essere un oggetto riga → strategia.")
    strategy = job.conflict_strategy
    rows = (job.preview_data or {}).get("rows", [])
    counts = {
        "created": 0,
        "updated": 0,
        "kept_local": 0,
        "duplicates": 0,
        "skipped_unmatched": 0,
        "skipped_invalid": 0,
        "errors": 0,
    }
    errors: list[dict] = []
    for row in rows:
        row_no = int(row.get("row", 0))
        category = row.get("category")
        if category == "invalid":
            counts["skipped_invalid"] += 1
            continue
        if category == "unmatched":
            counts["skipped_unmatched"] += 1
            continue
        try:
            with transaction.atomic():
                if category == "new":
                    anime = Anime.objects.get(pk=row["anime_id"])
                    _create_entry_from_row(user, anime, row)
                    _apply_extras(user, row, overwrite=False)
                    counts["created"] += 1
                elif category == "duplicate":
                    counts["duplicates"] += 1
                elif category == "conflict":
                    decision = "overwrite" if strategy == "overwrite" else "keep_local"
                    if strategy == "manual":
                        raw_decision = resolutions.get(str(row_no), "keep_local")
                        decision = str(raw_decision)
                    if decision not in ("keep_local", "overwrite"):
                        raise ImportValidationError(
                            "Risoluzione conflitto non valida: usare keep_local oppure overwrite."
                        )
                    if decision == "overwrite":
                        entry = (
                            UserAnime.objects.select_for_update()
                            .select_related("anime")
                            .get(user=user, anime_id=row["anime_id"])
                        )
                        _overwrite_entry_from_row(user, entry, row)
                        _apply_extras(user, row, overwrite=True)
                        counts["updated"] += 1
                    else:
                        counts["kept_local"] += 1
                else:
                    raise ImportValidationError("Categoria riga sconosciuta.")
        except (
            LibraryError,
            RatingsError,
            TagsError,
            ImportValidationError,
            ValueError,
            Anime.DoesNotExist,
            UserAnime.DoesNotExist,
        ) as exc:
            counts["errors"] += 1
            errors.append(
                {"row": row_no, "title": str(row.get("title") or ""), "message": str(exc)}
            )
    job.status = ImportJob.Status.COMMITTED
    job.commit_result = {
        "counts": counts,
        "errors": errors,
        "committedAt": timezone.now().isoformat(),
    }
    job.errors = errors
    job.preview_data = {}
    job.save(
        update_fields=["status", "commit_result", "errors", "preview_data", "updated_at"]
    )
    return job
