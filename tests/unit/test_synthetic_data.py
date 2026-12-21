"""The generated data is repeatable, labelled, and can't belong to a real person (R2 to R6)."""

import csv
import hashlib
import os
import re
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from auditor.core.br_numbers import is_officially_valid, is_valid_cpf
from auditor.datagen.generate import CID10, generate, write_csv

ROOT = Path(__file__).resolve().parents[2]
PEOPLE = 10_000

# An 11-digit number, plain or with the punctuation of a CPF, a NIS or a phone.
ELEVEN_DIGITS = re.compile(r"(?<!\d)\(?\d(?:[ .()-]{0,2}\d){10}(?!\d)")
PHONE = re.compile(r"\(\d{2}\) \d{5}-\d{4}")


def digits_only(text: str) -> str:
    return re.sub(r"\D", "", text)


def fingerprints(folder: Path, seed: int, people: int) -> dict[str, str]:
    paths = write_csv(generate(seed, people), folder, seed, people)
    return {p.name.split("_")[1]: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


@pytest.fixture(scope="module")
def files(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    """The full-size files, as `auditor generate` writes them by default."""
    paths = write_csv(generate(42, PEOPLE), tmp_path_factory.mktemp("data"), 42, PEOPLE)
    return {path.name.split("_")[1]: path for path in paths}


@pytest.fixture(scope="module")
def tables(files: dict[str, Path]) -> dict[str, list[dict[str, str]]]:
    def read(path: Path) -> list[dict[str, str]]:
        with path.open(encoding="utf-8", newline="") as file:
            return list(csv.DictReader(file))

    return {name: read(path) for name, path in files.items()}


# --- R2: repeatable ---


def test_the_same_seed_and_size_give_identical_files(tmp_path: Path) -> None:
    first = fingerprints(tmp_path / "a", 42, 500)
    assert first == fingerprints(tmp_path / "b", 42, 500)
    other_seed = fingerprints(tmp_path / "c", 43, 500)
    assert all(first[table] != other_seed[table] for table in first)


def test_the_local_timezone_changes_nothing() -> None:
    # Date libraries often use the computer's timezone unless told otherwise.
    code = "from auditor.datagen.generate import generate; print(generate(42, 50))"
    outputs = [
        subprocess.run(
            [sys.executable, "-X", "utf8", "-c", code],
            env={**os.environ, "TZ": timezone},
            capture_output=True,
            check=True,
        ).stdout
        for timezone in ("BRT3", "JST-9")
    ]
    assert outputs[0]
    assert outputs[0] == outputs[1], "the output depends on the timezone"


def test_every_operating_system_writes_the_same_bytes(tmp_path: Path) -> None:
    # If this fails after a deliberate change to the generator, update the value and run
    # `auditor reset` before loading, because Bronze skips file names it has already loaded.
    together = "".join(fingerprints(tmp_path, 42, 500).values())
    expected = "185a66a17929758c7e33cd61bd321c54fad33e7d604154c9e26de115c9bbafd2"
    assert hashlib.sha256(together.encode()).hexdigest() == expected


# --- R3: can't be real ---


def test_no_eleven_digit_number_is_officially_valid(files: dict[str, Path]) -> None:
    # The count is asserted, not the numbers, so a failure never prints them.
    for table, path in files.items():
        found = [digits_only(m) for m in ELEVEN_DIGITS.findall(path.read_text(encoding="utf-8"))]
        assert table == "familias" or len(found) > PEOPLE
        assert sum(is_officially_valid(number) for number in found) == 0


@pytest.mark.parametrize("text", ["12345678901", "123.456.789-01", "(23) 91234-5678"])
def test_the_search_finds_every_way_of_writing_eleven_digits(text: str) -> None:
    assert [digits_only(m) for m in ELEVEN_DIGITS.findall(f"x {text}.")] == [digits_only(text)]


opened: list[str] = []
watching = False


def watch(event: str, args: tuple[object, ...]) -> None:
    """Record files opened for reading and network use. Python can't remove an audit hook."""
    if not watching:
        return
    if event == "open" and not set(str(args[1])) & set("wax"):
        opened.append(str(args[0]))
    elif event.startswith("socket."):
        opened.append(event)


sys.addaudithook(watch)


@pytest.fixture
def reads() -> Iterator[list[str]]:
    global watching
    opened.clear()
    watching = True
    yield opened
    watching = False


def test_the_generator_reads_no_file_and_no_network(reads: list[str], tmp_path: Path) -> None:
    write_csv(generate(7, 200), tmp_path, 7, 200)
    # Python itself may still be loading modules.
    assert [name for name in reads if not name.endswith((".py", ".pyc"))] == []


def test_the_watcher_notices_a_read(reads: list[str]) -> None:
    (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert len(reads) == 1


def test_phones_and_ceps_use_unassigned_ranges(tables: dict[str, list[dict[str, str]]]) -> None:
    phones = [phone for row in tables["atendimentos"] for phone in PHONE.findall(row["obs"])]
    assert len(phones) > 100
    assert all(phone.startswith("(23) 9") for phone in phones)
    assert all(re.fullmatch(r"00\d{3}-\d{3}", row["cep"]) for row in tables["pessoas"])


# --- R4 and R5: labelled, and not in the repo ---


def test_everything_is_labelled_as_synthetic(
    files: dict[str, Path], tables: dict[str, list[dict[str, str]]]
) -> None:
    assert all(path.name.startswith("synthetic_") for path in files.values())
    assert all(row["is_synthetic"] == "true" for rows in tables.values() for row in rows)
    assert "synthetic" in (ROOT / "DATA_NOTICE.md").read_text(encoding="utf-8")


def test_git_tracks_no_data_file() -> None:
    def git(*args: str) -> str:
        done = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True)
        return done.stdout

    tracked = git("ls-files").splitlines()
    assert "pyproject.toml" in tracked
    assert [f for f in tracked if f.startswith("data/") or f.endswith((".csv", ".parquet"))] == []
    assert git("check-ignore", "data/anything.txt", "synthetic_x.csv").splitlines() == [
        "data/anything.txt",
        "synthetic_x.csv",
    ]


# --- R6: the three datasets ---


def test_the_files_have_exactly_the_planned_columns(
    tables: dict[str, list[dict[str, str]]],
) -> None:
    # Written out here, so that names, emails or addresses can't be added without notice.
    assert {name: " ".join(rows[0]) for name, rows in tables.items()} == {
        "pessoas": "id_pessoa id_familia cpf nis data_nasc sexo raca_cor deficiencia cep "
        "is_synthetic",
        "familias": "id_familia renda_per_capita is_synthetic",
        "atendimentos": "id_atendimento id_pessoa data_atendimento obs cod_ref cod_equipamento "
        "protocolo is_synthetic",
    }
    assert {name: len(rows) for name, rows in tables.items()} == {
        "pessoas": 10_000,
        "familias": 4_000,
        "atendimentos": 15_000,
    }


def test_the_tables_link_together(tables: dict[str, list[dict[str, str]]]) -> None:
    people = {row["id_pessoa"] for row in tables["pessoas"]}
    families = {row["id_familia"] for row in tables["familias"]}
    assert len(people) == 10_000 and len({row["cpf"] for row in tables["pessoas"]}) == 10_000
    assert {row["id_familia"] for row in tables["pessoas"]} == families
    assert {row["id_pessoa"] for row in tables["atendimentos"]} <= people


# --- R11: the planted cases that live in the files. The others are created in Silver. ---


def test_cpfs_follow_the_demo_rule(tables: dict[str, list[dict[str, str]]]) -> None:
    assert sum(not is_valid_cpf(row["cpf"], offset=1) for row in tables["pessoas"]) == 0


def test_notes_mix_cpfs_with_harmless_numbers(tables: dict[str, list[dict[str, str]]]) -> None:
    notes = [PHONE.sub("", row["obs"]) for row in tables["atendimentos"]]
    numbers = [digits_only(m) for note in notes for m in ELEVEN_DIGITS.findall(note)]
    cpfs = sum(is_valid_cpf(number, offset=1) for number in numbers)
    assert 200 < cpfs < len(numbers) / 2


def test_codes_and_protocols_look_as_planned(tables: dict[str, list[dict[str, str]]]) -> None:
    visits = tables["atendimentos"]
    assert {row["cod_ref"] for row in visits} == set(CID10)
    looks_like_a_health_code = re.compile(r"[A-Z]\d{2}\.\d")
    assert all(looks_like_a_health_code.fullmatch(row["cod_equipamento"]) for row in visits)
    assert all(re.fullmatch(r"\d{11}", row["protocolo"]) for row in visits)
    # D2 stays a fair decoy: about 1 in 100 passes the demo's CPF rule by chance.
    assert 50 < sum(is_valid_cpf(row["protocolo"], offset=1) for row in visits) < 300
