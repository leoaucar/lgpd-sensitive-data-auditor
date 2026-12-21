"""The data contract: what each column holds, why, where it may be and how it is protected."""

from collections.abc import Iterator
from enum import StrEnum
from pathlib import Path
from typing import Literal, Self

import yaml
from pydantic import Field, ValidationError, model_validator

from auditor.core.models import Identifier, Model

Protection = Literal["tag", "mask", "hmac"]
NO_LEGAL_BASIS = "nao_aplicavel"


class Classification(StrEnum):
    """How sensitive a column is. The value is also the expected `lgpd_class` tag."""

    IDENTIFICADOR = "pessoal_identificador"
    PSEUDONIMIZADO = "pessoal_pseudonimizado"
    PESSOAL = "pessoal"
    QUASI_IDENTIFICADOR = "quasi_identificador"
    SENSIVEL = "sensivel"
    NAO_PESSOAL = "nao_pessoal"


class ContractError(Exception):
    """An invalid contract. The message names the file and each wrong field."""


class ColumnRule(Model):
    """What the contract says about one column."""

    classification: Classification
    purpose: str = Field(min_length=1)
    legal_basis: str = Field(pattern=r"^(LGPD-art(7|11)-[IVX]+(-[a-z])?|nao_aplicavel)$")
    allowed_layers: list[str] = Field(min_length=1)
    # REVIEW: classification says how sensitive a column is, `contains` says which identifiers
    # we expect in it. Free text can be declared sensitive and still not be allowed a CPF.
    contains: list[Identifier] = Field(default_factory=list)
    protection: dict[str, list[Protection]] = Field(default_factory=dict)


class GoldRule(Model):
    """The smallest group a table may show, and the column that counts people."""

    min_group_size: int = Field(ge=2)
    count_column: str


class TableRule(Model):
    """The declared columns of one table, in every layer where it exists."""

    columns: dict[str, ColumnRule] = Field(min_length=1)
    gold_rule: GoldRule | None = None


class Contract(Model):
    """One database's contract."""

    contract_id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    owner: str = Field(min_length=1)
    platform: str = Field(min_length=1)
    cpf_check_digit_offset: int = Field(default=0, ge=0, le=9)
    layers: dict[str, str] = Field(min_length=1)
    tables: dict[str, TableRule] = Field(min_length=1)

    @model_validator(mode="after")
    def _is_consistent(self) -> Self:
        problems = list(self._find_problems())
        if problems:
            raise ValueError("; ".join(problems))
        return self

    def _find_problems(self) -> Iterator[str]:
        """Check what a single field can't: names that must match another part of the file."""
        for table_name, table in self.tables.items():
            for column_name, column in table.columns.items():
                field = f"tables.{table_name}.columns.{column_name}"
                for layer in column.allowed_layers:
                    if layer not in self.layers:
                        yield f"{field}.allowed_layers: unknown layer '{layer}'"
                for layer in column.protection:
                    if layer not in column.allowed_layers:
                        yield f"{field}.protection: '{layer}' is not in allowed_layers"
                if not _basis_fits(column):
                    yield f"{field}.legal_basis: doesn't fit '{column.classification}'"

            rule = table.gold_rule
            if rule is None:
                continue
            field = f"tables.{table_name}.gold_rule"
            if rule.count_column not in table.columns:
                yield f"{field}.count_column: '{rule.count_column}' is not a declared column"
            classes = [column.classification for column in table.columns.values()]
            if Classification.QUASI_IDENTIFICADOR not in classes:
                yield f"{field}: the table has no quasi_identificador column to group by"


def _basis_fits(column: ColumnRule) -> bool:
    """Sensitive data needs a basis from art. 11, other personal data one from art. 7."""
    if column.classification == Classification.NAO_PESSOAL:
        return column.legal_basis == NO_LEGAL_BASIS
    article = "LGPD-art11-" if column.classification == Classification.SENSIVEL else "LGPD-art7-"
    return column.legal_basis.startswith(article)


# REVIEW: only the contract decides which columns these are. One that isn't classified as such
# is never part of a group, however identifying it is.
def quasi_identifiers(rule: TableRule) -> list[str]:
    """Return the columns that could identify someone together, in alphabetical order."""
    return sorted(
        name
        for name, column in rule.columns.items()
        if column.classification == Classification.QUASI_IDENTIFICADOR
    )


def load_contract(path: Path) -> Contract:
    """Read one contract file, or raise a ContractError naming the file and field."""
    try:
        content = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        mark = getattr(error, "problem_mark", None)
        where = f" at line {mark.line + 1}" if mark else ""
        raise ContractError(f"{path.name}: not valid YAML{where}") from error
    try:
        return Contract.model_validate(content)
    except ValidationError as error:
        lines = [
            f"{'.'.join(str(part) for part in item['loc']) or 'contract'}: {item['msg']}"
            for item in error.errors()
        ]
        raise ContractError("\n".join(f"{path.name}: {line}" for line in lines)) from error


def load_contracts(folder: Path) -> dict[str, Contract]:
    """Read every contract in a folder, by ID. Two files can't share an ID."""
    contracts: dict[str, Contract] = {}
    for path in sorted(folder.glob("*.yaml")):
        contract = load_contract(path)
        if contract.contract_id in contracts:
            raise ContractError(f"{path.name}: contract_id: '{contract.contract_id}' already used")
        contracts[contract.contract_id] = contract
    return contracts
