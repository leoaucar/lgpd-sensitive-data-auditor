"""Checks V2, V5, V9, V11, V12 and V18 of deterministic_audit, on Databricks.

Run from the owner's machine, with any dataset loaded:
    uv run pytest tests/integration/test_measuring.py

One real `auditor audit` runs with three temporary views in place, and most tests read what it
left behind. Queries return counts, never values, so a failure can't print data.
"""

import json
import re
import subprocess
import sys
from collections.abc import Iterator
from dataclasses import dataclass

import pytest
from detector_cases import CPF, CPF_TEXTS, DEMO, DOTTED, NOT_CPFS, NOT_PHONES, PHONE_TEXTS

from auditor.adapters.databricks.profiler import DatabricksProfiler
from auditor.adapters.databricks.protection import DatabricksProtection
from auditor.adapters.databricks.sql_runner import QueryFailed, SqlRunner
from auditor.cli import build_report
from auditor.config import CATALOG, ROOT, Settings
from auditor.core.br_numbers import cpf_check_digits
from auditor.core.contract import Contract, load_contract
from auditor.core.detectors import count_cpfs, count_phones, find_identifiers, is_cpf
from auditor.core.models import ColumnInfo, ColumnProfile, ColumnProtection, TableRef
from auditor.datagen.generate import generate

pytestmark = pytest.mark.filterwarnings("ignore::DeprecationWarning")

CONTRACT = load_contract(ROOT / "contracts" / "cadunico.yaml")
PESSOAS = TableRef(schema_name=f"{CATALOG}.silver", table="pessoas")
SAVED = [
    "audit.runs",
    "audit.column_inventory",
    "audit.profiles",
    "audit.table_coverage",
    "gold.review_queue",
]

VIEWS = {
    # REVIEW: this error quotes a CPF, so it tests both "not checked" and that nothing leaks.
    "silver.teste_falha": "SELECT CAST(concat('x', cpf) AS INT) AS numero FROM silver.pessoas",
    "silver.teste_hashes": "SELECT md5(cpf) AS h_md5, sha1(cpf) AS h_sha1, "
    "sha2(cpf, 256) AS h_sha256, upper(md5(cpf)) AS h_upper, cpf_hash AS h_hmac "
    "FROM vault.cpf_tokens LIMIT 100",
    # Groups of 10, 9 and, with a missing CEP, 3.
    "gold.teste_grupos": "SELECT * FROM VALUES ('a', 'x', 6), ('a', 'x', 4), ('b', 'x', 9), "
    "(NULL, 'x', 1), (NULL, 'x', 2) AS t(cep, sexo, qtd)",
}


@dataclass
class Audit:
    """One run of the command: its ID, everything it printed, and its report."""

    run_id: str
    printed: str
    report: str


@pytest.fixture(scope="module")
def audit(owner: SqlRunner) -> Iterator[Audit]:
    try:
        for name, query in VIEWS.items():
            owner.run(
                f"CREATE OR REPLACE VIEW {name} COMMENT 'SYNTHETIC DATA ONLY. Test.' AS {query}",
                f"create {name}",
            )
        # A separate process, so that everything it prints is caught, tracebacks included.
        code = "from auditor.cli import main; main()"
        result = subprocess.run(
            [sys.executable, "-c", code, "audit"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
            timeout=300,
        )
        run_id = owner.scalar(
            "SELECT run_id FROM audit.runs ORDER BY started_at DESC LIMIT 1", "find the run"
        )
        assert result.returncode == 0
        yield Audit(run_id, result.stdout + result.stderr, build_report(owner))
    finally:
        for name in VIEWS:
            owner.run(f"DROP VIEW IF EXISTS {name}", f"drop {name}")
        # The findings about the test views are the only ones removed.
        owner.run(
            "DELETE FROM gold.review_queue WHERE contains(table_name, '.teste_')", "clean the queue"
        )


def saved_profile(owner: SqlRunner, audit: Audit, table: str, column: str) -> ColumnProfile:
    """Read one column's saved measurements back into the model."""
    text = owner.scalar(
        "SELECT measurements FROM audit.profiles "
        "WHERE run_id = :run_id AND table_name = :table AND column_name = :column",
        f"read the profile of {table}.{column}",
        run_id=audit.run_id,
        table=f"{CATALOG}.{table}",
        column=column,
    )
    return ColumnProfile.model_validate({"column": column, **json.loads(text)})


def rows_with_a_cpf(owner: SqlRunner, source: str) -> int:
    """Count the rows that hold any CPF of the vault, with or without punctuation."""
    dotted = "regexp_replace(cpf, '(...)(...)(...)(..)', '$1.$2.$3-$4')"
    return owner.count(
        f"SELECT count(*) FROM (SELECT to_json(struct(*)) AS line FROM {source}) "
        f"JOIN vault.cpf_tokens ON contains(line, cpf) OR contains(line, {dotted})",
        f"search {source}",
    )


def test_v2_no_cpf_in_the_audit_tables(owner: SqlRunner, audit: Audit) -> None:
    # The search must be able to find one, or finding none would prove nothing.
    dotted = "regexp_replace(cpf, '(...)(...)(...)(..)', '$1.$2.$3-$4')"
    for text in ("cpf", dotted):
        planted = f"(SELECT concat('CPF ', {text}, '.') AS note FROM vault.cpf_tokens LIMIT 1)"
        assert rows_with_a_cpf(owner, planted) == 1
    for table in SAVED:
        assert owner.count(f"SELECT count(*) FROM {table}", f"count {table}") > 0
        assert rows_with_a_cpf(owner, table) == 0


def test_v2_no_cpf_in_the_output_or_the_report(owner: SqlRunner, audit: Audit) -> None:
    name = owner.scalar("SELECT max(_source_file) FROM bronze.pessoas", "find the dataset")
    found = re.fullmatch(r"synthetic_pessoas_s(\d+)_n(\d+)\.csv", name)
    assert found
    people = generate(int(found[1]), int(found[2]))["pessoas"]
    assert "## Tables not checked" in audit.report and "teste_falha" in audit.report
    printed = (audit.printed + audit.report).replace(".", "").replace("-", "")
    assert "silverpessoas: checked" in printed
    assert sum(person["cpf"] in printed for person in people) == 0


def test_v5_a_masked_column_is_measured_unmasked(owner: SqlRunner, audit: Audit) -> None:
    for table, column in [("pessoas", "raca_cor"), ("atendimentos", "obs")]:
        in_bronze = owner.count(
            f"SELECT count(DISTINCT {column}) FROM bronze.{table}", f"count {column} in Bronze"
        )
        profile = saved_profile(owner, audit, f"silver.{table}", column)
        assert profile.distinct_count == in_bronze > 1


def test_v5_a_mask_that_applies_to_the_profiler_stops_the_table(
    owner: SqlRunner, restricted: SqlRunner, settings: Settings
) -> None:
    protections = {PESSOAS: DatabricksProtection(owner).get_protection(PESSOAS)}
    columns = [
        ColumnInfo(table=PESSOAS, name=name, data_type="string") for name in protections[PESSOAS]
    ]
    grants = ["USE SCHEMA ON SCHEMA silver", "SELECT ON TABLE silver.pessoas"]
    try:
        for grant in grants:
            owner.run(f"GRANT {grant} TO `{settings.restricted_client_id}`", "grant")
        with pytest.raises(QueryFailed, match="HIDDEN_BY_MASK"):
            DatabricksProfiler(restricted, CONTRACT, columns, protections).profile_table(
                PESSOAS, "test"
            )
    finally:
        for grant in grants:
            owner.run(f"REVOKE {grant} FROM `{settings.restricted_client_id}`", "revoke")


def test_v9_sql_accepts_the_same_check_digits_as_python(owner: SqlRunner) -> None:
    """For each 9 digits, try all 100 endings. Only the first 9 digits are ever sent."""
    bases = ["000000000", "000000001", "111111111", "999999999", "100000000"]
    bases += [f"{number * 7919 % 10**9:09d}" for number in range(1, 200, 5)]
    rows = owner.run(
        "SELECT base, shift, concat_ws(',', sort_array(collect_list(ending))) FROM ("
        "  SELECT base, shift, lpad(CAST(n AS STRING), 2, '0') AS ending"
        "  FROM (SELECT explode(from_json(:bases, 'ARRAY<STRING>')) AS base)"
        "  CROSS JOIN (SELECT explode(array(0, 1)) AS shift)"
        "  CROSS JOIN (SELECT explode(sequence(0, 99)) AS n)"
        ") WHERE audit.cpf_is_valid(concat(base, ending), shift) GROUP BY base, shift",
        "try every ending",
        bases=json.dumps(bases),
    )
    accepted = {(base, int(shift)): endings for base, shift, endings in rows}
    expected = {(base, shift): cpf_check_digits(base, shift) for base in bases for shift in (0, 1)}
    # These would end in the same digit repeated 11 times, which is never valid.
    repeated = {key for key, ending in expected.items() if len(set(key[0] + ending)) == 1}
    assert accepted == {key: end for key, end in expected.items() if key not in repeated}
    assert repeated


def test_v9_sql_and_python_agree_on_every_case(owner: SqlRunner) -> None:
    cases = [CPF, DOTTED, *NOT_CPFS, *CPF_TEXTS, *PHONE_TEXTS, *NOT_PHONES]
    rows = owner.run(
        "SELECT position, audit.cpf_is_valid(text, 1), audit.cpf_candidates(text), "
        "audit.cpf_count(text, 1), audit.phone_count(text) "
        "FROM (SELECT posexplode(from_json(:cases, 'ARRAY<STRING>')) AS (position, text)) "
        "ORDER BY position",
        "run the cases",
        cases=json.dumps(cases),
    )
    in_sql = [(row[1] == "true", int(row[2]), int(row[3]), int(row[4])) for row in rows]
    in_python = [(is_cpf(c, DEMO), *count_cpfs(c, DEMO), count_phones(c)) for c in cases]
    assert in_sql == in_python


def test_a_shape_keeps_no_letter_or_digit(owner: SqlRunner) -> None:
    texts = {
        "F32.1": "A99.9",
        "Não é": "AAA A",
        "12/2025": "99/9999",
        "日本٣½Ⅷ": "AA999",
        "€5": "?9",
    }
    rows = owner.run(
        "SELECT audit.char_shape(text) FROM "
        "(SELECT posexplode(from_json(:texts, 'ARRAY<STRING>')) AS (position, text)) "
        "ORDER BY position",
        "shape",
        texts=json.dumps(list(texts)),
    )
    assert [row[0] for row in rows] == list(texts.values())


def test_v11_plain_hashes_match_and_keyed_ones_do_not(owner: SqlRunner, audit: Audit) -> None:
    for column in ("h_md5", "h_sha1", "h_sha256", "h_upper"):
        profile = saved_profile(owner, audit, "silver.teste_hashes", column)
        assert profile.detector_matches["cpf_hash"] == 100, column
        assert "cpf_hash" in find_identifiers(profile)
    keyed = saved_profile(owner, audit, "silver.teste_hashes", "h_hmac")
    assert keyed.detector_matches["cpf_hash"] == 0


@pytest.mark.parametrize(
    ("where", "smallest"),
    [("cep = 'a'", 10), ("cep IS NOT NULL", 9), ("true", 3)],
)
def test_v12_the_smallest_group(owner: SqlRunner, audit: Audit, where: str, smallest: int) -> None:
    """A missing CEP is a group of its own, and rows of one group are added up."""
    quasi = {
        "classification": "quasi_identificador",
        "purpose": "teste",
        "legal_basis": "LGPD-art7-III",
        "allowed_layers": ["gold"],
    }
    count = {**quasi, "classification": "nao_pessoal", "legal_basis": "nao_aplicavel"}
    name = f"teste_grupos_{smallest}"
    contract = Contract.model_validate(
        {
            "contract_id": "teste",
            "version": "1.0.0",
            "owner": "teste",
            "platform": "databricks",
            "layers": {"gold": f"{CATALOG}.gold"},
            "tables": {
                name: {
                    "gold_rule": {"min_group_size": 10, "count_column": "qtd"},
                    "columns": {"cep": quasi, "sexo": quasi, "qtd": count},
                }
            },
        }
    )
    table = TableRef(schema_name=f"{CATALOG}.gold", table=name)
    columns = [ColumnInfo(table=table, name=c, data_type="string") for c in ("cep", "sexo", "qtd")]
    protections: dict[TableRef, dict[str, ColumnProtection]] = {table: {}}
    try:
        owner.run(
            f"CREATE OR REPLACE VIEW gold.{name} COMMENT 'SYNTHETIC DATA ONLY. Test.' "
            f"AS SELECT * FROM gold.teste_grupos WHERE {where}",
            "create the groups",
        )
        profiler = DatabricksProfiler(owner, contract, columns, protections)
        assert profiler.profile_table(table, "test").smallest_group == smallest
    finally:
        owner.run(f"DROP VIEW IF EXISTS gold.{name}", "drop the groups")


def test_v18_a_failed_table_is_not_checked_and_the_others_are(
    owner: SqlRunner, audit: Audit
) -> None:
    rows = owner.run(
        "SELECT table_name, checked, error_class FROM audit.table_coverage WHERE run_id = :run_id",
        "read the coverage",
        run_id=audit.run_id,
    )
    failed = {name: error for name, checked, error in rows if checked != "true"}
    assert failed == {f"{CATALOG}.silver.teste_falha": "CAST_INVALID_INPUT"}
    measured = {name.removeprefix(f"{CATALOG}.") for name, checked, _ in rows if checked == "true"}
    assert measured >= {
        "silver.pessoas",
        "silver.familias",
        "silver.atendimentos",
        "gold.perfil_territorial",
        "gold.resumo_faixa_etaria",
    }
    status = owner.scalar(
        "SELECT status FROM audit.runs WHERE run_id = :run_id AND finished_at IS NOT NULL",
        "read the status",
        run_id=audit.run_id,
    )
    assert status == "completed_with_gaps"
    assert "teste_falha: NOT CHECKED, CAST_INVALID_INPUT" in audit.printed
