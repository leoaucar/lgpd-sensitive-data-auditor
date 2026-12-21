"""Moves the CSV files: this computer, then the bucket, then the Databricks Volume.

The one module outside the adapters that may import platform code, because moving files between
platforms is all it does.
"""

import io
from pathlib import Path

from databricks.sdk import WorkspaceClient
from google.cloud import storage

BUCKET_FOLDER = "landing"


def through_bucket(
    client: WorkspaceClient, paths: list[Path], volume: str, project: str, bucket: str
) -> None:
    """Upload to the bucket, then copy from the bucket to the Volume."""
    # Free Edition can't connect to the bucket directly, so the bytes pass through here.
    landing = storage.Client(project=project).bucket(bucket)
    for path in paths:
        blob = landing.blob(f"{BUCKET_FOLDER}/{path.name}")
        blob.upload_from_filename(str(path), content_type="text/csv")
        _to_volume(client, f"{volume}/{path.name}", blob.download_as_bytes())


def from_local(client: WorkspaceClient, paths: list[Path], volume: str) -> None:
    """Upload straight to the Volume, without Google Cloud."""
    for path in paths:
        _to_volume(client, f"{volume}/{path.name}", path.read_bytes())


def _to_volume(client: WorkspaceClient, target: str, content: bytes) -> None:
    client.files.upload(target, io.BytesIO(content), overwrite=True)
