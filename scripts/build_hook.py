"""Writes the commit into the wheel, so an audit made by the job says which code ran."""

import subprocess
from pathlib import Path
from tempfile import mkdtemp
from typing import Any

from hatchling.builders.hooks.plugin.interface import BuildHookInterface


class CommitHook(BuildHookInterface):
    """Runs each time a wheel is built."""

    def initialize(self, version: str, build_data: dict[str, Any]) -> None:
        """Add a VERSION file to the wheel. An editable install doesn't need one."""
        if version == "editable":
            return
        command = ["git", "describe", "--always", "--abbrev=40", "--exclude=*", "--dirty"]
        done = subprocess.run(command, cwd=self.root, capture_output=True, text=True, check=True)
        file = Path(mkdtemp()) / "VERSION"
        file.write_text(done.stdout.strip(), encoding="utf-8")
        build_data["force_include"][str(file)] = "auditor/_repo/VERSION"
