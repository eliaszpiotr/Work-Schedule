"""Short, printable labels for days when an employee is not working."""

from work_scheduler.i18n import Language, current_language, translate

ENGLISH_CODES = {
    "ZCh": "SL",
    "U": "V",
    "WN": "TO",
    "OD": "CC",
    "UŻ": "DL",
    "UB": "UL",
    "UO": "SP",
    "UM": "ML",
    "UR": "PL",
    "UW": "ECL",
    "WS": "SO",
    "WŚ": "HO",
    "W": "DO",
    "SZ": "TR",
    "NN": "UA",
}
ABSENCE_LABELS = {code: translate(f"absence.{code}", Language.PL) for code in ENGLISH_CODES}


def _normalize(value: str) -> str:
    return " ".join(value.casefold().split())


_ALIASES = {
    "l4": "ZCh",
    "zwolnie lekarskie": "ZCh",
    "chorobowe": "ZCh",
    "overtime time off": "WN",
    "time off for overtime": "WN",
    "toil": "WN",
    "ccl": "OD",
}
for code, english in ENGLISH_CODES.items():
    for alias in (code, english, ABSENCE_LABELS[code], translate(f"absence.{code}", Language.EN)):
        _ALIASES[_normalize(alias)] = code


def display_absence(code: str, language: Language | None = None) -> str:
    """Keep stored codes stable while showing the code used in the chosen language."""
    language = Language(language) if language is not None else current_language()
    return ENGLISH_CODES[code] if language is Language.EN else code


def parse_absence(value: str) -> str | None:
    """Accept either language's code or description, ignoring case and spaces."""
    return _ALIASES.get(_normalize(value))
