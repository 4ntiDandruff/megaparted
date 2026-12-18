"""TDD tests for Task 5: 12-item Advanced > operations, validation, OS lock & dialogs."""

from __future__ import annotations

import subprocess

import pytest

from megaparted.core.errors import (
    ERR_OUT_OF_BOUNDS,
    ERR_SYSTEM_DISK_LOCKED,
    ERR_UNSUPPORTED_FS,
    DiskEngineError,
)
from megaparted.core.models import DiskInfo, PartitionInfo

MIB = 1024 * 1024


def test_type_id_serial_hidden_active_os_lock_and_validation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from megaparted.core.ops_advanced_extra import (
        change_part_serial_uuid,
        change_part_type_id,
        check_partition_alignment,
        defrag_partition,
        set_part_active,
        set_part_hidden,
    )

    # OS disk lock blocks ALL write ops
    def block_sys(dev: str) -> None:
        raise DiskEngineError(ERR_SYSTEM_DISK_LOCKED, f"Locked: {dev}")

    monkeypatch.setattr("megaparted.core.ops_advanced_extra.guard_not_system_device", block_sys)
    for fn in (
        lambda: change_part_type_id("nvme0n1", "nvme0n1p1", "8300", "gpt"),
        lambda: change_part_serial_uuid("nvme0n1p1", "ext4", "random"),
        lambda: set_part_hidden("nvme0n1", "nvme0n1p1", True),
        lambda: set_part_active("nvme0n1", "nvme0n1p1"),
    ):
        with pytest.raises(DiskEngineError) as exc:
            fn()
        assert exc.value.code == ERR_SYSTEM_DISK_LOCKED

    # Non-OS disk: validate input sanitization & subprocess commands
    monkeypatch.setattr(
        "megaparted.core.ops_advanced_extra.guard_not_system_device", lambda _d: None
    )
    monkeypatch.setattr("megaparted.core.ops_advanced_extra.priv_prefix", list)
    called: list[list[str]] = []

    def fake_run(cmd, **_kw):
        called.append(list(cmd))
        return subprocess.CompletedProcess(cmd, 0, stdout="ok", stderr="")

    monkeypatch.setattr("megaparted.core.ops_advanced_extra.subprocess.run", fake_run)

    with pytest.raises(DiskEngineError) as bad_t:
        change_part_type_id("sdb", "sdb1", "83;rm -rf /", "gpt")
    assert bad_t.value.code == ERR_OUT_OF_BOUNDS

    change_part_type_id("sdb", "sdb1", "8300", "gpt")
    assert called[-1] == ["sgdisk", "-t", "1:8300", "/dev/sdb"]

    change_part_type_id("sdb", "sdb1", "0x07", "msdos")
    assert called[-1] == ["sfdisk", "--part-type", "/dev/sdb", "1", "07"]

    with pytest.raises(DiskEngineError) as bad_u:
        change_part_serial_uuid("sdb1", "ext4", "not-a-uuid")
    assert bad_u.value.code == ERR_OUT_OF_BOUNDS

    change_part_serial_uuid("sdb1", "ext4", "random")
    assert called[-1] == ["tune2fs", "-U", "random", "/dev/sdb1"]

    set_part_hidden("sdb", "sdb1", True)
    assert called[-1] == ["parted", "-s", "/dev/sdb", "set", "1", "hidden", "on"]

    set_part_active("sdb", "sdb1")
    assert called[-1] == ["parted", "-s", "/dev/sdb", "set", "1", "boot", "on"]

    defrag_partition("sdb1", "ext4", "/mnt/data")
    assert called[-1] == ["e4defrag", "/mnt/data"]

    with pytest.raises(DiskEngineError) as bad_fs:
        defrag_partition("sdb1", "fat32", "/mnt/usb")
    assert bad_fs.value.code == ERR_UNSUPPORTED_FS

    # Alignment math
    p_ok = PartitionInfo("sdb1", "sdb", False, 1 * MIB, 100 * MIB - 1, 99 * MIB, "99,0 MB", "ext4")
    p_bad = PartitionInfo("sdb2", "sdb", False, 512 * 63, 100 * MIB, 99 * MIB, "99,0 MB", "ext4")
    assert check_partition_alignment(p_ok)["aligned_4k"] is True
    assert check_partition_alignment(p_bad)["aligned_4k"] is False


@pytest.mark.usefixtures("qt_app")
def test_advanced_12_item_submenu_and_dialogs() -> None:
    from PyQt6.QtWidgets import QWidget

    from megaparted.ui.context_menu import ADVANCED_PARTITION_ITEMS, build_context_menu
    from megaparted.ui.dialogs_advanced import (
        AlignCheckDialog,
        MountpointDialog,
        SerialUuidDialog,
        TypeIdDialog,
    )

    assert len(ADVANCED_PARTITION_ITEMS) == 12
    p1 = PartitionInfo("sdb1", "sdb", False, 1 * MIB, 501 * MIB - 1, 500 * MIB, "500,0 MB", "ext4")
    disk = DiskInfo("sdb", "/dev/sdb", 1000 * MIB, "1,0 GB", pttype="gpt", layout=[p1])

    host = QWidget()
    menu = build_context_menu(host, disk, p1, True, False, lambda _k: None)
    submenus = [a.menu() for a in menu.actions() if a.menu() is not None]
    adv = next((m for m in submenus if "Advanced" in m.title()), None)
    assert adv is not None
    assert len([a for a in adv.actions() if not a.isSeparator()]) == 12

    for dlg in (
        TypeIdDialog(disk, p1),
        SerialUuidDialog(p1),
        MountpointDialog(p1),
        AlignCheckDialog(p1),
    ):
        assert dlg.windowTitle()
        dlg.close()
    host.close()
