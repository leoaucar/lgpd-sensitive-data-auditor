"""The CPF and NIS rules (V4). Valid examples are computed here and never written down."""

from random import Random

import pytest

from auditor.core.br_numbers import (
    cpf_check_digits,
    is_officially_valid,
    is_valid_cpf,
    is_valid_nis,
    nis_check_digit,
)

BASES = [f"{Random(seed).randrange(10**10):010d}" for seed in range(200)]


def expected_digit(digits: str, weights: list[int]) -> str:
    """The rule as officially worded, so it doesn't repeat the formula used in the code."""
    remainder = sum(int(d) * w for d, w in zip(digits, weights, strict=True)) % 11
    return "0" if remainder < 2 else str(11 - remainder)


def test_cpf_check_digits_follow_the_official_rule() -> None:
    for base in (b[:9] for b in BASES):
        first = expected_digit(base, list(range(10, 1, -1)))
        second = expected_digit(base + first, list(range(11, 1, -1)))
        assert cpf_check_digits(base) == first + second


def test_nis_check_digit_follows_the_official_rule() -> None:
    for base in BASES:
        assert nis_check_digit(base) == expected_digit(base, [3, 2, 9, 8, 7, 6, 5, 4, 3, 2])


def test_exactly_one_pair_of_cpf_check_digits_is_accepted() -> None:
    base = BASES[0][:9]
    accepted = [f"{pair:02d}" for pair in range(100) if is_valid_cpf(f"{base}{pair:02d}")]
    assert accepted == [cpf_check_digits(base)]


def test_exactly_one_nis_check_digit_is_accepted() -> None:
    accepted = [str(d) for d in range(10) if is_valid_nis(f"{BASES[0]}{d}")]
    assert accepted == [nis_check_digit(BASES[0])]


def test_the_offset_separates_demo_cpfs_from_real_ones() -> None:
    for base in (b[:9] for b in BASES):
        real = base + cpf_check_digits(base)
        demo = base + cpf_check_digits(base, offset=1)
        assert is_valid_cpf(real) and not is_valid_cpf(real, offset=1)
        assert is_valid_cpf(demo, offset=1) and not is_valid_cpf(demo)


def test_the_offset_wraps_from_nine_to_zero() -> None:
    base = next(b[:9] for b in BASES if cpf_check_digits(b[:9])[0] == "9")
    assert cpf_check_digits(base, offset=1)[0] == "0"


@pytest.mark.parametrize("digit", "0123456789")
def test_one_repeated_digit_is_never_valid(digit: str) -> None:
    assert not is_valid_cpf(digit * 11)
    assert not is_valid_nis(digit * 11)


@pytest.mark.parametrize("text", ["", "123", "1" * 12, "abcdefghijk", "١٢٣٤٥٦٧٨٩٠١"])
def test_anything_but_eleven_plain_digits_is_invalid(text: str) -> None:
    assert not is_valid_cpf(text)
    assert not is_valid_nis(text)


def test_officially_valid_means_a_valid_cpf_or_a_valid_nis() -> None:
    assert is_officially_valid(BASES[0][:9] + cpf_check_digits(BASES[0][:9]))
    assert is_officially_valid(BASES[0] + nis_check_digit(BASES[0]))
    assert not is_officially_valid("1" * 11)
