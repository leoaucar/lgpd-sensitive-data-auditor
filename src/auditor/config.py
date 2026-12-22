"""Settings from `.env`, and the check that keeps other Google logins out."""

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

_REPO = Path(__file__).resolve().parents[2]
# Installed from a wheel there is no repo, and the contracts, policy and SQL are inside the package.
_PACKED = Path(__file__).resolve().parent / "_repo"
ROOT = _PACKED if _PACKED.is_dir() else _REPO
CATALOG = "lgpd_demo_synthetic"
GEMINI_MODEL = "gemini-3.5-flash-lite"


class ConfigError(Exception):
    """A missing or unsafe setting. The message names the setting, never its value."""


@dataclass(frozen=True)
class Settings:
    """Where to connect. Secrets are kept out of the printed form."""

    databricks_host: str
    warehouse_id: str
    restricted_client_id: str
    restricted_client_secret: str = field(repr=False)
    google_project: str
    bucket: str
    gemini_model: str = GEMINI_MODEL


def load_settings(
    *, google: bool, bucket: bool = False, env_file: Path = ROOT / ".env"
) -> Settings:
    """Read `.env`, or raise a ConfigError naming what is missing.

    The Google project is needed for Gemini and for the bucket, and the bucket only to load.
    """
    # REVIEW: override=True makes .env win over the shell, so a work login can't leak in.
    load_dotenv(env_file, override=True)

    def required(name: str) -> str:
        value = os.environ.get(name)
        if not value:
            raise ConfigError(f"{name} is missing in .env")
        return value

    return Settings(
        databricks_host=required("DATABRICKS_HOST"),
        warehouse_id=required("DATABRICKS_WAREHOUSE_ID"),
        restricted_client_id=required("RESTRICTED_CLIENT_ID"),
        restricted_client_secret=required("RESTRICTED_CLIENT_SECRET"),
        google_project=required("GOOGLE_CLOUD_PROJECT") if google else "",
        bucket=required("GCS_BUCKET") if bucket else "",
        # REVIEW: only this setting can choose a more expensive model. Nothing switches by itself.
        gemini_model=os.environ.get("GEMINI_MODEL") or GEMINI_MODEL,
    )


def check_google_login(project: str) -> None:
    """Stop unless the Google login in CLOUDSDK_CONFIG belongs to this project."""
    if file := os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"):
        # REVIEW: only GitHub's short-lived login is accepted here. A stored key is refused, even
        # one of this project, because it would keep working after it leaked.
        if not _is_github_login(Path(file)):
            raise ConfigError("GOOGLE_APPLICATION_CREDENTIALS would replace this project's login")
        return
    folder = os.environ.get("CLOUDSDK_CONFIG")
    if not folder:
        raise ConfigError("CLOUDSDK_CONFIG is missing in .env")
    login = Path(folder) / "application_default_credentials.json"
    if not login.is_file():
        raise ConfigError("there is no Google login in the CLOUDSDK_CONFIG folder")
    if json.loads(login.read_text(encoding="utf-8")).get("quota_project_id") != project:
        raise ConfigError("the Google login belongs to a project other than GOOGLE_CLOUD_PROJECT")


def _is_github_login(file: Path) -> bool:
    """Tell whether a login file holds no key, and only a way to exchange GitHub's own token."""
    try:
        login = json.loads(file.read_text(encoding="utf-8"))
        source = login["credential_source"]["url"]
    except (OSError, ValueError, KeyError, TypeError):
        return False
    return (
        os.environ.get("GITHUB_ACTIONS") == "true"
        and login.get("type") == "external_account"
        and login.get("token_url") == "https://sts.googleapis.com/v1/token"
        and str(login.get("audience")).startswith("//iam.googleapis.com/projects/")
        and "service_account_impersonation_url" not in login
        and str(source).startswith("https://")
        and "private_key" not in login
    )
