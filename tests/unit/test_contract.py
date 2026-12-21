"""Contracts load, and broken ones are refused with the file and field named (R12, R13)."""

from pathlib import Path

import pytest

from auditor.core.contract import Classification, ContractError, load_contract, load_contracts

ROOT = Path(__file__).resolve().parents[2]
DEMO = ROOT / "contracts" / "cadunico.yaml"
LIBRARY = ROOT / "tests" / "fixtures" / "contracts" / "biblioteca.yaml"


def test_every_contract_in_the_repo_loads() -> None:
    assert list(load_contracts(DEMO.parent)) == ["cadunico_demo"]


def test_a_contract_for_another_platform_loads() -> None:
    demo, library = load_contract(DEMO), load_contract(LIBRARY)
    assert library.contract_id != demo.contract_id
    assert library.platform != demo.platform
    assert not set(library.layers) & set(demo.layers)


def test_the_cpf_offset_is_off_unless_declared() -> None:
    assert load_contract(DEMO).cpf_check_digit_offset == 1
    assert load_contract(LIBRARY).cpf_check_digit_offset == 0


def test_cpf_is_personal_and_race_and_disability_are_sensitive() -> None:
    columns = load_contract(DEMO).tables["pessoas"].columns
    assert columns["cpf"].classification == Classification.IDENTIFICADOR
    assert columns["raca_cor"].classification == Classification.SENSIVEL
    assert columns["deficiencia"].classification == Classification.SENSIVEL


def test_planted_and_decoy_columns_stay_out_of_the_contract() -> None:
    tables = load_contract(DEMO).tables
    assert "campo_07" not in tables["pessoas"].columns
    assert not {"cod_ref", "protocolo", "cod_equipamento"} & set(tables["atendimentos"].columns)
    assert tables["atendimentos"].columns["obs"].contains == []


@pytest.mark.parametrize(
    ("old", "new", "field"),
    [
        ("classification: quasi", "clasification: quasi", "columns.bairro.clasification"),
        ("classification: quasi_identificador", "classification: x", "bairro.classification"),
        ("purpose: Identificar o leitor (ilustrativo)", "purpose: ''", "columns.cpf.purpose"),
        ("        legal_basis: LGPD-art7-V\n", "", "columns.cpf.legal_basis"),
        ("legal_basis: LGPD-art7-V\n", "legal_basis: LGPD-art11-I\n", "columns.cpf.legal_basis"),
        ("allowed_layers: [entrada]", "allowed_layers: [silver]", "columns.cpf.allowed_layers"),
        ("allowed_layers: [entrada]", "allowed_layers: []", "columns.cpf.allowed_layers"),
        ("contains: [cpf]", "contains: [rg]", "columns.cpf.contains"),
        ("{publicado: [tag]}", "{silver: [tag]}", "columns.bairro.protection"),
        ("version: 0.1.0", "version: one", "version"),
        (
            "  leitores:\n",
            "  leitores:\n    gold_rule: {min_group_size: 10, count_column: qtd}\n",
            "leitores.gold_rule.count_column",
        ),
    ],
)
def test_a_broken_contract_names_the_file_and_field(
    tmp_path: Path, old: str, new: str, field: str
) -> None:
    text = LIBRARY.read_text(encoding="utf-8")
    assert old in text
    broken = tmp_path / "broken.yaml"
    broken.write_text(text.replace(old, new, 1), encoding="utf-8")
    with pytest.raises(ContractError) as caught:
        load_contract(broken)
    assert "broken.yaml" in str(caught.value)
    assert field in str(caught.value)


@pytest.mark.parametrize("text", ["tables: [", "", "just text"])
def test_a_file_that_is_not_a_contract_is_refused(tmp_path: Path, text: str) -> None:
    broken = tmp_path / "broken.yaml"
    broken.write_text(text, encoding="utf-8")
    with pytest.raises(ContractError, match=r"broken\.yaml"):
        load_contract(broken)


def test_two_files_cannot_share_a_contract_id(tmp_path: Path) -> None:
    for name in ("a.yaml", "b.yaml"):
        (tmp_path / name).write_text(LIBRARY.read_text(encoding="utf-8"), encoding="utf-8")
    with pytest.raises(ContractError, match=r"b\.yaml: contract_id"):
        load_contracts(tmp_path)
