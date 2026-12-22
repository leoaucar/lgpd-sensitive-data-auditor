"""The policy the agent can cite, and a keyword search over it."""

import datetime
import math
import re
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Literal

import yaml
from pydantic import Field

from auditor.core.models import Model

FILES = ["lgpd.yaml", "anpd_guide.yaml", "anpd_decisions.yaml", "internal_policy.yaml"]
RESULTS = 3

# The usual BM25 settings. K1 limits how much repeating a word helps, and B how much a long
# text is held back.
K1 = 1.5
B = 0.75

# Words that say nothing about the subject, already without accents.
COMMON = frozenset(
    "a ao aos as com como da das de do dos e em entre essa esse esta este foi na nas no nos o os "
    "ou para pela pelas pelo pelos por qual quais quando que se ser seu sua um uma".split()
)


class Provision(Model):
    """One article, item or paragraph that can be cited by its ID."""

    id: str = Field(
        pattern=r"^(LGPD-art\d+(-[IVX]+(-[a-z])?|-par\d+)?|(INT|ANPD-(guia|caso))-\d{2})$"
    )
    source: str = Field(min_length=1)
    # REVIEW: only a law binds everyone. Guidance explains it, and a decision is about one case.
    kind: Literal["law", "guidance", "decision", "internal"]
    link: str | None = None
    checked: datetime.date | None = None
    text: str = Field(min_length=1)
    context: str = ""


def load_policy(folder: Path) -> list[Provision]:
    """Read every provision, or refuse the policy if an ID is used twice."""
    provisions = []
    for name in FILES:
        content = yaml.safe_load((folder / name).read_text(encoding="utf-8"))
        items = content.pop("provisions")
        # What is left describes the whole file: source, kind, link and date.
        provisions += [Provision.model_validate({**content, **item}) for item in items]
    repeated = [name for name, times in Counter(p.id for p in provisions).items() if times > 1]
    if repeated:
        raise ValueError(f"policy IDs used twice: {', '.join(repeated)}")
    return provisions


def words(text: str) -> list[str]:
    """Split a text into singular words, without accents, capitals or common words."""
    letters = unicodedata.normalize("NFKD", text.lower())
    plain = "".join(letter for letter in letters if not unicodedata.combining(letter))
    return [_singular(word) for word in re.findall(r"[a-z0-9]+", plain) if word not in COMMON]


# REVIEW: the law says "dados anonimizados" and a person asks about "um dado anonimizado". These
# rules cover the usual plurals only. A wrong result, such as `lapis` -> `lapi`, does no harm,
# because the question and the policy are changed in the same way.
def _singular(word: str) -> str:
    """Turn the usual Portuguese plurals into the singular."""
    if len(word) <= 3:
        return word
    for plural, singular in (("oes", "ao"), ("ais", "al"), ("eis", "el")):
        if word.endswith(plural):
            return word.removesuffix(plural) + singular
    return word.removesuffix("s")


class PolicySearch:
    """BM25: a provision scores for each word it shares with the question."""

    def __init__(self, provisions: list[Provision]) -> None:
        self._provisions = provisions
        # The context is left out: art. 11 repeats its own for every item, which would make
        # "sensível" look like a common word.
        self._counts = [Counter(words(p.text)) for p in provisions]
        self._average = sum(count.total() for count in self._counts) / len(self._counts)
        self._found_in = Counter(word for count in self._counts for word in count)

    def search(self, question: str) -> list[Provision]:
        """Return the provisions that match best, or none if no word matches."""
        asked = set(words(question))
        scores = [self._score(asked, count) for count in self._counts]
        # sorted() keeps the file's order for equal scores, so the answer never varies.
        best = sorted(range(len(scores)), key=lambda index: -scores[index])[:RESULTS]
        return [self._provisions[index] for index in best if scores[index] > 0]

    # REVIEW: a rare word counts more than a common one, repeating a word helps less each time,
    # and long texts get no advantage. Only exact words match, so a synonym finds nothing.
    def _score(self, asked: set[str], count: Counter[str]) -> float:
        """Add up how much each shared word says about the provision."""
        length = 1 - B + B * count.total() / self._average
        total = 0.0
        for word in asked & count.keys():
            others = len(self._counts) - self._found_in[word]
            rarity = math.log(1 + (others + 0.5) / (self._found_in[word] + 0.5))
            total += rarity * count[word] * (K1 + 1) / (count[word] + K1 * length)
        return total
