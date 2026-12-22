"""The five finding types (V13 and V14), and what every finding must cite (part of V15).

Each test starts from a world that follows the contract, and breaks one thing.
"""

import ast
from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import ValidationError

from auditor.config import ROOT
from auditor.core.contract import Contract, load_contract
from auditor.core.models import (
    ColumnInfo,
    ColumnProfile,
    ColumnProtection,
    Finding,
    FindingType,
    Identifier,
    TableProfile,
    TableRef,
)
from auditor.core.rules import evaluate, load_articles

ARTICLES = load_articles(ROOT / "policy" / "rule_article_map.yaml")
RUN = "run-1"
PEOPLE = TableRef(schema_name="demo.silver", table="pessoas")
SUMMARY = TableRef(schema_name="demo.gold", table="resumo")


def rule(classification: str, layers: list[str], **more: Any) -> dict[str, Any]:
    basis = {"sensivel": "LGPD-art11-II-b", "nao_pessoal": "nao_aplicavel"}
    return {
        "classification": classification,
        "purpose": "teste",
        "legal_basis": basis.get(classification, "LGPD-art7-III"),
        "allowed_layers": layers,
        **more,
    }


CONTRACT = Contract.model_validate(
    {
        "contract_id": "teste",
        "version": "1.0.0",
        "owner": "teste",
        "platform": "teste",
        "layers": {"bronze": "demo.bronze", "silver": "demo.silver", "gold": "demo.gold"},
        "tables": {
            "pessoas": {
                "columns": {
                    "cpf": rule(
                        "pessoal_identificador",
                        ["bronze"],
                        contains=["cpf"],
                        protection={"bronze": ["tag"]},
                    ),
                    "token": rule(
                        "pessoal_pseudonimizado",
                        ["silver"],
                        contains=["cpf_hash"],
                        protection={"silver": ["tag", "hmac"]},
                    ),
                    "obs": rule(
                        "sensivel",
                        ["bronze", "silver"],
                        protection={"bronze": ["tag"], "silver": ["tag", "mask"]},
                    ),
                }
            },
            "resumo": {
                "gold_rule": {"min_group_size": 10, "count_column": "qtd"},
                "columns": {
                    "sexo": rule("quasi_identificador", ["gold"]),
                    "cep": rule("quasi_identificador", ["gold"]),
                    "qtd": rule("nao_pessoal", ["gold"]),
                },
            },
        },
    }
)


class World:
    """What a run found. It starts out following the contract."""

    def __init__(self) -> None:
        self.columns = {PEOPLE: ["token", "obs"], SUMMARY: ["cep", "qtd", "sexo"]}
        self.protection = {
            "token": ColumnProtection(tags={"lgpd_class": "pessoal_pseudonimizado"}),
            "obs": ColumnProtection(tags={"lgpd_class": "sensivel"}, mask_name="mask"),
        }
        self.matches: dict[str, dict[Identifier, int]] = {}
        self.smallest_group: int | None = 10
        self.failed: set[TableRef] = set()

    def evaluate(self) -> list[Finding]:
        columns = [
            ColumnInfo(table=table, name=name, data_type="string")
            for table, names in self.columns.items()
            for name in names
        ]
        profiles = {
            table: TableProfile(
                profile_id=f"{RUN}/{table.full_name}",
                run_id=RUN,
                table=table,
                row_count=100,
                columns=[self._profile(name) for name in names],
                smallest_group=self.smallest_group if table == SUMMARY else None,
            )
            for table, names in self.columns.items()
            if table not in self.failed
        }
        protections = {table: self.protection for table in self.columns}
        return evaluate(CONTRACT, columns, protections, profiles, ARTICLES, RUN)

    def _profile(self, name: str) -> ColumnProfile:
        matches = self.matches.get(name, {})
        return ColumnProfile(
            column=name,
            null_count=0,
            distinct_count=100,
            max_length=60 if name == "obs" else 11,
            detector_candidates=dict.fromkeys(matches, 100),
            detector_matches=matches,
        )


def kinds(findings: list[Finding]) -> list[tuple[str, FindingType]]:
    return [(finding.column, finding.finding_type) for finding in findings]


def test_a_world_that_follows_the_contract_has_no_findings() -> None:
    assert World().evaluate() == []


def test_undeclared_in_a_column_the_contract_does_not_have() -> None:
    world = World()
    world.columns[PEOPLE].append("campo_07")
    assert world.evaluate() == []  # an unknown column with nothing detected is not a finding
    world.matches["campo_07"] = {"cpf": 100}
    [finding] = world.evaluate()
    assert kinds([finding]) == [("campo_07", FindingType.UNDECLARED)]
    assert finding.contract_ref == "tables.pessoas"
    assert finding.article_id == "LGPD-art6-I"


def test_undeclared_inside_a_declared_column() -> None:
    world = World()
    world.matches["obs"] = {"cpf": 4, "phone": 4}
    assert world.evaluate() == []
    world.matches["obs"] = {"cpf": 31, "phone": 29}
    [finding] = world.evaluate()
    assert kinds([finding]) == [("obs", FindingType.UNDECLARED)]
    assert "cpf: 31 of 100; phone: 29 of 100" in finding.summary
    assert finding.kinds == ["cpf", "phone"]


def test_undeclared_in_a_table_the_contract_does_not_have() -> None:
    world = World()
    world.columns[TableRef(schema_name="demo.silver", table="copia")] = ["x"]
    world.matches["x"] = {"cpf": 100}
    [finding] = world.evaluate()
    assert (finding.finding_type, finding.contract_ref) == (
        FindingType.UNDECLARED,
        "layers.silver",
    )


@pytest.mark.parametrize(
    "protection",
    [
        ColumnProtection(),
        ColumnProtection(tags={"lgpd_class": "sensivel"}),
        ColumnProtection(mask_name="mask"),
        ColumnProtection(tags={"lgpd_class": "pessoal"}, mask_name="mask"),
        ColumnProtection(tags={"outra": "sensivel"}, mask_name="mask"),
    ],
)
def test_unprotected_without_the_right_tag_and_mask(protection: ColumnProtection) -> None:
    world = World()
    world.protection["obs"] = protection
    [finding] = world.evaluate()  # one finding, even if both are missing
    assert kinds([finding]) == [("obs", FindingType.UNPROTECTED)]
    assert finding.article_id == "LGPD-art46"
    assert finding.kinds == []


def test_unprotected_when_the_hash_has_no_key() -> None:
    world = World()
    world.matches["token"] = {"cpf_hash": 79}
    assert world.evaluate() == []
    world.matches["token"] = {"cpf_hash": 100}
    [finding] = world.evaluate()
    assert kinds([finding]) == [("token", FindingType.UNPROTECTED)]
    assert finding.article_id == "LGPD-art46+LGPD-art13-par4"
    assert finding.kinds == ["cpf_hash"]


def test_wrong_layer_wins_over_unprotected_and_undeclared() -> None:
    world = World()
    world.columns[PEOPLE].append("cpf")
    world.matches["cpf"] = {"cpf": 100, "cpf_hash": 100}  # no tag either
    [finding] = world.evaluate()
    assert kinds([finding]) == [("cpf", FindingType.WRONG_LAYER)]
    assert finding.article_id == "LGPD-art6-III"


@pytest.mark.parametrize(("smallest", "flagged"), [(9, True), (10, False), (None, False)])
def test_too_identifiable_under_the_minimum(smallest: int | None, flagged: bool) -> None:
    world = World()
    world.smallest_group = smallest
    expected = [("cep+sexo", FindingType.TOO_IDENTIFIABLE)] if flagged else []
    assert kinds(world.evaluate()) == expected


def test_stale_declaration_points_to_the_inventory() -> None:
    world = World()
    world.columns[PEOPLE].remove("obs")
    [finding] = world.evaluate()  # the missing `cpf` is fine: it is only declared in Bronze
    assert kinds([finding]) == [("obs", FindingType.STALE_DECLARATION)]
    assert (finding.profile_id, finding.inventory_run_id) == (None, RUN)
    assert finding.article_id == "LGPD-art37"


def test_a_table_that_was_not_measured_is_judged_only_by_its_inventory() -> None:
    world = World()
    world.failed = {PEOPLE, SUMMARY}
    world.columns[PEOPLE] = ["cpf", "token"]
    world.protection = {}
    world.matches["token"] = {"cpf": 100}
    findings = world.evaluate()
    assert kinds(findings) == [
        ("obs", FindingType.STALE_DECLARATION),
        ("cpf", FindingType.WRONG_LAYER),
    ]
    assert {finding.inventory_run_id for finding in findings} == {RUN}


def test_every_finding_cites_an_entry_an_article_and_evidence() -> None:
    world = World()
    world.columns[PEOPLE] = ["token", "cpf", "campo_07"]
    world.matches = {"token": {"cpf_hash": 100}, "campo_07": {"cpf": 100}}
    world.smallest_group = 1
    findings = world.evaluate()
    assert {finding.finding_type for finding in findings} == set(FindingType)
    known = {getattr(ARTICLES, name).article_id for name in type(ARTICLES).model_fields}
    for finding in findings:
        entry: Any = CONTRACT.model_dump()
        for key in finding.contract_ref.split("."):
            entry = entry[key]  # a KeyError here means the entry doesn't exist
        assert finding.article_id in known
        stale = finding.finding_type == FindingType.STALE_DECLARATION
        assert finding.inventory_run_id == (RUN if stale else None)
        assert finding.profile_id == (None if stale else f"{RUN}/{finding.table.full_name}")


def test_the_demo_contract_works_with_an_empty_lakehouse() -> None:
    contract = load_contract(ROOT / "contracts" / "cadunico.yaml")
    findings = evaluate(contract, [], {}, {}, ARTICLES, RUN)
    assert {finding.finding_type for finding in findings} == {FindingType.STALE_DECLARATION}


def test_a_mapping_without_one_kind_of_finding_is_refused(tmp_path: Path) -> None:
    content = yaml.safe_load((ROOT / "policy" / "rule_article_map.yaml").read_text("utf-8"))
    del content["wrong_layer"]
    path = tmp_path / "map.yaml"
    path.write_text(yaml.safe_dump(content), encoding="utf-8")
    with pytest.raises(ValidationError, match="wrong_layer"):
        load_articles(path)


def test_the_rules_never_read_the_ground_truth() -> None:
    for path in (ROOT / "src").rglob("*.py"):
        strings = [
            node.value
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
        ]
        assert path.name == "evaluation.py" or not any("ground_truth" in text for text in strings)
