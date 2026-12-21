"""Recognizes CPFs, phones and plain hashes, and decides when there are enough to matter.

The counting really happens inside Databricks, so values never leave it. `is_cpf`, `count_cpfs`
and `count_phones` are the readable reference, and a test compares them with the SQL functions.
"""

import re

from auditor.core.br_numbers import is_valid_cpf
from auditor.core.models import ColumnProfile, Identifier

# A formatted CPF has 14 characters, so a column with longer values must be free text.
MAX_STRUCTURED_LENGTH = 20

# REVIEW: about 1 in 100 random 11-digit numbers passes the CPF check, so one match proves
# nothing. These limits were fixed in the plan, before the code existed.
MIN_PERCENT_STRUCTURED = 80
MIN_PERCENT_IN_TEXT = 10
MIN_MATCHES_IN_TEXT = 5

# The SQL functions use these same patterns, so they must mean the same in Python and in Java.
# That is why they avoid backslashes and name the accented letters.
_ALONE = "(?<![0-9A-Za-zÀ-ÖØ-öø-ÿ])(?:{})(?![0-9A-Za-zÀ-ÖØ-öø-ÿ])"
CPF_PATTERN = "[0-9]{11}|[0-9]{3}[.][0-9]{3}[.][0-9]{3}-[0-9]{2}"
CPF_IN_TEXT = _ALONE.format(CPF_PATTERN)
# Three forms: area code in parentheses, area code and hyphen, or a mobile number with a hyphen.
# A landline needs its area code, or "2025-2026" would be a phone.
PHONE_IN_TEXT = _ALONE.format(
    "[(][0-9]{2}[)] ?(?:9[0-9]{4}|[2-5][0-9]{3})[- ]?[0-9]{4}"
    "|[0-9]{2} (?:9[0-9]{4}|[2-5][0-9]{3})-[0-9]{4}"
    "|9[0-9]{4}-[0-9]{4}"
)


def is_cpf(value: str, offset: int = 0) -> bool:
    """Return True if the whole value is a CPF, with or without punctuation."""
    if not re.fullmatch(CPF_PATTERN, value):
        return False
    return is_valid_cpf(value.replace(".", "").replace("-", ""), offset)


def count_cpfs(text: str, offset: int = 0) -> tuple[int, int]:
    """Count the numbers in a text that look like a CPF, and how many of them are valid."""
    candidates = re.findall(CPF_IN_TEXT, text)
    return len(candidates), sum(is_cpf(candidate, offset) for candidate in candidates)


def count_phones(text: str) -> int:
    """Count the Brazilian phone numbers in a text."""
    return len(re.findall(PHONE_IN_TEXT, text))


def is_free_text(max_length: int | None) -> bool:
    """Return True if a column's longest value is too long for a structured field."""
    return max_length is not None and max_length > MAX_STRUCTURED_LENGTH


def find_identifiers(profile: ColumnProfile) -> set[Identifier]:
    """Return the identifiers that a column holds, judging only by its counts."""
    found: set[Identifier] = set()
    if is_free_text(profile.max_length):
        if _reaches(profile, "cpf", MIN_PERCENT_IN_TEXT, MIN_MATCHES_IN_TEXT):
            found.add("cpf")
        # A phone has no check digits, so every candidate is a match and only the number counts.
        if _reaches(profile, "phone", 0, MIN_MATCHES_IN_TEXT):
            found.add("phone")
    elif _reaches(profile, "cpf", MIN_PERCENT_STRUCTURED):
        found.add("cpf")
    if _reaches(profile, "cpf_hash", MIN_PERCENT_STRUCTURED):
        found.add("cpf_hash")
    return found


def _reaches(
    profile: ColumnProfile, detector: Identifier, min_percent: int, min_matches: int = 1
) -> bool:
    """Compare in whole numbers, so exactly 80% never becomes 79.999%."""
    matches = profile.detector_matches.get(detector, 0)
    candidates = profile.detector_candidates.get(detector, 0)
    return matches >= min_matches and matches * 100 >= candidates * min_percent
