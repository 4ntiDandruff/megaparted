"""TDD tests for Task 9: Backup/Restore zstd, Clone Settings, Migrate OS, PhotoRec & Boot Repair."""

from __future__ import annotations

from pathlib import Path

import pytest

from megaparted.core.errors import ERR_SYSTEM_DISK_LOCKED, DiskEngineError
from megaparted.core.models import DiskInfo, PartitionInfo

MIB = 1024 * 1024


def _sample_disks() -> list[DiskInfo]:
    p_efi = PartitionInfo(
        "nvme0n1p1", "nvme0n1", False, 1 * MIB, 513 * MIB - 1, 512 * MIB, "512,0 MB",
        "fat32", "EFI", ["/boot/efi"], True, flags=["boot", "esp"],
    )
    p_root = PartitionInfo(
        "nvme0n1p2", "nvme0n1", False, 513 * MIB, 10000 * MIB - 1, 9487 * MIB, "9,3 GB",
        "ext4", "Linux", ["/"], True, fs_used=4000 * MIB,
    )
    d_os = DiskInfo(
        "nvme0n1", "/dev/nvme0n1", 10000 * MIB, "9,8 GB", "NVMe OS",
        pttype="gpt", is_system=True, layout=[p_efi, p_root],
    )
    d_tgt = DiskInfo(
        "sdb", "/dev/sdb", 20000 * MIB, "19,5 GB", "Target SSD",
        pttype="gpt", is_system=False, layout=[],
    )
    return [d_os, d_tgt]


def test_backup_pipeline_restore_os_lock_and_clone_layout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from megaparted.core.ops_backup import (
        build_backup_pipeline_argv,
        compute_clone_layout,
        restore_device_image,
    )

    disks = _sample_disks()
    out_img = tmp_path / "backup.img.zst"
    r_cmd, z_cmd = build_backup_pipeline_argv("nvme0n1p2", "ext4", out_img)
    assert "/dev/nvme0n1p2" in r_cmd
    assert "zstd" in z_cmd[0] and str(out_img) in z_cmd

    # Restore MUST block OS disk
    def block_sys(dev: str) -> None:
        raise DiskEngineError(ERR_SYSTEM_DISK_LOCKED, f"OS locked: {dev}")

    monkeypatch.setattr("megaparted.core.ops_backup.guard_not_system_device", block_sys)
    out_img.write_bytes(b"fake-zst")
    with pytest.raises(DiskEngineError) as exc:
        restore_device_image(out_img, "nvme0n1p2")
    assert exc.value.code == ERR_SYSTEM_DISK_LOCKED

    # Clone Settings layout calculations: without_resizing vs fit_entire_disk
    same = compute_clone_layout(disks[0], 20000 * MIB, "without_resizing")
    fit = compute_clone_layout(disks[0], 20000 * MIB, "fit_entire_disk")
    assert len(same) == 2 and len(fit) == 2
    assert int(fit[1]["new_size_mb"]) > int(same[1]["new_size_mb"])


def test_boot_repair_scanner_and_photorec_argv(tmp_path: Path) -> None:
    from megaparted.core.ops_boot_repair import build_photorec_argv, scan_os_boot_entries

    disks = _sample_disks()
    entries = scan_os_boot_entries(disks)
    assert any(e.os_type == "EFI System" and e.part == "nvme0n1p1" for e in entries)
    assert any(e.os_type == "Linux OS" and e.part == "nvme0n1p2" for e in entries)

    argv = build_photorec_argv("sdb", tmp_path)
    assert "photorec" in argv and "/dev/sdb" in argv and str(tmp_path) in argv


@pytest.mark.usefixtures("qt_app")
def test_task9_dialogs_construct_cleanly() -> None:
    from megaparted.ui.dialogs_backup import (
        BackupRestoreDialog,
        CloneSettingsDialog,
        MigrateOsDialog,
    )
    from megaparted.ui.dialogs_boot_repair import BootRepairDialog, DataRecoveryDialog

    disks = _sample_disks()
    for dlg in (
        BackupRestoreDialog(disks, "backup_part"),
        CloneSettingsDialog(disks[0], disks[1]),
        MigrateOsDialog(disks),
        BootRepairDialog(disks),
        DataRecoveryDialog(disks),
    ):
        assert dlg.windowTitle()
        dlg.close()
