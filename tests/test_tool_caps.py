"""TDD tests for dynamic CLI tool capability detection and graceful missing-tool hints."""

from __future__ import annotations

from unittest.mock import patch

from megaparted.core.tool_caps import (
    ToolCapabilities,
    find_tool,
    missing_tool_hint,
    probe_capabilities,
)


def test_probe_capabilities_detects_installed_tools_and_missing_fallback() -> None:
    def fake_which(cmd: str, path: str | None = None) -> str | None:
        assert path is not None and "/usr/sbin" in path
        present = {
            "ddrescue": "/usr/bin/ddrescue",
            "partclone.ext4": "/usr/sbin/partclone.ext4",
            "partclone.ntfs": "/usr/sbin/partclone.ntfs",
            "testdisk": "/usr/bin/testdisk",
            "efibootmgr": "/usr/bin/efibootmgr",
        }
        return present.get(cmd)

    with patch("megaparted.core.tool_caps.shutil.which", side_effect=fake_which):
        caps = probe_capabilities()
        assert caps.ddrescue is True
        assert caps.testdisk is True
        assert caps.efibootmgr is True
        assert caps.chntpw is False
        assert caps.dislocker is False
        assert caps.partclone_for("ext4") == "/usr/sbin/partclone.ext4"
        assert caps.partclone_for("ntfs") == "/usr/sbin/partclone.ntfs"
        assert caps.partclone_for("btrfs") is None
        assert find_tool("ddrescue") == "/usr/bin/ddrescue"
        assert find_tool("chntpw") is None

    hint = missing_tool_hint("chntpw")
    assert "chntpw" in hint
    assert isinstance(caps, ToolCapabilities)
