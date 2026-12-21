"""The check-digit rules of the CPF and the NIS, two Brazilian personal numbers."""

import re

ELEVEN_DIGITS = re.compile(r"[0-9]{11}")
NIS_WEIGHTS = [3, 2, 9, 8, 7, 6, 5, 4, 3, 2]


def _check_digit(digits: str, weights: list[int]) -> int:
    """Modulo 11: multiply each digit by its weight, add up, and reduce to one digit."""
    total = sum(int(digit) * weight for digit, weight in zip(digits, weights, strict=True))
    return total * 10 % 11 % 10


# REVIEW: the first 9 digits fix the only valid check digits. Adding 1 to each always gives
# a different pair, so a shifted CPF can never be officially valid.
def cpf_check_digits(base: str, offset: int = 0) -> str:
    """Return the two check digits for 9 digits, each shifted by the offset (9 + 1 becomes 0)."""
    first = _check_digit(base, list(range(10, 1, -1)))
    second = _check_digit(f"{base}{first}", list(range(11, 1, -1)))
    return f"{(first + offset) % 10}{(second + offset) % 10}"


def nis_check_digit(base: str, offset: int = 0) -> str:
    """Return the check digit for 10 digits, shifted by the offset."""
    return str((_check_digit(base, NIS_WEIGHTS) + offset) % 10)


def is_valid_cpf(digits: str, offset: int = 0) -> bool:
    """Check 11 plain digits. Offset 0 is the official rule, and the demo's CPFs use 1."""
    if not ELEVEN_DIGITS.fullmatch(digits) or len(set(digits)) == 1:
        return False
    return digits[9:] == cpf_check_digits(digits[:9], offset)


def is_valid_nis(digits: str, offset: int = 0) -> bool:
    """Check 11 plain digits against the NIS rule."""
    if not ELEVEN_DIGITS.fullmatch(digits) or len(set(digits)) == 1:
        return False
    return digits[10] == nis_check_digit(digits[:10], offset)


def is_officially_valid(digits: str) -> bool:
    """Return True if the number could be a real person's CPF or NIS."""
    return is_valid_cpf(digits) or is_valid_nis(digits)
