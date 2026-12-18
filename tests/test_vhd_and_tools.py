"""TDD tests for Task 10: VHD create/attach/detach, ISO writer OS lock, UEFI JSON & Readiness."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from megaparted.core.errors import ERR_SYSTEM_DISK_LOCKED, DiskEngineError
from megaparted.core.models import DiskInfo


def test_vhd_create_attach_detach_and_iso_os_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from megaparted.core.ops_users import (
        check_hw_win11_readiness,
        list_local_users_groups,
        write_iso_to_usb,
    )
    from megaparted.core.ops_vhd import (
        attach_virtual_disk,
        create_virtual_disk,
        detach_virtual_disk,
    )

    # Create real raw .img in tmp_path
    img = create_virtual_disk(tmp_path / "test_vhd.img", size_mb=4, fmt="raw")
    assert img.is_file() and img.stat().st_size == 4 * 1024 * 1024

    # Mock attach/detach argv verification
    called: list[list[str]] = []
    monkeypatch.setattr("megaparted.core.ops_vhd.priv_prefix", list)

    def fake_run(cmd, **_kw):
        called.append(list(cmd))
        out = "/dev/loop9\n" if "losetup" in cmd and "--find" in cmd else ""
        return subprocess.CompletedProcess(cmd, 0, stdout=out, stderr="")

    monkeypatch.setattr("megaparted.core.ops_vhd.subprocess.run", fake_run)
    dev = attach_virtual_disk(img)
    assert dev == "/dev/loop9"
    detach_virtual_disk("/dev/loop9")
    assert called[-1] == ["losetup", "-d", "/dev/loop9"]

    # ISO writer MUST block OS disk
    iso = tmp_path / "live.iso"
    iso.write_bytes(b"ISO9660")
    os_disk = DiskInfo("nvme0n1", "/dev/nvme0n1", 10**11, "100,0 GB", is_system=True)
    with pytest.raises(DiskEngineError) as exc:
        write_iso_to_usb(iso, os_disk)
    assert exc.value.code == ERR_SYSTEM_DISK_LOCKED

    # Local users & hardware readiness checks return structured data
    users = list_local_users_groups()
    assert len(users) >= 1
    checks = check_hw_win11_readiness()
    assert len(checks) >= 6
    assert any(c["item"] == "UEFI Firmware" for c in checks)


def test_uefi_backup_restore_json_roundtrip() -> None:
    from megaparted.core.ops_uefi import (
        EfiBootEntry,
        EfiBootState,
        export_uefi_state_json,
        parse_uefi_backup_json,
    )

    st = EfiBootState(
        current="0001",
        next_boot="0002",
        order=["0001", "0002"],
        entries=[
            EfiBootEntry("0001", "Ubuntu", True, "HD(1)/EFI/ubuntu/grubx64.efi", True, False),
            EfiBootEntry("0002", "Windows", True, "HD(1)/EFI/Microsoft/bootmgfw.efi", False, True),
        ],
    )
    raw = export_uefi_state_json(st)
    assert parse_uefi_backup_json(raw) == ["0001", "0002"]


@pytest.mark.usefixtures("qt_app")
def test_task10_dialogs_and_upgraded_uefi_tab() -> None:
    from megaparted.ui.dialogs_tools_extra import (
        BootableMediaDialog,
        ExtendWizardDialog,
        ReadinessDialog,
        UsersGroupsDialog,
    )
    from megaparted.ui.dialogs_vhd import VirtualDiskDialog
    from megaparted.ui.tab_uefi import UefiBootTab

    d = DiskInfo("sdb", "/dev/sdb", 8 * 1024**3, "8,0 GB", is_usb=True)
    for dlg in (
        VirtualDiskDialog("create"),
        BootableMediaDialog([d]),
        ExtendWizardDialog([d]),
        UsersGroupsDialog(),
        ReadinessDialog(),
    ):
        assert dlg.windowTitle()
        dlg.close()

    tab = UefiBootTab(available=False)
    assert tab.btn_backup is not None and tab.btn_restore is not None
    assert tab.chk_firmware is not None
    tab.close()
