"""TDD tests for device validation, OS-disk protection, unmount, and CLI output parsers."""

from __future__ import annotations

import json
import subprocess
from unittest.mock import MagicMock, patch

import pytest

from megaparted.core.errors import (
    ERR_DEVICE_BUSY,
    ERR_INVALID_DEVICE,
    ERR_PRIVILEGE_REQUIRED,
    ERR_SYSTEM_DISK_LOCKED,
    ERR_TOOL_FAILED,
    DiskEngineError,
)
from megaparted.core.safety import (
    check_sudo_ready,
    format_part_name,
    is_system_device,
    sanitize_label,
    split_part_name,
    unmount_device,
    validate_dev_name,
)
from megaparted.core.scanner import (
    parse_dumpe2fs_info,
    parse_ntfsinfo_used,
    parse_parted_free,
    parse_resize2fs_min_blocks,
)


@pytest.mark.parametrize(
    "bad_name",
    ["", "../sda", "/dev/sda", "sda;rm", "sd a", "sda\n", "sd$1", "a/b"],
)
def test_validate_dev_name_rejects_bad_input(bad_name: str) -> None:
    with pytest.raises(DiskEngineError) as exc:
        validate_dev_name(bad_name)
    assert exc.value.code == ERR_INVALID_DEVICE


@pytest.mark.parametrize(
    ("part", "expected"),
    [
        ("sda1", ("sda", "1")),
        ("vdb12", ("vdb", "12")),
        ("nvme0n1p3", ("nvme0n1", "3")),
        ("mmcblk0p1", ("mmcblk0", "1")),
        ("loop0p2", ("loop0", "2")),
    ],
)
def test_split_part_name_valid(part: str, expected: tuple[str, str]) -> None:
    assert split_part_name(part) == expected


@pytest.mark.parametrize(
    "bad_part",
    ["sda", "sda0", "nvme0n1", "mmcblk0", "loop0", "loop1", "../sda1", "123"],
)
def test_split_part_name_rejects_whole_disk_or_bad(bad_part: str) -> None:
    with pytest.raises(DiskEngineError) as exc:
        split_part_name(bad_part)
    assert exc.value.code == ERR_INVALID_DEVICE


def test_format_part_name() -> None:
    assert format_part_name("sda", "1") == "sda1"
    assert format_part_name("nvme0n1", "2") == "nvme0n1p2"
    assert format_part_name("loop0", "1") == "loop0p1"


def test_sanitize_label_limits() -> None:
    assert sanitize_label("my usb!@# 2026_long", "fat32") == "MYUSB2026_L"
    assert sanitize_label("ext4_label_1234567890", "ext4") == "ext4_label_12345"
    assert sanitize_label("ntfs_label_" + "x" * 40, "ntfs") == ("ntfs_label_" + "x" * 21)
    assert sanitize_label("exfat_label_" + "y" * 40, "exfat") == ("exfat_label_" + "y" * 20)
    assert sanitize_label("   !!!  ", "fat32") == ""


@patch("megaparted.core.safety.subprocess.run")
def test_check_sudo_ready_fails_with_privilege_code(mock_run: MagicMock) -> None:
    mock_run.return_value = subprocess.CompletedProcess(["sudo"], 1, "", "password required")
    with pytest.raises(DiskEngineError) as exc:
        check_sudo_ready()
    assert exc.value.code == ERR_PRIVILEGE_REQUIRED


@patch("megaparted.core.safety.subprocess.run")
def test_is_system_device_traces_parent_and_nested_lvm(mock_run: MagicMock) -> None:
    lsblk_tree = {
        "blockdevices": [
            {
                "name": "nvme0n1",
                "mountpoints": [None],
                "children": [
                    {
                        "name": "nvme0n1p2",
                        "mountpoints": [None],
                        "children": [{"name": "vg-root", "mountpoints": ["/"]}],
                    },
                    {"name": "nvme0n1p3", "mountpoints": ["/mnt/data"]},
                ],
            }
        ]
    }
    mock_run.side_effect = [
        subprocess.CompletedProcess(["lsblk"], 0, "nvme0n1\n", ""),
        subprocess.CompletedProcess(["lsblk"], 0, json.dumps(lsblk_tree), ""),
    ]
    assert is_system_device("nvme0n1p3") is True


@patch("megaparted.core.safety.subprocess.run")
def test_unmount_device_recursive_deepest_first_spaces_and_blocks_sys(mock_run: MagicMock) -> None:
    tree_ok = {
        "blockdevices": [
            {
                "path": "/dev/sdb",
                "mountpoints": [None],
                "children": [
                    {"path": "/dev/sdb1", "mountpoints": ["/media/user/DATA PRIBADI"]},
                    {
                        "path": "/dev/sdb2",
                        "mountpoints": ["/media/user/DATA PRIBADI/sub dir", "/mnt/bind"],
                    },
                ],
            }
        ]
    }
    mock_run.side_effect = [
        subprocess.CompletedProcess(["lsblk"], 0, json.dumps(tree_ok), ""),
        subprocess.CompletedProcess(["sudo"], 0, "", ""),
        subprocess.CompletedProcess(["sudo"], 0, "", ""),
        subprocess.CompletedProcess(["sudo"], 0, "", ""),
    ]
    unmount_device("sdb")
    umount_calls = [c.args[0] for c in mock_run.call_args_list[1:]]
    assert umount_calls == [
        ["sudo", "-n", "umount", "/media/user/DATA PRIBADI/sub dir"],
        ["sudo", "-n", "umount", "/media/user/DATA PRIBADI"],
        ["sudo", "-n", "umount", "/mnt/bind"],
    ]

    mock_run.reset_mock()
    tree_sys = {"blockdevices": [{"path": "/dev/sda1", "mountpoints": ["/"]}]}
    mock_run.side_effect = [
        subprocess.CompletedProcess(["lsblk"], 0, json.dumps(tree_sys), ""),
    ]
    with pytest.raises(DiskEngineError) as exc:
        unmount_device("sda1")
    assert exc.value.code == ERR_SYSTEM_DISK_LOCKED

    mock_run.reset_mock()
    tree_busy = {"blockdevices": [{"path": "/dev/sdb1", "mountpoints": ["/mnt/busy"]}]}
    mock_run.side_effect = [
        subprocess.CompletedProcess(["lsblk"], 0, json.dumps(tree_busy), ""),
        subprocess.CompletedProcess(["sudo"], 32, "", "target is busy"),
    ]
    with pytest.raises(DiskEngineError) as exc_busy:
        unmount_device("sdb1")
    assert exc_busy.value.code == ERR_DEVICE_BUSY


def test_parse_dumpe2fs_and_resize2fs_min_blocks() -> None:
    dumpe2fs_out = (
        "dumpe2fs 1.47.2 (1-Jan-2025)\n"
        "Block count:              65536\n"
        "Free blocks:              50000\n"
        "Block size:               1024\n"
    )
    info = parse_dumpe2fs_info(dumpe2fs_out)
    assert info == (65536, 50000, 1024)

    r2fs_out = (
        "resize2fs 1.47.2 (1-Jan-2025)\n"
        "Estimated minimum size of the filesystem: 18432\n"
    )
    assert parse_resize2fs_min_blocks(r2fs_out) == 18432

    with pytest.raises(DiskEngineError) as exc:
        parse_resize2fs_min_blocks("resize2fs 1.47.2 (1-Jan-2025)\nunexpected error\n")
    assert exc.value.code == ERR_TOOL_FAILED


def test_parse_ntfsinfo_and_parted_free() -> None:
    ntfs_out = (
        "Volume Information\n"
        "\tCluster Size: 4096\n"
        "\tVolume Size in Clusters: 50000\n"
        "\tFree Clusters: 40000 (80.0%)\n"
    )
    assert parse_ntfsinfo_used(ntfs_out) == 10000 * 4096

    parted_out = (
        "BYT;\n"
        "/dev/sdb:536870912B:scsi:512:512:gpt:Test:;\n"
        "1:17408B:1048575B:1031168B:free;\n"
        "1:1048576B:209715199B:208666624B:ext4:data:;\n"
        "1:209715200B:536853503B:327138304B:free;\n"
    )
    entries = parse_parted_free(parted_out)
    assert len(entries) == 3
    assert entries[1]["num"] == "1"
    assert entries[1]["start_b"] == 1048576
    assert entries[2]["type"] == "free"
