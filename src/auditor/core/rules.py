"""Compares what was measured with the contract. Data in, findings out: no database, no files.

Nothing here reads the ground truth. If the rules could see the answers, the score would prove
nothing.
"""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

import yaml
from pydantic import Field

from auditor.core.contract import ColumnRule, Contract, quasi_identifiers
from auditor.core.detectors import find_identifiers
from auditor.core.models import (
    ColumnInfo,
    ColumnProfile,
    ColumnProtection,
    Finding,
    FindingType,
    Identifier,
    Model,
    SuggestionRecord,
    TableProfile,
    TableRef,
)

# Bronze is out of scope: raw data is expected there.
AUDITED_LAYERS = ["silver", "gold"]
TAG = "lgpd_class"


class Citation(Model):
    """The articles that one kind of finding cites, and the reason."""

    articles: list[str] = Field(min_length=1)
    why: str = Field(min_length=1)

    @property
    def article_id(self) -> str:
        """The articles as one text, such as `LGPD-art46+LGPD-art13-par4`."""
        return "+".join(self.articles)


class ArticleMap(Model):
    """One citation for each kind of finding. A missing one is an error when the file is read."""

    undeclared: Citation
    unprotected: Citation
    unprotected_plain_hash: Citation
    wrong_layer: Citation
    too_identifiable: Citation
    stale_declaration: Citation


def load_articles(path: Path) -> ArticleMap:
    """Read the mapping from findings to LGPD articles."""
    return ArticleMap.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


@dataclass(frozen=True)
class _Place:
    """Where a finding is, with what it needs to cite."""

    contract: Contract
    table: TableRef
    column: str
    layer: str
    contract_ref: str
    run_id: str
    profile_id: str | None

    def finding(
        self,
        kind: FindingType,
        citation: Citation,
        summary: str,
        kinds: Iterable[Identifier] = (),
    ) -> Finding:
        """Build a finding here. Without a measurement, the evidence is the column inventory."""
        return Finding(
            contract_id=self.contract.contract_id,
            table=self.table,
            column=self.column,
            finding_type=kind,
            contract_ref=self.contract_ref,
            article_id=citation.article_id,
            summary=summary,
            kinds=sorted(kinds),
            profile_id=self.profile_id,
            inventory_run_id=self.run_id if self.profile_id is None else None,
        )


def evaluate(
    contract: Contract,
    columns: list[ColumnInfo],
    protections: dict[TableRef, dict[str, ColumnProtection]],
    profiles: dict[TableRef, TableProfile],
    articles: ArticleMap,
    run_id: str,
) -> list[Finding]:
    """Return every difference between the contract and one run's inventory and measurements."""
    findings = list(_stale_declarations(contract, columns, articles, run_id))
    layers = {contract.layers[name]: name for name in AUDITED_LAYERS if name in contract.layers}
    for column in columns:
        layer = layers.get(column.table.schema_name)
        if layer is None:
            continue
        rule = _rule_of(contract, column)
        profile = profiles.get(column.table)
        place = _Place(
            contract=contract,
            table=column.table,
            column=column.name,
            layer=layer,
            contract_ref=_contract_ref(contract, column.table, layer, column.name),
            run_id=run_id,
            profile_id=profile.profile_id if profile else None,
        )
        # REVIEW: the order matters. A column in the wrong layer has to leave it, so asking for a
        # mask there as well would report one problem twice.
        if rule and layer not in rule.allowed_layers:
            findings.append(_wrong_layer(place, rule, articles))
            continue
        measured = _column_profile(profile, column.name)
        if measured is None:
            continue  # the table is recorded as "not checked", so nothing is claimed about it
        found = find_identifiers(measured)
        protection = protections[column.table].get(column.name, ColumnProtection())
        if rule:
            findings += _unprotected(place, rule, protection, found, measured, articles)
        findings += _undeclared(place, rule, found, measured, articles)
    for table, profile in profiles.items():
        if layers.get(table.schema_name) == "gold":
            findings += _too_identifiable(contract, profile, articles, run_id)
    return findings


def undeclared_columns(
    contract: Contract, columns: list[ColumnInfo], findings: list[Finding]
) -> list[ColumnInfo]:
    """List the columns that the contract doesn't mention and that gave no finding."""
    schemas = set(contract.layers.values())
    flagged = {(finding.table, finding.column) for finding in findings}
    return [
        column
        for column in columns
        if column.table.schema_name in schemas
        and (column.table, column.name) not in flagged
        and _rule_of(contract, column) is None
    ]


def reported_by_agent(contract: Contract, record: SuggestionRecord) -> Finding:
    """Build the finding for an undeclared column that the agent reported.

    The article is the one the agent cited. The rest is written here, not by the model.
    """
    layer = next(k for k, v in contract.layers.items() if v == record.table.schema_name)
    return Finding(
        contract_id=contract.contract_id,
        table=record.table,
        column=record.column,
        finding_type=FindingType.UNDECLARED,
        contract_ref=_contract_ref(contract, record.table, layer, record.column),
        article_id="+".join(name for name in record.citations if name.startswith("LGPD-")),
        summary="Reported by the AI agent. The column isn't declared, and no detector "
        "recognized anything in it.",
        profile_id=record.evidence_id,
    )


def _stale_declarations(
    contract: Contract, columns: list[ColumnInfo], articles: ArticleMap, run_id: str
) -> Iterator[Finding]:
    """Find declared columns that don't exist in a layer where the contract puts them."""
    existing = {(column.table, column.name) for column in columns}
    for table_name, table_rule in contract.tables.items():
        for name, rule in table_rule.columns.items():
            for layer in AUDITED_LAYERS:
                if layer not in rule.allowed_layers:
                    continue
                table = TableRef(schema_name=contract.layers[layer], table=table_name)
                if (table, name) in existing:
                    continue
                ref = _contract_ref(contract, table, layer, name)
                place = _Place(contract, table, name, layer, ref, run_id, profile_id=None)
                yield place.finding(
                    FindingType.STALE_DECLARATION,
                    articles.stale_declaration,
                    f"Declared in {layer}, but the column doesn't exist there.",
                )


def _wrong_layer(place: _Place, rule: ColumnRule, articles: ArticleMap) -> Finding:
    """Report a declared column that exists in a layer the contract doesn't allow."""
    allowed = ", ".join(rule.allowed_layers)
    return place.finding(
        FindingType.WRONG_LAYER,
        articles.wrong_layer,
        f"Found in {place.layer}, but the contract only allows it in: {allowed}.",
    )


def _unprotected(
    place: _Place,
    rule: ColumnRule,
    protection: ColumnProtection,
    found: set[Identifier],
    measured: ColumnProfile,
    articles: ArticleMap,
) -> Iterator[Finding]:
    """Report a required tag, mask or keyed hash that is missing or doesn't work."""
    required = rule.protection.get(place.layer, [])
    problems = []
    if "tag" in required and protection.tags.get(TAG) != rule.classification:
        problems.append(f"the {TAG} tag is missing or wrong")
    if "mask" in required and protection.mask_name is None:
        problems.append("the mask is missing")
    plain_hash = "hmac" in required and "cpf_hash" in found
    if plain_hash:
        problems.append(f"the hash has no key ({_share(measured, 'cpf_hash')} can be reversed)")
    if problems:
        citation = articles.unprotected_plain_hash if plain_hash else articles.unprotected
        summary = f"Required in {place.layer}, but {'; '.join(problems)}."
        kinds: list[Identifier] = ["cpf_hash"] if plain_hash else []
        yield place.finding(FindingType.UNPROTECTED, citation, summary, kinds)


def _undeclared(
    place: _Place,
    rule: ColumnRule | None,
    found: set[Identifier],
    measured: ColumnProfile,
    articles: ArticleMap,
) -> Iterator[Finding]:
    """Report identifiers that the contract doesn't mention for this column."""
    extra = sorted(found - set(rule.contains if rule else []))
    if extra:
        counts = "; ".join(f"{name}: {_share(measured, name)}" for name in extra)
        where = "The contract doesn't expect it here" if rule else "The column isn't declared"
        yield place.finding(
            FindingType.UNDECLARED, articles.undeclared, f"Found {counts}. {where}.", extra
        )


def _too_identifiable(
    contract: Contract, profile: TableProfile, articles: ArticleMap, run_id: str
) -> Iterator[Finding]:
    """Report a Gold table whose smallest group is under the contract's minimum."""
    rule = contract.tables.get(profile.table.table)
    if rule is None or rule.gold_rule is None or profile.smallest_group is None:
        return
    minimum = rule.gold_rule.min_group_size
    if profile.smallest_group < minimum:
        place = _Place(
            contract=contract,
            table=profile.table,
            column="+".join(quasi_identifiers(rule)),
            layer="gold",
            contract_ref=f"tables.{profile.table.table}.gold_rule",
            run_id=run_id,
            profile_id=profile.profile_id,
        )
        yield place.finding(
            FindingType.TOO_IDENTIFIABLE,
            articles.too_identifiable,
            f"The smallest group has {profile.smallest_group}, under the minimum of {minimum}.",
        )


def _rule_of(contract: Contract, column: ColumnInfo) -> ColumnRule | None:
    """Return what the contract says about a column, if anything."""
    table = contract.tables.get(column.table.table)
    return table.columns.get(column.name) if table else None


def _contract_ref(contract: Contract, table: TableRef, layer: str, column: str) -> str:
    """Name the closest entry that really exists: the column, its table, or only the layer."""
    rule = contract.tables.get(table.table)
    if rule is None:
        return f"layers.{layer}"
    if column not in rule.columns:
        return f"tables.{table.table}"
    return f"tables.{table.table}.columns.{column}"


def _column_profile(profile: TableProfile | None, name: str) -> ColumnProfile | None:
    """Find one column's measurements, if its table was measured."""
    measured = profile.columns if profile else []
    return next((column for column in measured if column.column == name), None)


def _share(measured: ColumnProfile, name: Identifier) -> str:
    """Describe a detector's counts, such as `310 of 1090`."""
    return f"{measured.detector_matches[name]} of {measured.detector_candidates[name]}"
