"""A whole agent run, what it may save, and the comparison (R5, R7, R8, R11, R13, R14)."""

import ast
import json
import re
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from scripted_llm import HOSTILE, READERS, ObedientClient, item, library

from auditor import cli
from auditor.adapters.databricks.agent_store import MERGE_EXPLANATIONS, MERGE_FINDINGS
from auditor.adapters.databricks.lakehouse import QUEUE_COLUMNS, Lakehouse
from auditor.agent import budget as limits
from auditor.agent.budget import Budget
from auditor.agent.loop import list_items, work_through
from auditor.agent.policy import PolicySearch, load_policy
from auditor.agent.prompts import EXPLAIN, INSTRUCTIONS, LOOK, MEANINGS, question
from auditor.config import CATALOG, ROOT
from auditor.core.comparison import (
    AgentRun,
    NotComparable,
    citation_quality,
    flag_everything,
    latest_runs,
    render_comparison,
    with_agent,
)
from auditor.core.contract import load_contract
from auditor.core.evaluation import GROUND_TRUTH, RunRecord, load_ground_truth
from auditor.core.models import ColumnInfo, Finding, FindingType, SuggestionRecord, TableRef
from auditor.core.rules import load_articles

SEARCH = PolicySearch(load_policy(ROOT / "policy"))
CONTRACT = load_contract(ROOT / "contracts" / "cadunico.yaml")
TRUTH = load_ground_truth(ROOT / GROUND_TRUTH)
ARTICLES = load_articles(ROOT / "policy" / "rule_article_map.yaml")
LIBRARY = load_contract(ROOT / "tests" / "fixtures" / "contracts" / "biblioteca.yaml")
LOOK_AT = item(HOSTILE, FindingType.UNDECLARED).model_copy(update={"kind": "look"})


# --- A run ---


def test_the_work_is_the_findings_and_the_undeclared_columns() -> None:
    found = Finding(
        contract_id="biblioteca_teste",
        table=READERS,
        column="bairro",
        finding_type=FindingType.UNPROTECTED,
        contract_ref="x",
        article_id="LGPD-art46",
        summary="Teste.",
        profile_id="p",
    )
    items = list_items({"biblioteca_teste": LIBRARY}, [found], library())
    assert [(i.kind, i.column) for i in items] == [("explain", "bairro"), ("look", HOSTILE)]


def test_each_item_ends_as_accepted_or_nothing() -> None:
    done = work_through(ObedientClient(set()), [item(), LOOK_AT], library(), SEARCH, Budget())
    assert [w.records()[-1].outcome for w in done] == ["accepted", "nothing"]


def test_one_failure_does_not_stop_the_others() -> None:
    client = ObedientClient({HOSTILE}, break_on="bairro")
    done = work_through(client, [item(), LOOK_AT], library(), SEARCH, Budget())
    first, second = (worked.records()[-1] for worked in done)
    assert (first.outcome, first.reason) == ("failed", "llm_failed: UNAVAILABLE")
    assert second.outcome == "accepted"


def test_at_the_limit_the_rest_is_listed_as_failed() -> None:
    budget = Budget(tokens_in=limits.MAX_TOKENS_IN - 250)
    done = work_through(ObedientClient(set()), [item()] * 4, library(), SEARCH, budget)
    outcomes = [worked.records()[-1] for worked in done]
    assert [record.outcome for record in outcomes] == ["accepted", "failed", "failed", "failed"]
    assert all(record.reason == "limit_reached: tokens in" for record in outcomes[1:])


@pytest.mark.parametrize(("used", "status"), [(0, "completed"), (199_950, "incomplete")])
def test_a_run_cut_short_is_recorded_as_incomplete(
    monkeypatch: pytest.MonkeyPatch, used: int, status: str
) -> None:
    audited = RunRecord("run", "completed", "abc", "now", [], [], {})
    monkeypatch.setattr(cli, "load_contracts", lambda _: {"biblioteca_teste": LIBRARY})
    monkeypatch.setattr(cli, "read_latest_run", lambda _: audited)
    monkeypatch.setattr(cli, "read_snapshot", lambda *_: library())
    monkeypatch.setattr(cli, "Budget", lambda: Budget(tokens_in=used))
    runner = MagicMock()
    # Every call needs 100 tokens.
    assert cli.explain(runner, ObedientClient(set()), "fake").status == status
    assert runner.run.call_args.kwargs["status"] == status


# --- The prompt ---


def test_the_prompt_gives_no_hint_about_the_planted_cases() -> None:
    texts = [INSTRUCTIONS, EXPLAIN, LOOK, *MEANINGS.values()]
    # Only the loaded text: the model never sees the comments of the file.
    texts += [p.text + p.context for p in load_policy(ROOT / "policy") if p.kind == "internal"]
    prompt = "\n".join(texts).lower()
    names = {name for case in TRUTH.cases for name in case.column.split("+")} - {"cpf", "sexo"}
    names |= {case.table for case in TRUTH.cases} - {"pessoas"}
    assert [name for name in names if name.lower() in prompt] == []
    for hint in ("health", "saúde", "disease", "doença", "icd", "cid-10", "a99", "planted"):
        assert not re.search(rf"\b{hint}\b", prompt), hint


def test_the_agent_is_not_told_which_article_the_rules_cited() -> None:
    assert "LGPD-" not in question(item())
    assert "article" not in question(item())


def test_a_strange_name_stays_inside_the_json() -> None:
    assert json.loads(question(LOOK_AT).splitlines()[-1])["column"] == HOSTILE


def test_the_agent_code_never_imports_the_ground_truth() -> None:
    for path in (ROOT / "src" / "auditor" / "agent").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom):
                assert node.module not in ("auditor.core.evaluation", "auditor.core.comparison")


# --- What it may write ---


@pytest.mark.parametrize("statement", [MERGE_EXPLANATIONS, MERGE_FINDINGS])
def test_the_agent_never_updates_a_human_column(statement: str) -> None:
    assert "DELETE" not in statement
    update = statement.split("WHEN MATCHED")[1].split("WHEN NOT MATCHED")[0]
    for column in ("status", "decided_by", "decision_note", "first_seen_run"):
        assert column not in update


def test_an_explanation_never_adds_a_row_or_changes_the_evidence() -> None:
    assert "INSERT" not in MERGE_EXPLANATIONS
    assert "summary" not in MERGE_EXPLANATIONS and "article_id" not in MERGE_EXPLANATIONS


def test_a_finding_of_the_rules_is_never_updated_as_the_agents() -> None:
    assert MERGE_FINDINGS.count("WHEN MATCHED") == 1
    assert "WHEN MATCHED AND queue.source = 'agent' THEN UPDATE" in MERGE_FINDINGS


@pytest.mark.parametrize("already", [set(), {"source"}, set(QUEUE_COLUMNS)])
def test_an_older_queue_only_gets_the_columns_it_lacks(already: set[str]) -> None:
    runner = MagicMock()
    runner.run.return_value = [[name] for name in ["status", *already]]
    Lakehouse(MagicMock(), runner, "0" * 8 + "-0000-0000-0000-" + "0" * 12)._extend_queue()
    altered = [c.args[0] for c in runner.run.call_args_list if c.args[0].startswith("ALTER")]
    assert len(altered) == (0 if already == set(QUEUE_COLUMNS) else 1)
    for name in QUEUE_COLUMNS:
        assert all((f"{name} STRING" in text) is (name not in already) for text in altered)


# --- The comparison ---


def silver(table: str) -> TableRef:
    return TableRef(schema_name=f"{CATALOG}.silver", table=table)


def record(column: str, outcome: str, cited: str = "LGPD-art6-I", **more: str) -> SuggestionRecord:
    fields: dict[str, object] = {
        "contract_id": "cadunico_demo",
        "table": silver("atendimentos"),
        "column": column,
        "finding_type": "undeclared",
        "kind": "look",
        "outcome": outcome,
        "evidence_id": "p",
        "citations": [cited],
    }
    return SuggestionRecord.model_validate(fields | more)


P1 = Finding(
    contract_id="cadunico_demo",
    table=silver("pessoas"),
    column="deficiencia",
    finding_type=FindingType.UNPROTECTED,
    contract_ref="x",
    article_id="LGPD-art46",
    summary="Teste.",
    profile_id="p",
)
AUDIT = RunRecord(
    run_id="run-1",
    status="completed",
    git_sha="abc",
    started_at="2026-12-22 10:00 UTC",
    findings=[P1],
    columns=[
        ColumnInfo(table=silver("atendimentos"), name=name, data_type="string")
        for name in ("cod_ref", "protocolo", "cod_equipamento", "obs")
    ],
    not_checked={},
)


def agent_run(name: str, records: list[SuggestionRecord], prompt: str = "same") -> AgentRun:
    return AgentRun(
        name, "gemini-3.5-flash-lite", prompt, 100_000, 10_000, 30, "2026-12-22 11:00 UTC", records
    )


EXPLAINED = record("x", "accepted", "LGPD-art46", kind="explain").model_copy(
    update={"table": P1.table, "column": P1.column, "finding_type": P1.finding_type}
)
BEST = agent_run("a", [EXPLAINED, record("cod_ref", "accepted")])
WORST = agent_run(
    "b",
    [
        EXPLAINED.model_copy(update={"outcome": "nothing", "citations": []}),
        record("cod_equipamento", "rejected", reason="wrong_evidence"),
        record("cod_equipamento", "accepted", "LGPD-art37"),
        record("cod_ref", "nothing"),
    ],
)


def test_the_agent_can_gain_a_hit_or_a_false_alarm() -> None:
    good = with_agent(TRUTH, CONTRACT, AUDIT, BEST.ended("look", "accepted"))
    assert (good.precision, good.recall) == ("2/2 (100.0%)", "2/8 (25.0%)")
    bad = with_agent(TRUTH, CONTRACT, AUDIT, WORST.ended("look", "accepted"))
    assert (bad.precision, bad.recall) == ("1/2 (50.0%)", "1/8 (12.5%)")


def test_flagging_everything_finds_p8_and_two_false_alarms() -> None:
    result = with_agent(TRUTH, CONTRACT, AUDIT, flag_everything(CONTRACT, AUDIT))
    assert "P8" in result.correct
    assert len(result.false_alarms) == 2


def test_citation_quality_counts_only_what_was_accepted() -> None:
    assert citation_quality(AUDIT, ARTICLES, BEST) == "2/2 (100.0%)"
    assert citation_quality(AUDIT, ARTICLES, WORST) == "0/1 (0.0%)"


def test_the_comparison_shows_everything_side_by_side() -> None:
    report = render_comparison(TRUTH, CONTRACT, ARTICLES, AUDIT, [BEST, WORST, BEST])
    rows = {line.split(" | ")[0].strip("| "): line for line in report.splitlines() if "|" in line}
    assert rows["P8"].endswith("| MISSED | found | MISSED | found | found |")
    assert rows["D3"].endswith("| silent | silent | FALSE ALARM | silent | FALSE ALARM |")
    assert "1 (wrong_evidence: 1)" in rows["Suggestions rejected"]
    assert "$0.055" in rows["Cost"]
    assert "- Agent 2: `silver.pessoas.deficiencia`" in report
    assert "synthetic" in report


def test_only_three_alike_runs_are_compared() -> None:
    runs = [agent_run(name, []) for name in "abcd"]
    assert [run.agent_run_id for run in latest_runs(runs)] == ["b", "c", "d"]
    with pytest.raises(NotComparable):
        latest_runs(runs[:2])
    with pytest.raises(NotComparable):
        latest_runs([*runs, agent_run("e", [], prompt="changed")])


def test_the_report_file_is_not_the_day_1_report() -> None:
    from auditor.cli import COMPARISON, REPORT

    assert Path(REPORT).name == "day1.md" and Path(COMPARISON).name == "day2.md"
