"""Per-repository paths: the clone, ms-cli's SQLite result store and model files."""

from pathlib import Path

from ms_cli.storage import ModelFileStore, SqliteResultStore, open_storage

from ms_hosted.settings import Settings


def repository_dir(settings: Settings, repository_id: str) -> Path:
    return Path(settings.data_dir).resolve() / repository_id


def clone_dir(settings: Settings, repository_id: str) -> Path:
    return repository_dir(settings, repository_id) / "clone.git"


def repository_store(
    settings: Settings, repository_id: str
) -> tuple[SqliteResultStore, ModelFileStore]:
    root = repository_dir(settings, repository_id)
    return open_storage(root, root / "store")
