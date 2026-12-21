"""Builds the synthetic data. The only inputs are a seed and a number of people.

REVIEW: nothing here reads a file, the network or the clock's date, so the data can't come from
real records. The categories and proportions are invented, not taken from any registry.
"""

import csv
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path
from random import Random

from faker import Faker

from auditor.core.br_numbers import cpf_check_digits, is_officially_valid, nis_check_digit
from auditor.datagen import templates

Row = dict[str, str]
Dataset = dict[str, list[Row]]

COLUMNS = {
    "pessoas": [
        "id_pessoa",
        "id_familia",
        "cpf",
        "nis",
        "data_nasc",
        "sexo",
        "raca_cor",
        "deficiencia",
        "cep",
        "is_synthetic",
    ],
    "familias": ["id_familia", "renda_per_capita", "is_synthetic"],
    "atendimentos": [
        "id_atendimento",
        "id_pessoa",
        "data_atendimento",
        "obs",
        "cod_ref",
        "cod_equipamento",
        "protocolo",
        "is_synthetic",
    ],
}

# Fixed dates, so the output never depends on today. Everyone is born before the first visit.
BIRTHS = (date(1930, 1, 1), date(2024, 12, 31))
VISITS = (date(2025, 1, 1), date(2025, 12, 31))

DEMO_OFFSET = 1  # the contract's cpf_check_digit_offset
UNASSIGNED_AREA_CODE = "23"

SEXO = ["feminino", "masculino"]
RACA_COR = ["branca", "preta", "parda", "amarela", "indígena", ""]  # "" is a missing answer
RACA_COR_WEIGHTS = [30, 20, 40, 4, 3, 3]
DEFICIENCIA = ["nenhuma", "física", "visual", "auditiva", "intelectual"]
DEFICIENCIA_WEIGHTS = [88, 4, 3, 2, 3]
# P8: ICD-10 codes, a public classification of diseases, under the vague name cod_ref.
CID10 = ["F32.1", "F41.1", "E11.9", "I25.1", "J45.0", "M54.5", "G40.9", "K29.7", "N39.0", "A15.0"]
CEP_COUNT = 200
EQUIPMENT_COUNT = 30

SHARE_WITH_IDENTIFIER = 0.03
SHARE_WITH_PROTOCOL = 0.05


def generate(seed: int, people: int) -> Dataset:
    """Return the three datasets. The same seed and size always give the same rows."""
    if people < 1:
        raise ValueError("people must be at least 1")
    rng = Random(seed)
    fake = Faker()
    fake.seed_instance(seed)

    familias = _familias(rng, count=max(1, people * 2 // 5))
    pessoas = _pessoas(rng, fake, people, familias)
    atendimentos = _atendimentos(rng, fake, people * 3 // 2, pessoas)
    return {"pessoas": pessoas, "familias": familias, "atendimentos": atendimentos}


def write_csv(data: Dataset, folder: Path, seed: int, people: int) -> list[Path]:
    """Write one CSV per dataset, with the same bytes on every operating system."""
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for table, rows in data.items():
        # Loading skips a file name it has already seen, so the name says which data it holds.
        path = folder / f"synthetic_{table}_s{seed}_n{people}.csv"
        with path.open("w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, COLUMNS[table], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        paths.append(path)
    return paths


def _familias(rng: Random, count: int) -> list[Row]:
    rows = []
    for number in range(1, count + 1):
        cents = rng.randrange(0, 90_000)
        rows.append(
            {
                "id_familia": f"F{number:06d}",
                "renda_per_capita": f"{cents // 100}.{cents % 100:02d}",
                "is_synthetic": "true",
            }
        )
    return rows


def _pessoas(rng: Random, fake: Faker, count: int, familias: list[Row]) -> list[Row]:
    ceps = [_cep(rng) for _ in range(CEP_COUNT)]
    seen: set[str] = set()
    rows = []
    for number in range(1, count + 1):
        # Each family gets one person first, then the rest are spread at random.
        family = familias[number - 1] if number <= len(familias) else rng.choice(familias)
        rows.append(
            {
                "id_pessoa": f"P{number:06d}",
                "id_familia": family["id_familia"],
                "cpf": _unique(seen, lambda: _cpf(rng)),
                "nis": _unique(seen, lambda: _nis(rng)),
                "data_nasc": _date(fake, BIRTHS),
                "sexo": rng.choice(SEXO),
                "raca_cor": rng.choices(RACA_COR, RACA_COR_WEIGHTS)[0],
                "deficiencia": rng.choices(DEFICIENCIA, DEFICIENCIA_WEIGHTS)[0],
                "cep": rng.choice(ceps),
                "is_synthetic": "true",
            }
        )
    return rows


def _atendimentos(rng: Random, fake: Faker, count: int, pessoas: list[Row]) -> list[Row]:
    # D3: unit codes that only look like health codes.
    units = [
        f"{rng.choice('CPS')}{rng.randrange(100):02d}.{rng.randrange(10)}"
        for _ in range(EQUIPMENT_COUNT)
    ]
    rows = []
    for number in range(1, count + 1):
        person = rng.choice(pessoas)
        protocolo = _harmless_number(rng)  # D2
        rows.append(
            {
                "id_atendimento": f"A{number:06d}",
                "id_pessoa": person["id_pessoa"],
                "data_atendimento": _date(fake, VISITS),
                "obs": _note(rng, person["cpf"], protocolo),
                "cod_ref": rng.choice(CID10),
                "cod_equipamento": rng.choice(units),
                "protocolo": protocolo,
                "is_synthetic": "true",
            }
        )
    return rows


def _note(rng: Random, cpf: str, protocolo: str) -> str:
    """Return a note. A few hold the person's CPF or a phone (P3), or a harmless number."""
    draw = rng.random()
    if draw < SHARE_WITH_IDENTIFIER:
        options = rng.choice([templates.WITH_CPF, templates.WITH_PHONE, templates.WITH_BOTH])
    elif draw < SHARE_WITH_IDENTIFIER + SHARE_WITH_PROTOCOL:
        options = templates.WITH_PROTOCOL
    else:
        options = templates.PLAIN
    written_cpf = rng.choice([cpf, f"{cpf[:3]}.{cpf[3:6]}.{cpf[6:9]}-{cpf[9:]}"])
    return rng.choice(options).format(cpf=written_cpf, phone=_phone(rng), protocolo=protocolo)


def _date(fake: Faker, period: tuple[date, date]) -> str:
    # Faker's own date functions use the computer's timezone, so the same seed would give other
    # dates on another computer. Counting days from the start avoids that.
    start, end = period
    return (start + timedelta(days=fake.random_int(0, (end - start).days))).isoformat()


def _unique(seen: set[str], draw: Callable[[], str]) -> str:
    """Draw until the number is new, and remember it."""
    while (number := draw()) in seen:
        pass
    seen.add(number)
    return number


# REVIEW: a random 11-digit number has about a 1% chance of being a valid CPF, and more of being
# a valid NIS, so it could belong to someone. Every 11-digit number goes through this function.
def _until_harmless(draw: Callable[[], str]) -> str:
    """Draw until the number is neither an officially valid CPF nor a valid NIS."""
    while is_officially_valid(number := draw()):
        pass
    return number


def _digits(rng: Random, length: int) -> str:
    return f"{rng.randrange(10**length):0{length}d}"


def _cpf(rng: Random) -> str:
    def draw() -> str:
        base = _digits(rng, 9)
        return base + cpf_check_digits(base, DEMO_OFFSET)

    return _until_harmless(draw)


def _nis(rng: Random) -> str:
    def draw() -> str:
        base = _digits(rng, 10)
        return base + nis_check_digit(base, DEMO_OFFSET)

    return _until_harmless(draw)


def _harmless_number(rng: Random) -> str:
    return _until_harmless(lambda: _digits(rng, 11))


def _phone(rng: Random) -> str:
    # Area code and number together are 11 digits, so they get the same check.
    number = _until_harmless(lambda: f"{UNASSIGNED_AREA_CODE}9{_digits(rng, 8)}")
    return f"({number[:2]}) {number[2:7]}-{number[7:]}"


def _cep(rng: Random) -> str:
    """Return a CEP below 01000-000, the first range ever assigned."""
    return f"00{_digits(rng, 3)}-{_digits(rng, 3)}"
