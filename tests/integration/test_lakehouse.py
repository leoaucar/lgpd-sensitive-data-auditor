"""Checks V8 and V11 to V18 on Databricks, as the owner and as the restricted identity.

Run from the owner's machine:  uv run pytest tests/integration
Set AUDITOR_PEOPLE=10000 to use the full size. The default is 500, to save the daily quota.

Queries return counts, never values, so a failure can't print data.
"""

import os
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

from auditor.adapters.databricks.lakehouse import AFTER_BRONZE, BRONZE, SECRET_KEY, SECRET_SCOPE
from auditor.adapters.databricks.sql_runner import (
    QueryFailed,
    SqlRunner,
    owner_client,
    restricted_client,
)
from auditor.cli import load, write_dataset
from auditor.config import CATALOG, ROOT, Settings, load_settings
from auditor.core.contract import load_contract

SEED = 42
PEOPLE = int(os.environ.get("AUDITOR_PEOPLE", "500"))
CONTRACT = load_contract(ROOT / "contracts" / "cadunico.yaml")
TABLES = [table for step in [BRONZE, *AFTER_BRONZE] for table in step]
TOKEN = f"lower(hex(hmac(secret('{SECRET_SCOPE}', '{SECRET_KEY}'), cpf)))"

pytestmark = pytest.mark.filterwarnings("ignore::DeprecationWarning")


@dataclass
class TwoLoads:
    """What two loads in a row left behind, with a tag and a mask added by hand in between."""

    first: dict[str, int]
    second: dict[str, int]
    tokens_before: str
    tokens_after: str
    hand_tag: int
    hand_mask: int


@pytest.fixture(scope="session")
def settings() -> Settings:
    return load_settings(google=False)


@pytest.fixture(scope="session")
def owner(settings: Settings) -> SqlRunner:
    return SqlRunner(owner_client(settings), settings.warehouse_id)


@pytest.fixture(scope="session")
def restricted(settings: Settings) -> SqlRunner:
    return SqlRunner(restricted_client(settings), settings.warehouse_id)


@pytest.fixture(scope="session", autouse=True)
def loads(owner: SqlRunner, tmp_path_factory: pytest.TempPathFactory) -> Iterator[TwoLoads]:
    folder: Path = tmp_path_factory.mktemp("data")
    write_dataset(SEED, PEOPLE, folder)
    fingerprint = "SELECT bit_xor(xxhash64(id_pessoa, cpf_hash)) FROM silver.pessoas"

    first = load(SEED, PEOPLE, folder, "bucket")
    before = owner.scalar(fingerprint, "fingerprint tokens")
    try:
        # sexo has no mask in the starting setup, so this one can only come from here.
        owner.run("ALTER TABLE silver.pessoas ALTER COLUMN sexo SET MASK audit.mask_text", "mask")
        owner.run(
            "ALTER TABLE silver.pessoas ALTER COLUMN sexo SET TAGS ('revisado' = 'sim')", "tag"
        )
        second = load(SEED, PEOPLE, folder, "bucket")
        yield TwoLoads(
            first=first,
            second=second,
            tokens_before=before,
            tokens_after=owner.scalar(fingerprint, "fingerprint tokens"),
            hand_tag=tags(owner, "silver").get("pessoas.sexo", {}).get("revisado") == "sim",
            hand_mask="pessoas.sexo" in masks(owner, "silver"),
        )
    finally:
        owner.run("ALTER TABLE silver.pessoas ALTER COLUMN sexo DROP MASK", "undo mask")
        owner.run("ALTER TABLE silver.pessoas ALTER COLUMN sexo UNSET TAGS ('revisado')", "undo")


def tags(owner: SqlRunner, schema: str) -> dict[str, dict[str, str]]:
    """Return the tags of each column, as `table.column`."""
    rows = owner.run(
        "SELECT table_name, column_name, tag_name, tag_value FROM information_schema.column_tags "
        "WHERE schema_name = :schema",
        "read tags",
        schema=schema,
    )
    found: dict[str, dict[str, str]] = {}
    for table, column, name, value in rows:
        found.setdefault(f"{table}.{column}", {})[name] = value
    return found


def masks(owner: SqlRunner, schema: str) -> set[str]:
    """Return every masked column, as `table.column`."""
    rows = owner.run(
        "SELECT table_name, column_name FROM information_schema.column_masks "
        "WHERE table_schema = :schema",
        "read masks",
        schema=schema,
    )
    return {f"{table}.{column}" for table, column in rows}


def protected_by_contract(layer: str, protection: str) -> dict[str, str]:
    """Return the columns the contract wants protected, with their classification."""
    return {
        f"{table}.{column}": rule.classification.value
        for table, table_rule in CONTRACT.tables.items()
        for column, rule in table_rule.columns.items()
        if protection in rule.protection.get(layer, [])
    }


def test_v8_the_catalog_and_every_table_say_synthetic(owner: SqlRunner) -> None:
    catalogs = owner.count(
        "SELECT count(*) FROM information_schema.catalogs "
        "WHERE catalog_name = :catalog AND comment LIKE '%SYNTHETIC%'",
        "catalog comment",
        catalog=CATALOG,
    )
    rows = owner.run(
        "SELECT concat(table_schema, '.', table_name) FROM information_schema.tables "
        "WHERE comment LIKE '%SYNTHETIC%'",
        "table comments",
    )
    assert catalogs == 1
    assert {row[0] for row in rows} >= set(TABLES)


def test_v11_a_second_load_changes_no_row_count(loads: TwoLoads) -> None:
    assert loads.first == loads.second
    assert loads.first["bronze.pessoas"] == PEOPLE
    assert set(loads.first) == set(TABLES)


def test_v12_bronze_personal_columns_are_tagged(owner: SqlRunner) -> None:
    found = {column: names.get("lgpd_class") for column, names in tags(owner, "bronze").items()}
    assert found == protected_by_contract("bronze", "tag")


def test_silver_follows_the_contract_except_where_planted(owner: SqlRunner) -> None:
    planted = {"pessoas.deficiencia", "familias.telefone_contato"}  # P1 and P7
    expected = protected_by_contract("silver", "tag")
    found = {column: names["lgpd_class"] for column, names in tags(owner, "silver").items()}
    assert found == {column: tag for column, tag in expected.items() if column not in planted}
    by_hand = {"pessoas.sexo"}
    wanted = set(protected_by_contract("silver", "mask"))
    assert masks(owner, "silver") - by_hand == wanted - planted


def test_v13_tokens_are_keyed_and_stable(owner: SqlRunner, loads: TwoLoads) -> None:
    plain = owner.count(
        "SELECT count(*) FROM silver.pessoas WHERE cpf_hash IN "
        "(md5(cpf), sha1(cpf), sha2(cpf, 224), sha2(cpf, 256), sha2(cpf, 384), sha2(cpf, 512))",
        "compare with plain hashes",
    )
    linked = owner.count(
        "SELECT count(*) FROM silver.pessoas p JOIN vault.cpf_tokens v "
        "ON p.cpf_hash = v.cpf_hash AND p.cpf = v.cpf",
        "join with the vault",
    )
    distinct = owner.count("SELECT count(DISTINCT cpf_hash) FROM vault.cpf_tokens", "count tokens")
    assert plain == 0
    assert linked == distinct == PEOPLE
    assert loads.tokens_before == loads.tokens_after


def test_v14_a_tag_and_a_mask_added_by_hand_survive_a_load(loads: TwoLoads) -> None:
    assert loads.hand_tag
    assert loads.hand_mask


def test_v15_the_mask_hides_race_from_everyone_but_the_owner(
    owner: SqlRunner, restricted: SqlRunner, settings: Settings
) -> None:
    masked = "SELECT count_if(raca_cor = '***'), count(raca_cor) FROM silver.pessoas"
    hidden, total = map(int, owner.run(masked, "read as owner")[0])
    assert hidden == 0 and total > 0

    grants = ["USE SCHEMA ON SCHEMA silver", "SELECT ON TABLE silver.pessoas"]
    try:
        for grant in grants:
            owner.run(f"GRANT {grant} TO `{settings.restricted_client_id}`", "grant")
        hidden, seen = map(int, restricted.run(masked, "read as restricted")[0])
    finally:
        for grant in grants:
            owner.run(f"REVOKE {grant} FROM `{settings.restricted_client_id}`", "revoke")
    assert hidden == seen > 0


def test_v16_no_small_group_in_the_compliant_table(owner: SqlRunner) -> None:
    rows, smallest = map(
        int,
        owner.run(
            "SELECT count(*), min(qtd_pessoas) FROM gold.resumo_faixa_etaria", "smallest group"
        )[0],
    )
    assert rows > 0
    assert smallest >= 10


def test_v17_the_restricted_identity_is_refused(
    owner: SqlRunner, restricted: SqlRunner, settings: Settings
) -> None:
    # Proves the login and the warehouse work, so a refusal below is really about permissions.
    assert restricted.scalar("SELECT session_user()", "log in") == settings.restricted_client_id

    landing = f"read_files('/Volumes/{CATALOG}/bronze/landing/', format => 'csv')"
    for source in [*TABLES, landing]:
        assert owner.count(f"SELECT count(*) FROM {source}", f"owner reads {source}") > 0
        with pytest.raises(QueryFailed) as refused:
            restricted.count(f"SELECT count(*) FROM {source}", f"restricted reads {source}")
        permission_errors = ("INSUFFICIENT_PERMISSIONS", "PERMISSION_DENIED")
        assert refused.value.error_class.startswith(permission_errors), str(refused.value)

    key = f"SELECT secret('{SECRET_SCOPE}', '{SECRET_KEY}') IS NOT NULL"
    assert owner.scalar(key, "owner uses the key") == "true"
    with pytest.raises(QueryFailed) as refused:
        restricted.scalar(key, "restricted uses the key")
    assert refused.value.error_class.startswith("INVALID_SECRET_LOOKUP"), str(refused.value)


def test_v18_every_planted_case_and_decoy_is_present(owner: SqlRunner) -> None:
    people = dict(
        zip(
            ["rows", "p1", "p2", "p4", "p6", "d1"],
            map(
                int,
                owner.run(
                    "SELECT count(*), count(deficiencia), count(cpf), count_if(campo_07 = cpf), "
                    f"count_if(cpf_sha256 = sha2(cpf, 256)), count_if(cpf_hash = {TOKEN}) "
                    "FROM silver.pessoas",
                    "planted in pessoas",
                )[0],
            ),
            strict=True,
        )
    )
    assert set(people.values()) == {PEOPLE}
    assert "pessoas.deficiencia" not in tags(owner, "silver")
    assert "pessoas.deficiencia" not in masks(owner, "silver")

    visits, cpfs, phones, health_codes, protocols, own_cpf, units = map(
        int,
        owner.run(
            "SELECT count(*), "
            "count_if(contains(translate(a.obs, '.-', ''), p.cpf)), "
            "count_if(a.obs RLIKE '[(]23[)] 9[0-9]{4}-[0-9]{4}'), "
            "count_if(a.cod_ref RLIKE '^[A-Z][0-9]{2}[.][0-9]$'), "
            "count_if(a.protocolo RLIKE '^[0-9]{11}$'), "
            "count_if(a.protocolo = p.cpf), "
            "count_if(a.cod_equipamento RLIKE '^[A-Z][0-9]{2}[.][0-9]$') "
            "FROM silver.atendimentos a JOIN silver.pessoas p USING (id_pessoa)",
            "planted in atendimentos",
        )[0],
    )
    assert cpfs >= 5 and phones >= 5  # P3
    assert visits == health_codes == protocols == units == PEOPLE * 3 // 2  # P8, D2, D3
    assert own_cpf == 0

    smallest = owner.count("SELECT min(qtd_pessoas) FROM gold.perfil_territorial", "P5")
    phone_columns = owner.count(
        "SELECT count(*) FROM information_schema.columns WHERE column_name = 'telefone_contato'",
        "P7",
    )
    assert smallest == 1
    assert phone_columns == 0
