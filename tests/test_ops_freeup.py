"""TDD tests for Task 8: Free up suite (Space Analyzer, Duplicates, Large Files, Cleaner, Mover)."""

from __future__ import annotations

from pathlib import Path

import pytest

from megaparted.core.errors import ERR_SYSTEM_DISK_LOCKED, DiskEngineError


def test_space_analyzer_duplicates_large_files_and_app_mover(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from megaparted.core.ops_freeup import (
        clean_pc_junk,
        find_duplicate_files,
        find_large_files,
        move_folder_with_symlink,
        scan_disk_space,
    )

    sub_a = tmp_path / "alpha"
    sub_b = tmp_path / "beta"
    sub_a.mkdir()
    sub_b.mkdir()
    (sub_a / "dup1.bin").write_bytes(b"A" * 4096)
    (sub_b / "dup2.bin").write_bytes(b"A" * 4096)
    (sub_a / "big.iso").write_bytes(b"Z" * 20480)
    (sub_b / "small.txt").write_bytes(b"hi")

    node = scan_disk_space(tmp_path)
    assert node.size_b == 4096 * 2 + 20480 + 2
    assert node.files_count == 4
    assert node.children[0].name == "alpha"
    assert node.children[0].pct_parent > 70.0

    # SHA-256 duplicate grouping
    dups = find_duplicate_files([tmp_path], min_bytes=1024)
    assert len(dups) == 1
    assert {p.name for p in dups[0]} == {"dup1.bin", "dup2.bin"}

    # Large files filter with extension
    big = find_large_files([tmp_path], min_bytes=10000, exts={".iso"})
    assert len(big) == 1 and big[0][0].name == "big.iso"

    # Folder move + symlink creation
    target_drive = tmp_path / "drive2"
    target_drive.mkdir()
    moved = move_folder_with_symlink(sub_b, target_drive)
    assert moved == target_drive / "beta"
    assert sub_b.is_symlink()
    assert sub_b.resolve() == moved.resolve()
    assert (moved / "dup2.bin").exists()

    # Rollback on copy failure keeps source untouched
    sub_c = tmp_path / "gamma"
    sub_c.mkdir()
    (sub_c / "keep.txt").write_text("safe", encoding="utf-8")

    def boom_copy(*_a, **_kw):
        raise OSError("disk full")

    monkeypatch.setattr("megaparted.core.ops_freeup.shutil.copytree", boom_copy)
    with pytest.raises(DiskEngineError):
        move_folder_with_symlink(sub_c, target_drive)
    assert sub_c.is_dir() and not sub_c.is_symlink()
    assert (sub_c / "keep.txt").read_text(encoding="utf-8") == "safe"

    # Critical path guard blocks /etc
    with pytest.raises(DiskEngineError) as exc:
        clean_pc_junk(["/etc"])
    assert exc.value.code == ERR_SYSTEM_DISK_LOCKED


@pytest.mark.usefixtures("qt_app")
def test_task8_freeup_dialogs_construct_cleanly(tmp_path: Path) -> None:
    from megaparted.ui.dialogs_analyzer import DiskSpaceAnalyzerDialog
    from megaparted.ui.dialogs_freeup import (
        AppMoverDialog,
        DuplicateFinderDialog,
        LargeFilesDialog,
        PcCleanerDialog,
    )

    for dlg in (
        DiskSpaceAnalyzerDialog(str(tmp_path)),
        DuplicateFinderDialog(str(tmp_path)),
        LargeFilesDialog(str(tmp_path)),
        PcCleanerDialog(),
        AppMoverDialog(),
    ):
        assert dlg.windowTitle()
        dlg.close()
