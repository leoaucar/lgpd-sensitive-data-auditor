"""The list of right answers is complete and agrees with the contract (R11)."""

from pathlib import Path
from typing import Any

import yaml

from auditor.core.contract import load_contract
from auditor.core.models import FindingType

ROOT = Path(__file__).resolve().parents[2]
CONTRACT = load_contract(ROOT / "contracts" / "cadunico.yaml")
TRUTH = yaml.safe_load((ROOT / "eval" / "ground_truth.yaml").read_text(encoding="utf-8"))
CASES: dict[str, dict[str, Any]] = {case["id"]: case for case in TRUTH["cases"]}


def test_every_case_of_the_spec_is_listed_once() -> None:
    assert [case["id"] for case in TRUTH["cases"]] == [
        *(f"P{n}" for n in range(1, 9)),
        *(f"D{n}" for n in range(1, 4)),
    ]
    assert TRUTH["contract_id"] == CONTRACT.contract_id


def test_problems_have_a_known_finding_type_and_decoys_have_none() -> None:
    for case_id, case in CASES.items():
        if case_id.startswith("P"):
            FindingType(case["expected_finding"])
        else:
            assert case["expected_finding"] is None


def test_each_case_is_possible_under_the_contract() -> None:
    """A contract edit could make a planted problem disappear without anyone noticing."""
    for case in CASES.values():
        table = CONTRACT.tables[case["table"]]
        rule = table.columns.get(case["column"])
        match case["expected_finding"]:
            case "wrong_layer":
                assert rule and case["layer"] not in rule.allowed_layers
            case "unprotected":
                assert rule and rule.protection[case["layer"]]
            case "stale_declaration":
                assert rule and case["layer"] in rule.allowed_layers
            case "undeclared":
                assert rule is None or rule.contains == []
            case "too_identifiable":
                assert table.gold_rule
                quasi = [n for n, c in table.columns.items() if "quasi" in c.classification]
                assert case["column"] == "+".join(sorted(quasi))
