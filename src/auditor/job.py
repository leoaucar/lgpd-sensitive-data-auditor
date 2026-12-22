"""What the weekly job runs inside Databricks. It is the same audit as `auditor audit`."""

import sys

from auditor.adapters.databricks.job import connect_inside_job
from auditor.cli import print_audit, run_audit


def main() -> None:
    """Run one audit as the owner of the job."""
    # REVIEW: Databricks lets whoever starts a job pass parameters. This job has none, so any
    # parameter means that someone is trying to change what it does.
    if len(sys.argv) > 1:
        sys.exit("Stopped. This job takes no parameters.")
    print_audit(run_audit(*connect_inside_job()))
