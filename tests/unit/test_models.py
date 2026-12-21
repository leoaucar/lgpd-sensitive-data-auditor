"""The models refuse raw values and findings without evidence."""

import pytest
from pydantic import ValidationError

from auditor.core.models import ColumnProfile, Finding, FindingType, TableProfile, TableRef

TABLE = TableRef(schema_name="demo.silver", table="pessoas")


def make_finding(profile_id: str | None, inventory_run_id: str | None) -> Finding:
    return Finding(
        contract_id="cadunico_demo",
        table=TABLE,
        column="cpf",
        finding_type=FindingType.WRONG_LAYER,
        contract_ref="tables.pessoas.columns.cpf",
        article_id="LGPD-art6-III",
        summary="test",
        profile_id=profile_id,
        inventory_run_id=inventory_run_id,
    )


def test_a_profile_has_no_place_for_raw_values() -> None:
    fields = {"column": "cpf", "null_count": 0, "distinct_count": 1}
    ColumnProfile.model_validate(fields)
    with pytest.raises(ValidationError, match="sample"):
        ColumnProfile.model_validate({**fields, "sample": "x"})


def test_every_field_of_a_profile_is_a_count_a_length_or_a_name() -> None:
    counts = {"null_count", "distinct_count", "min_length", "max_length"}
    by_detector = {"detector_candidates", "detector_matches"}
    assert set(ColumnProfile.model_fields) == {"column", "common_shape"} | counts | by_detector
    fields = {"column": "cpf", "null_count": 0, "distinct_count": 1}
    for field in counts:
        with pytest.raises(ValidationError):
            ColumnProfile.model_validate({**fields, field: "parda"})
    for field in by_detector:
        for value in ({"parda": 1}, {"cpf": "parda"}):
            with pytest.raises(ValidationError):
                ColumnProfile.model_validate({**fields, field: value})

    names = {"profile_id", "run_id", "table"}
    measured = {"row_count", "columns", "smallest_group"}
    assert set(TableProfile.model_fields) == names | measured


@pytest.mark.parametrize("shape", ["A99.9", "999.999.999-99", None])
def test_a_character_shape_is_accepted(shape: str | None) -> None:
    ColumnProfile(column="c", null_count=0, distinct_count=1, common_shape=shape)


@pytest.mark.parametrize("value", ["F32.1", "123", "parda"])
def test_a_real_value_is_refused_as_a_shape(value: str) -> None:
    with pytest.raises(ValidationError):
        ColumnProfile(column="c", null_count=0, distinct_count=1, common_shape=value)


def test_a_finding_needs_exactly_one_kind_of_evidence() -> None:
    make_finding("p1", None)
    make_finding(None, "r1")
    for evidence in ((None, None), ("p1", "r1")):
        with pytest.raises(ValidationError, match="profile_id or inventory_run_id"):
            make_finding(*evidence)
