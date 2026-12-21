"""The detectors and their thresholds (V6, V7, V8 and V10 of deterministic_audit)."""

from random import Random

import pytest
from detector_cases import CPF, CPF_TEXTS, DEMO, DOTTED, NOT_CPFS, NOT_PHONES, PHONE_TEXTS

from auditor.core.br_numbers import cpf_check_digits, is_valid_cpf
from auditor.core.detectors import count_cpfs, count_phones, find_identifiers, is_cpf
from auditor.core.models import ColumnProfile, Identifier


def profile(
    matches: int, candidates: int, max_length: int, detector: Identifier = "cpf"
) -> ColumnProfile:
    return ColumnProfile(
        column="c",
        null_count=0,
        distinct_count=candidates,
        max_length=max_length,
        detector_candidates={detector: candidates},
        detector_matches={detector: matches},
    )


def test_a_cpf_is_recognized_with_and_without_punctuation() -> None:
    assert is_cpf(CPF, DEMO)
    assert is_cpf(DOTTED, DEMO)


@pytest.mark.parametrize("value", NOT_CPFS)
def test_anything_else_is_not_a_cpf(value: str) -> None:
    assert not is_cpf(value, DEMO)


def test_the_default_offset_is_the_official_rule() -> None:
    official = "123456780" + cpf_check_digits("123456780")
    assert is_cpf(official) and not is_cpf(official, DEMO)
    assert not is_cpf(CPF)


@pytest.mark.parametrize(("text", "expected"), CPF_TEXTS.items())
def test_cpfs_are_counted_in_text(text: str, expected: tuple[int, int]) -> None:
    assert count_cpfs(text, DEMO) == expected


@pytest.mark.parametrize("text", PHONE_TEXTS)
def test_common_phone_formats_are_recognized(text: str) -> None:
    assert count_phones(text) == 1


@pytest.mark.parametrize("text", NOT_PHONES)
def test_other_numbers_are_not_phones(text: str) -> None:
    assert count_phones(text) == 0


def test_two_phones_in_one_note_count_twice() -> None:
    assert count_phones("(23) 91234-5678 ou 91234-5679") == 2


def test_about_one_random_number_in_a_hundred_looks_like_a_cpf() -> None:
    random = Random(42)
    numbers = [f"{random.randrange(10**11):011d}" for _ in range(100_000)]
    valid = sum(is_valid_cpf(number, DEMO) for number in numbers)
    assert 900 <= valid <= 1100
    assert find_identifiers(profile(valid, len(numbers), max_length=11)) == set()


@pytest.mark.parametrize(
    ("matches", "candidates", "max_length", "flagged"),
    [
        (79, 100, 11, False),
        (80, 100, 11, True),
        (0, 0, 11, False),
        (80, 100, 20, True),  # 20 characters is still a structured column
        (4, 4, 21, False),  # and 21 is free text
        (5, 5, 21, True),
        (9, 100, 200, False),
        (10, 100, 200, True),
        (999, 10_000, 200, False),
        (1000, 10_000, 200, True),
    ],
)
def test_the_cpf_thresholds(matches: int, candidates: int, max_length: int, flagged: bool) -> None:
    found = find_identifiers(profile(matches, candidates, max_length))
    assert found == ({"cpf"} if flagged else set())


@pytest.mark.parametrize(("matches", "flagged"), [(4, False), (5, True)])
def test_the_phone_threshold(matches: int, flagged: bool) -> None:
    found = find_identifiers(profile(matches, matches, 200, "phone"))
    assert found == ({"phone"} if flagged else set())


@pytest.mark.parametrize(("matches", "flagged"), [(79, False), (80, True)])
def test_the_plain_hash_threshold(matches: int, flagged: bool) -> None:
    found = find_identifiers(profile(matches, 100, 64, "cpf_hash"))
    assert found == ({"cpf_hash"} if flagged else set())
