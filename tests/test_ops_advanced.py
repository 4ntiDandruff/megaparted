"""TDD tests for Move, Split, Merge, Allocate, Flags, Convert MBR<->GPT, and BTRFS/swap."""

from __future__ import annotations

from subprocess import CompletedProcess
from unittest.mock import patch

import pytest

from megaparted.core.errors import (
    ERR_INVALID_PTTYPE,
    ERR_OUT_OF_BOUNDS,
    ERR_SYSTEM_DISK_LOCKED,
    ERR_UNSUPPORTED_FS,
    DiskEngineError,
)
from megaparted.core.ops_advanced import (
    ALLOWED_FLAGS,
    convert_partition_table_task,
    set_partition_flags_task,
)
from megaparted.core.ops_partition import change_label_task, format_partition_task
from megaparted.core.ops_resize import move_and_resize_partition_task
from megaparted.core.scanner import parse_parted_free

MIB = 1024 * 1024


def _ok(stdout: str = "") -> CompletedProcess[str]:
    return CompletedProcess(args=[], returncode=0, stdout=stdout, stderr="")


def test_parse_parted_free_extracts_flags() -> None:
    sample = (
        "BYT;\n"
        "/dev/sdb:314572800B:scsi:512:512:gpt:Test:;\n"
        "1:1048576B:105906175B:104857600B:fat32:EFI:boot, esp;\n"
        "1:105906176B:314555903B:208649728B:free;\n"
    )
    entries = parse_parted_free(sample)
    assert len(entries) == 2
    assert entries[0]["flags"] == ["boot", "esp"]
    assert entries[1]["flags"] == []


def test_format_and_label_btrfs_and_swap() -> None:
    seen: list[list[str]] = []

    def fake_run(argv: list[str], **_kwargs: object) -> CompletedProcess[str]:
        seen.append(list(argv))
        return _ok()

    with (
        patch("megaparted.core.ops_partition.check_sudo_ready"),
        patch("megaparted.core.ops_partition.guard_not_system_device"),
        patch("megaparted.core.ops_partition.unmount_device"),
        patch("megaparted.core.ops_partition.reload_kernel_partition_table"),
        patch("megaparted.core.ops_partition.subprocess.run", side_effect=fake_run),
    ):
        msg_b = format_partition_task("sdb1", "btrfs", "BTRFS_DATA")
        msg_s = format_partition_task("sdb2", "linux-swap", "SWAP1")
        msg_lb = change_label_task("sdb1", "btrfs", "NEWBTRFS")
        msg_ls = change_label_task("sdb2", "linux-swap", "NEWSWAP")

    assert "BTRFS" in msg_b
    assert "LINUX-SWAP" in msg_s
    assert "NEWBTRFS" in msg_lb
    assert "NEWSWAP" in msg_ls
    assert any("mkfs.btrfs" in cmd for cmd in seen)
    assert any("mkswap" in cmd for cmd in seen)
    assert any("btrfs" in cmd and "label" in cmd for cmd in seen)
    assert any("swaplabel" in cmd for cmd in seen)


def test_set_partition_flags_validates_and_runs_parted() -> None:
    seen: list[list[str]] = []

    def fake_run(argv: list[str], **_kwargs: object) -> CompletedProcess[str]:
        seen.append(list(argv))
        if "print" in argv:
            return _ok(
                "BYT;\n/dev/sdb:1000B:scsi:512:512:gpt:T:;\n"
                "1:1048576B:105906175B:104857600B:fat32:EFI:boot;\n"
            )
        return _ok()

    with (
        patch("megaparted.core.ops_table.check_sudo_ready"),
        patch("megaparted.core.ops_table.guard_not_system_device"),
        patch("megaparted.core.ops_table.reload_kernel_partition_table"),
        patch("megaparted.core.ops_table.subprocess.run", side_effect=fake_run),
    ):
        msg = set_partition_flags_task("sdb", "sdb1", ["boot", "esp"])
        assert "esp" in msg
        assert "esp" in ALLOWED_FLAGS

        with pytest.raises(DiskEngineError) as exc:
            set_partition_flags_task("sdb", "sdb1", ["invalid_flag_xyz"])
        assert exc.value.code == ERR_UNSUPPORTED_FS

    assert any("set" in c and "esp" in c and "on" in c for c in seen)


def test_convert_partition_table_guards_and_sgdisk_calls() -> None:
    seen: list[list[str]] = []

    def fake_run(argv: list[str], **_kwargs: object) -> CompletedProcess[str]:
        seen.append(list(argv))
        if "PTTYPE" in argv:
            return _ok("dos\n")
        if "print" in argv:
            return _ok(
                "BYT;\n/dev/sdb:500000000B:scsi:512:512:msdos:T:;\n"
                "1:1048576B:105906175B:104857600B:ext4::;\n"
            )
        return _ok()

    with (
        patch("megaparted.core.ops_table.check_sudo_ready"),
        patch("megaparted.core.ops_table.guard_not_system_device"),
        patch("megaparted.core.ops_table.unmount_device"),
        patch("megaparted.core.ops_table.reload_kernel_partition_table"),
        patch("megaparted.core.ops_table.subprocess.run", side_effect=fake_run),
    ):
        msg = convert_partition_table_task("sdb", "gpt")
        assert "GPT" in msg
        assert any("sgdisk" in c and "-g" in c for c in seen)

        with pytest.raises(DiskEngineError) as exc_bad:
            convert_partition_table_task("sdb", "invalid")
        assert exc_bad.value.code == ERR_INVALID_PTTYPE

    # Reject GPT -> MBR when >4 partitions exist
    def fake_five_parts(argv: list[str], **_kwargs: object) -> CompletedProcess[str]:
        if "PTTYPE" in argv:
            return _ok("gpt\n")
        if "print" in argv:
            rows = "\n".join(
                f"{i}:{i * 10 * MIB}B:{(i + 1) * 10 * MIB - 1}B:{10 * MIB}B:ext4::;"
                for i in range(1, 6)
            )
            return _ok(f"BYT;\n/dev/sdb:{100 * MIB}B:scsi:512:512:gpt:T:;\n{rows}\n")
        return _ok()

    with (
        patch("megaparted.core.ops_table.check_sudo_ready"),
        patch("megaparted.core.ops_table.guard_not_system_device"),
        patch("megaparted.core.ops_table.unmount_device"),
        patch("megaparted.core.ops_table.subprocess.run", side_effect=fake_five_parts),
    ):
        with pytest.raises(DiskEngineError) as exc_5:
            convert_partition_table_task("sdb", "msdos")
        assert exc_5.value.code == ERR_OUT_OF_BOUNDS


def test_convert_blocks_os_disk() -> None:
    with (
        patch("megaparted.core.ops_table.check_sudo_ready"),
        patch(
            "megaparted.core.ops_table.guard_not_system_device",
            side_effect=DiskEngineError(ERR_SYSTEM_DISK_LOCKED, "locked"),
        ),
    ):
        with pytest.raises(DiskEngineError) as exc:
            convert_partition_table_task("nvme0n1", "gpt")
        assert exc.value.code == ERR_SYSTEM_DISK_LOCKED


def test_move_and_resize_calls_sfdisk_move_data() -> None:
    seen: list[tuple[list[str], str | None]] = []

    def fake_run(argv: list[str], **kwargs: object) -> CompletedProcess[str]:
        seen.append((list(argv), kwargs.get("input")))  # type: ignore[arg-type]
        if "FSTYPE" in argv:
            return _ok("ext4\n")
        if "LOG-SEC" in argv:
            return _ok("512\n")
        if "print" in argv:
            return _ok(
                f"BYT;\n/dev/sdb:{500 * MIB}B:scsi:512:512:gpt:T:;\n"
                f"1:{1 * MIB}B:{50 * MIB - 1}B:{49 * MIB}B:free;\n"
                f"1:{50 * MIB}B:{150 * MIB - 1}B:{100 * MIB}B:ext4::;\n"
                f"1:{150 * MIB}B:{499 * MIB - 1}B:{349 * MIB}B:free;\n"
            )
        return _ok()

    with (
        patch("megaparted.core.ops_resize.check_sudo_ready"),
        patch("megaparted.core.ops_resize.guard_not_system_device"),
        patch("megaparted.core.ops_resize.unmount_device"),
        patch("megaparted.core.ops_resize.reload_kernel_partition_table"),
        patch("megaparted.core.ops_resize.subprocess.run", side_effect=fake_run),
    ):
        msg = move_and_resize_partition_task("sdb", "sdb1", 10 * MIB, 100)
        assert "moved" in msg.lower() or "resized" in msg.lower()

    sfdisk_calls = [(cmd, inp) for cmd, inp in seen if "sfdisk" in cmd]
    assert len(sfdisk_calls) == 1
    assert "--move-data" in sfdisk_calls[0][0]
    assert "--move-use-fsync" in sfdisk_calls[0][0]
    assert sfdisk_calls[0][1] == f"{(10 * MIB) // 512},\n"
