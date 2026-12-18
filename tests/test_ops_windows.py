"""TDD tests for UEFI Boot Manager, chntpw SAM Password Reset, and BitLocker Unlock."""

from __future__ import annotations

from subprocess import CompletedProcess
from unittest.mock import patch

import pytest

from megaparted.core.errors import ERR_INVALID_DEVICE, ERR_SYSTEM_DISK_LOCKED, DiskEngineError
from megaparted.core.ops_uefi import (
    delete_uefi_entry,
    parse_efibootmgr,
    set_uefi_boot_order,
)
from megaparted.core.ops_windows import (
    parse_chntpw_users,
    reset_windows_user_password,
    validate_bitlocker_secret,
)


def test_parse_efibootmgr_and_strict_hex_validation() -> None:
    sample = (
        "BootCurrent: 0006\n"
        "BootNext: 0000\n"
        "Timeout: 1 seconds\n"
        "BootOrder: 0006,0000,0001\n"
        "Boot0000* Windows Boot Manager\tHD(1,GPT,abc)/\\EFI\\MICROSOFT\\BOOT\\BOOTMGFW.EFI\n"
        "Boot0001  UEFI PXE\tPciRoot(0x0)\n"
        "Boot0006* Kubuntu\tHD(5,GPT,def)/\\EFI\\UBUNTU\\SHIMX64.EFI\n"
    )
    st = parse_efibootmgr(sample)
    assert st.current == "0006"
    assert st.next_boot == "0000"
    assert st.order == ["0006", "0000", "0001"]
    assert len(st.entries) == 3
    assert st.entries[0].boot_num == "0000"
    assert st.entries[0].active is True
    assert st.entries[0].is_next is True
    assert st.entries[1].active is False
    assert st.entries[2].is_current is True

    with (
        patch("megaparted.core.ops_uefi.check_sudo_ready"),
        patch("megaparted.core.ops_uefi.find_tool", return_value="/usr/bin/efibootmgr"),
    ):
        with pytest.raises(DiskEngineError) as exc_bad:
            delete_uefi_entry("0000;rm -rf")
        assert exc_bad.value.code == ERR_INVALID_DEVICE

        with patch(
            "megaparted.core.ops_uefi.subprocess.run",
            return_value=CompletedProcess([], 0, "", ""),
        ) as mock_run:
            set_uefi_boot_order(["0000", "0006"])
            cmd = mock_run.call_args[0][0]
            assert "-o" in cmd and "0000,0006" in cmd


def test_parse_chntpw_users_and_os_guard() -> None:
    sample = (
        "chntpw version 1.00 140201\n"
        "| RID -|---------- Username ------------| Admin? |- Lock? --|\n"
        "| 01f4 | Administrator                  | ADMIN  | dis/lock |\n"
        "| 01f5 | Guest                          |        | dis/lock |\n"
        "| 03e9 | Hizam User                     | ADMIN  |          |\n"
    )
    users = parse_chntpw_users(sample)
    assert len(users) == 3
    assert users[0].rid == "01f4"
    assert users[0].username == "Administrator"
    assert users[0].is_admin is True
    assert users[0].is_locked is True
    assert users[2].rid == "03e9"
    assert users[2].username == "Hizam User"
    assert users[2].is_locked is False

    with (
        patch("megaparted.core.ops_windows.check_sudo_ready"),
        patch(
            "megaparted.core.ops_windows.guard_not_system_device",
            side_effect=DiskEngineError(ERR_SYSTEM_DISK_LOCKED, "locked"),
        ),
    ):
        with pytest.raises(DiskEngineError) as exc_os:
            reset_windows_user_password("nvme0n1p3", "03e9")
        assert exc_os.value.code == ERR_SYSTEM_DISK_LOCKED


def test_validate_bitlocker_secret() -> None:
    good_key = "123456-234567-345678-456789-567890-678901-789012-890123"
    assert validate_bitlocker_secret(good_key, use_user_password=False) == good_key

    with pytest.raises(DiskEngineError) as exc_bad_key:
        validate_bitlocker_secret("1234-bad-key", use_user_password=False)
    assert exc_bad_key.value.code == ERR_INVALID_DEVICE

    assert validate_bitlocker_secret("MyWinPass123", use_user_password=True) == "MyWinPass123"
    with pytest.raises(DiskEngineError) as exc_empty:
        validate_bitlocker_secret("   ", use_user_password=True)
    assert exc_empty.value.code == ERR_INVALID_DEVICE


def test_list_windows_sam_reuses_existing_mount_without_remounting(tmp_path) -> None:
    import json

    from megaparted.core.ops_windows import list_windows_sam_users

    cfg = tmp_path / "Windows" / "System32" / "config"
    cfg.mkdir(parents=True)
    (cfg / "SAM").write_bytes(b"regf")

    lsblk_json = json.dumps({"blockdevices": [{"mountpoints": [str(tmp_path)]}]})
    chntpw_out = "| 03e9 | BenchUser | ADMIN | |\n"
    seen_cmds: list[list[str]] = []

    def fake_run(argv: list[str], **_kw: object) -> CompletedProcess[str]:
        seen_cmds.append(list(argv))
        if "lsblk" in argv:
            return CompletedProcess(argv, 0, lsblk_json, "")
        return CompletedProcess(argv, 0, chntpw_out, "")

    with (
        patch("megaparted.core.ops_windows.check_sudo_ready"),
        patch("megaparted.core.ops_windows.find_tool", return_value="/usr/sbin/chntpw"),
        patch("megaparted.core.ops_windows.subprocess.run", side_effect=fake_run),
    ):
        users = list_windows_sam_users("sdb1")

    assert len(users) == 1 and users[0].username == "BenchUser"
    assert not any("mount" in c for c in seen_cmds)
