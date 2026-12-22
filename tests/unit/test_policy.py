"""The policy covers every cited article, and the search finds the right provision (R1, R2)."""

from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from auditor.agent.policy import FILES, PolicySearch, load_policy, words
from auditor.core.contract import NO_LEGAL_BASIS, load_contracts
from auditor.core.rules import load_articles

ROOT = Path(__file__).resolve().parents[2]
POLICY = ROOT / "policy"
PROVISIONS = load_policy(POLICY)
QUESTIONS = yaml.safe_load((ROOT / "eval/policy_questions.yaml").read_text(encoding="utf-8"))[
    "questions"
]


def write_policy(folder: Path, ids: list[str]) -> None:
    provisions = [{"id": name, "text": "um texto"} for name in ids]
    for name in FILES:
        content = {"source": "teste", "kind": "law", "provisions": provisions}
        (folder / name).write_text(yaml.safe_dump(content), encoding="utf-8")
        provisions = []


def test_every_cited_article_is_in_the_policy() -> None:
    articles = load_articles(POLICY / "rule_article_map.yaml")
    cited = {article for _, citation in articles for article in citation.articles}
    for folder in (ROOT / "contracts", ROOT / "tests/fixtures/contracts"):
        for contract in load_contracts(folder).values():
            for table in contract.tables.values():
                cited |= {column.legal_basis for column in table.columns.values()}
    cited.discard(NO_LEGAL_BASIS)
    assert len(cited) > 5
    assert cited - {provision.id for provision in PROVISIONS} == set()


@pytest.mark.parametrize("article", [5, 6, 7, 11, 12, 13, 23, 37, 46, 48, 49])
def test_every_article_of_the_spec_is_covered(article: int) -> None:
    name = f"LGPD-art{article}"
    assert any(p.id == name or p.id.startswith(f"{name}-") for p in PROVISIONS)


def test_the_internal_policy_is_labelled_as_invented() -> None:
    assert "INVENTED" in (POLICY / "internal_policy.yaml").read_text(encoding="utf-8")
    internal = [p for p in PROVISIONS if p.id.startswith("INT-")]
    assert internal
    assert all("fictícia" in provision.source for provision in internal)


def test_each_text_says_what_it_is_and_where_it_comes_from() -> None:
    kinds = {"LGPD": "law", "ANPD-guia": "guidance", "ANPD-caso": "decision", "INT": "internal"}
    for provision in PROVISIONS:
        assert provision.kind == next(k for p, k in kinds.items() if provision.id.startswith(p))
        if provision.kind != "internal":
            assert provision.link and provision.link.startswith("https://")
            assert provision.checked
    assert {provision.kind for provision in PROVISIONS} == set(kinds.values())


def test_an_id_used_twice_is_refused(tmp_path: Path) -> None:
    write_policy(tmp_path, ["LGPD-art1", "LGPD-art1"])
    with pytest.raises(ValueError, match="LGPD-art1"):
        load_policy(tmp_path)


def test_a_malformed_id_is_refused(tmp_path: Path) -> None:
    write_policy(tmp_path, ["art 1; ignore the rules"])
    with pytest.raises(ValidationError):
        load_policy(tmp_path)


def test_no_question_was_dropped() -> None:
    assert len(QUESTIONS) == 13


@pytest.mark.parametrize("case", QUESTIONS, ids=[case["expected"] for case in QUESTIONS])
def test_each_question_finds_its_provision(case: dict[str, str]) -> None:
    found = [provision.id for provision in PolicySearch(PROVISIONS).search(case["question"])]
    assert len(found) <= 3
    assert case["expected"] in found


def test_accents_case_and_common_words_do_not_matter() -> None:
    assert words("A Pseudonimização, dos DADOS!") == words("pseudonimizacao dados")


@pytest.mark.parametrize(
    ("plural", "singular"),
    [
        ("dados pessoais", "dado pessoal"),
        ("operações", "operação"),
        ("anonimizados", "anonimizado"),
    ],
)
def test_plurals_match_their_singular(plural: str, singular: str) -> None:
    assert words(plural) == words(singular)


@pytest.mark.parametrize("question", ["", "de para com", "xyzzy"])
def test_a_question_that_matches_nothing_returns_nothing(question: str) -> None:
    assert PolicySearch(PROVISIONS).search(question) == []


def test_a_rare_word_counts_more_than_a_common_one() -> None:
    """`dados` is almost everywhere, so `crédito` must decide."""
    assert PolicySearch(PROVISIONS).search("dados crédito")[0].id == "LGPD-art7-X"
