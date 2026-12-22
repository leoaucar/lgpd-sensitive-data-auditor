"""Opens the issue about an inspection, once."""

import json
import re
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from auditor.core.notice import Notice

API = "https://api.github.com"
LABEL = "inspection"
TIMEOUT_SECONDS = 30


class GitHubFailed(Exception):
    """A failed call, reduced to what it was doing and the HTTP status."""


class GitHubIssues:
    """The issues of one repo, with the temporary token that GitHub gives to a workflow."""

    def __init__(self, repo: str, token: str) -> None:
        if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
            raise ValueError("GITHUB_REPOSITORY is not a repo name")
        self._issues = f"{API}/repos/{repo}/issues"
        self._token = token

    def open_once(self, notice: Notice) -> bool:
        """Open the issue, unless there is already one for the same run. Returns if it did."""
        # REVIEW: closed issues count too. Only people with access to the repo can add a label, so
        # a stranger can't stop an issue by copying its hidden marker into one of their own.
        found = self._call(f"?labels={LABEL}&state=all&per_page=100", "look for the issue")
        if any(notice.marker in (issue.get("body") or "") for issue in found):
            return False
        new: dict[str, object] = {"title": notice.title, "body": notice.body, "labels": [LABEL]}
        self._call("", "open the issue", new)
        return True

    def _call(self, path: str, doing: str, data: dict[str, object] | None = None) -> list[Any]:
        """Read a list with GET, or send something with POST."""
        request = Request(
            self._issues + path,
            data=json.dumps(data).encode() if data else None,
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {self._token}",
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )
        try:
            with urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                answer = json.load(response)
        except HTTPError as error:
            raise GitHubFailed(f"{doing}: HTTP {error.code}") from None
        except (URLError, TimeoutError) as error:
            raise GitHubFailed(f"{doing}: {type(error).__name__}") from None
        return answer if isinstance(answer, list) else [answer]
