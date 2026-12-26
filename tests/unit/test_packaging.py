"""Packaging metadata and installer source checks."""

from pathlib import Path

from kara import __version__

ROOT = Path(__file__).resolve().parents[2]


def test_windows_packaging_sources_keep_a_stable_upgrade_identity() -> None:
    spec = (ROOT / "packaging" / "kara.spec").read_text(encoding="utf-8")
    installer = (ROOT / "packaging" / "kara.iss").read_text(encoding="utf-8")
    release = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    farsi = (ROOT / "packaging" / "Farsi.isl").read_text(encoding="utf-8")

    assert (ROOT / "packaging" / "build_windows.ps1").is_file()
    assert (ROOT / "packaging" / "kara_entry.py").is_file()
    assert "alembic.ini" in spec
    assert "migrations" in spec
    assert "console=False" in spec
    assert "AppId={{8F3C2A91-6B47-4E1D-9A55-7C1E4B8D2F60}" in installer
    assert "KARA-Setup-{#MyAppVersion}" in installer
    assert "PrivilegesRequired=lowest" in installer
    assert "CloseApplications=yes" in installer
    assert "Farsi.isl" in installer
    assert "LanguageName=فارسی" in farsi
    assert "KARA-Setup-*.exe" in release
    assert "v*" in release
    assert __version__
