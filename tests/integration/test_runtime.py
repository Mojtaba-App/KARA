"""Application composition root startup and shutdown tests."""

from pathlib import Path

from kara.core.paths import AppPaths
from kara.core.runtime import initialize_runtime
from kara.infrastructure.database.models.profile import Profile


def test_runtime_creates_configuration_logs_and_migrated_database(tmp_path: Path) -> None:
    paths = AppPaths(
        config_dir=tmp_path / "config",
        data_dir=tmp_path / "data",
        log_dir=tmp_path / "data" / "logs",
    )

    runtime = initialize_runtime(paths)
    try:
        assert runtime.config.database_filename == "kara.sqlite3"
        assert paths.config_file.is_file()
        assert (paths.data_dir / runtime.config.database_filename).is_file()
        assert runtime.session_factory.kw["expire_on_commit"] is False
        assert runtime.active_profile_id
        with runtime.session_factory() as session:
            profile = session.get(Profile, runtime.active_profile_id)
        assert profile is not None
        assert profile.is_active
    finally:
        runtime.close()
