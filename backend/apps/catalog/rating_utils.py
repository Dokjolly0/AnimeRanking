from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

TWO_DECIMALS = Decimal("0.01")


class RatingConversionError(ValueError):
    """Punteggio o scala non validi."""


def _to_decimal(value) -> Decimal | None:
    if value is None:
        return None
    try:
        return value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise RatingConversionError("Valore numerico non valido.") from exc


def normalize_external_score(
    raw_score,
    raw_scale_min,
    raw_scale_max,
) -> Decimal | None:
    """Converte un punteggio esterno sulla scala 0–10 con due decimali.

    Regole (plan.md §8.3): la scala effettiva del provider viene rispettata;
    un valore mancante resta ``None`` (non 0). Un punteggio 87 su 0–100 diventa
    8.70. Solleva ``RatingConversionError`` per scale/valori non validi.
    """
    score = _to_decimal(raw_score)
    scale_min = _to_decimal(raw_scale_min)
    scale_max = _to_decimal(raw_scale_max)

    if score is None or scale_min is None or scale_max is None:
        return None
    if scale_max <= scale_min:
        raise RatingConversionError("La scala esterna non è valida (max <= min).")
    if score < scale_min or score > scale_max:
        raise RatingConversionError("Il punteggio esterno è fuori dalla scala dichiarata.")

    normalized = (score - scale_min) * Decimal("10") / (scale_max - scale_min)
    return normalized.quantize(TWO_DECIMALS, rounding=ROUND_HALF_UP)
