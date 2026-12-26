"""Source and frozen resource-path tests."""

from pathlib import Path

from kara.core.resources import bundle_root, is_frozen
from kara.infrastructure.database.migrations import default_alembic_config_path
from kara.infrastructure.platform.startup import default_startup_command


def test_source_bundle_root_contains_alembic_files() -> None:
    root = bundle_root()
    assert not is_frozen()
    assert (root / "alembic.ini").is_file()
    assert (root / "migrations" / "env.py").is_file()
    assert default_alembic_config_path() == root / "alembic.ini"


def test_frozen_bundle_root_and_startup_command_use_the_executable(
    monkeypatch, tmp_path: Path
) -> None:
    executable = tmp_path / "KARA.exe"
    executable.write_bytes(b"")
    meipass = tmp_path / "_internal"
    meipass.mkdir()
    (meipass / "alembic.ini").write_text("[alembic]\n", encoding="utf-8")
    monkeypatch.setattr("kara.core.resources.sys.frozen", True, raising=False)
    monkeypatch.setattr("kara.core.resources.sys._MEIPASS", str(meipass), raising=False)
    monkeypatch.setattr("kara.core.resources.sys.executable", str(executable))
    monkeypatch.setattr("kara.infrastructure.platform.startup.sys.executable", str(executable))

    assert is_frozen()
    assert bundle_root() == meipass
    assert default_alembic_config_path() == meipass / "alembic.ini"
    command = default_startup_command()
    assert command == f'"{executable}"'
    assert " -m kara" not in command
