from __future__ import annotations

import unicodedata


def normalize_title(value: str) -> str:
    """Normalizza un titolo per ricerca e tie-break.

    Regole documentate (plan.md §15.5):
    - normalizzazione Unicode NFC e case folding;
    - rimozione di accenti/diacritici dalle lettere latine (é -> e), mantenendo
      intatti i caratteri non latini (es. kana/kanji giapponesi);
    - sostituzione di punteggiatura e simboli con uno spazio;
    - compressione degli spazi e trim.

    Esempi:
    >>> normalize_title("  Kaguya-sama: Love Is War!! ")
    'kaguya sama love is war'
    >>> normalize_title("Éclair")
    'eclair'
    >>> normalize_title("五等分の花嫁")
    '五等分の花嫁'
    """
    if not value:
        return ""

    text = unicodedata.normalize("NFC", value).strip().casefold()
    characters: list[str] = []
    for char in text:
        if unicodedata.combining(char):
            continue
        decomposition = unicodedata.normalize("NFKD", char)
        latin_with_marks = len(decomposition) > 1 and all(
            ord(part) < 128 or unicodedata.combining(part) for part in decomposition
        )
        if latin_with_marks:
            for part in decomposition:
                if unicodedata.combining(part):
                    continue
                if unicodedata.category(part).startswith(("P", "S")):
                    characters.append(" ")
                else:
                    characters.append(part)
        elif unicodedata.category(char).startswith(("P", "S")):
            characters.append(" ")
        else:
            characters.append(char)
    return " ".join("".join(characters).split())
