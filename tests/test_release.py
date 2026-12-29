"""Tests für Release-Version und Release Notes."""

import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _gateway_version() -> str:
    text = (ROOT / "mcp_server.py").read_text(encoding="utf-8")
    for line in text.splitlines():
        if line.startswith("GATEWAY_VERSION"):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise AssertionError("GATEWAY_VERSION nicht in mcp_server.py gefunden")


def test_pyproject_version_matches_gateway_version():
    with open(ROOT / "pyproject.toml", "rb") as f:
        data = tomllib.load(f)
    assert data["project"]["version"] == _gateway_version()


def test_release_notes_files_are_identical():
    root_notes = (ROOT / "RELEASE_NOTES.md").read_text(encoding="utf-8")
    static_notes = (ROOT / "static" / "RELEASE_NOTES.md").read_text(encoding="utf-8")
    assert root_notes == static_notes