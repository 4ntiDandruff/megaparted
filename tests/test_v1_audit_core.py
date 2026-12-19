"""Core regression tests for v1.0.0 deep functional audit bugfixes."""

from __future__ import annotations

import subprocess
import threading
from pathlib import Path

import pytest

from megaparted.core.errors import ERR_OUT_OF_BOUNDS, ERR_TOOL_FAILED, DiskEngineError
from megaparted.core.models import DiskInfo, PartitionInfo, QueuedOp


def sample_audit_disk(is_system: bool = False) -> DiskInfo:
    mib = 1024 * 1024
    p1 = PartitionInfo(
        "sdb1", "sdb", False, mib, 401 * mib - 1, 400 * mib, "400,0 MB",
        fstype="ext4", label="DATA1", fs_used=100 * mib,
    )
    p2 = PartitionInfo(
        "sdb2", "sdb", False, 401 * mib, 801 * mib - 1, 400 * mib, "400,0 MB",
        fstype="ext4", label="DATA2", fs_used=50 * mib,
    )
    p3 = PartitionInfo(
        "sdb3", "sdb", False, 801 * mib, 1001 * mib - 1, 200 * mib, "200,0 MB",
        fstype="ext4", label="DATA3", fs_used=20 * mib,
    )
    return DiskInfo(
        name="sdb", path="/dev/sdb", size=1024 * mib, size_human="1,0 GB",
        pttype="gpt", is_system=is_system, temp_c=40, layout=[p1, p2, p3],
    )


def test_backup_partclone_detection_restore_argv_and_empty_guard(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from megaparted.core import ops_backup

    monkeypatch.setattr(ops_backup, "priv_prefix", list)
    monkeypatch.setattr(ops_backup, "find_tool", lambda n: f"/usr/sbin/{n}")

    r_pc = ops_backup.build_restore_writer_argv("sdb1", is_partclone=True)
    assert r_pc[0] == "/usr/sbin/partclone.restore"
    assert "-s" in r_pc and "-o" in r_pc and "/dev/sdb1" in r_pc

    r_raw = ops_backup.build_restore_writer_argv("sdb1", is_partclone=False)
    assert r_raw[0] == "dd" and "of=/dev/sdb1" in r_raw

    monkeypatch.setattr(ops_backup, "find_tool", lambda _n: None)
    with pytest.raises(DiskEngineError) as exc_miss:
        ops_backup.build_restore_writer_argv("sdb1", is_partclone=True)
    assert exc_miss.value.code == ERR_TOOL_FAILED

    pc_zst = tmp_path / "pc.img.zst"
    raw_zst = tmp_path / "raw.img.zst"
    subprocess.run(
        ["zstd", "-q", "-o", str(pc_zst)], input=b"partclone-image\x00test", check=True
    )
    subprocess.run(
        ["zstd", "-q", "-o", str(raw_zst)], input=b"\x00\x01RAWDISKDATA0000", check=True
    )
    assert ops_backup._detect_zst_partclone_image(pc_zst, "zstd") is True
    assert ops_backup._detect_zst_partclone_image(raw_zst, "zstd") is False

    with pytest.raises(DiskEngineError) as exc_e:
        ops_backup.backup_device_image("sdb1", "ext4", "")
    assert exc_e.value.code == ERR_OUT_OF_BOUNDS


def test_wipe_zero_real_error_and_midrun_cancel(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from megaparted.core import ops_users, ops_wipe

    monkeypatch.setattr(ops_wipe, "guard_not_system_device", lambda _d: None)
    monkeypatch.setattr(ops_wipe, "unmount_device", lambda _d: None)
    monkeypatch.setattr(ops_wipe, "priv_prefix", list)

    class _FailZeroPopen:
        def __init__(self, _cmd, **kw) -> None:
            self.returncode = 1
            if (err := kw.get("stderr")) and hasattr(err, "write"):
                err.write("dd: failed to open '/dev/sdb': Permission denied\n")

        def poll(self) -> int:
            return 1

        def wait(self, **_kw) -> int:
            return 1

    monkeypatch.setattr(ops_wipe.subprocess, "Popen", _FailZeroPopen)
    with pytest.raises(DiskEngineError) as exc_perm:
        ops_wipe.wipe_block_device("sdb", "zero")
    assert exc_perm.value.code == ERR_TOOL_FAILED

    terminated: list[bool] = []

    class _HangingPopen:
        def __init__(self, _cmd, **_kw) -> None:
            self.returncode: int | None = None

        def poll(self) -> int | None:
            return self.returncode

        def wait(self, timeout=None) -> int:
            if self.returncode is None:
                raise subprocess.TimeoutExpired("dd", timeout or 0.2)
            return self.returncode

        def terminate(self) -> None:
            terminated.append(True)
            self.returncode = -15

        def kill(self) -> None:
            self.returncode = -9

    monkeypatch.setattr(ops_wipe.subprocess, "Popen", _HangingPopen)
    ev = threading.Event()
    threading.Timer(0.05, ev.set).start()
    msg = ops_wipe.wipe_block_device("sdb", "zero", cancel_ev=ev)
    assert "cancel" in msg.lower() and terminated

    monkeypatch.setattr(ops_users, "guard_not_system_device", lambda _d: None)
    monkeypatch.setattr(ops_users, "unmount_device", lambda _d: None)
    monkeypatch.setattr(ops_users, "priv_prefix", list)
    iso = tmp_path / "live.iso"
    iso.write_bytes(b"ISO9660")
    ev2 = threading.Event()
    threading.Timer(0.05, ev2.set).start()
    msg2 = ops_users.write_iso_to_usb(iso, sample_audit_disk(), cancel_ev=ev2)
    assert "cancel" in msg2.lower() and len(terminated) >= 2


def test_move_folder_atomic_rollback_on_symlink_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from megaparted.core.ops_freeup import move_folder_with_symlink

    src = tmp_path / "app_data"
    src.mkdir()
    (src / "important.db").write_text("keep-me", encoding="utf-8")
    dst = tmp_path / "target_drive"
    dst.mkdir()

    def _boom_symlink(*_a, **_kw) -> None:
        raise OSError("FAT32 does not support symlinks")

    monkeypatch.setattr(Path, "symlink_to", _boom_symlink)
    with pytest.raises(DiskEngineError) as exc:
        move_folder_with_symlink(src, dst)
    assert exc.value.code == ERR_TOOL_FAILED
    assert src.is_dir() and not src.is_symlink()
    assert (src / "important.db").read_text(encoding="utf-8") == "keep-me"
    assert not (dst / "app_data").exists()


def test_vhd_free_nbd_selection_listing_and_empty_guard(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from megaparted.core import ops_vhd

    fake_sys = tmp_path / "sys_block"
    (fake_sys / "nbd0").mkdir(parents=True)
    (fake_sys / "nbd0" / "pid").write_text("4242\n", encoding="utf-8")
    (fake_sys / "nbd1").mkdir(parents=True)
    monkeypatch.setattr(ops_vhd, "SYS_BLOCK_ROOT", fake_sys)

    assert ops_vhd._find_free_nbd() == "/dev/nbd1"

    monkeypatch.setattr(
        ops_vhd.subprocess,
        "run",
        lambda *_a, **_k: subprocess.CompletedProcess(["losetup"], 0, '{"loopdevices":[]}', ""),
    )
    listed = ops_vhd.list_attached_virtual_disks()
    assert any(dev == "/dev/nbd0" for dev, _ in listed)

    with pytest.raises(DiskEngineError) as exc:
        ops_vhd.create_virtual_disk("", 16, "raw")
    assert exc.value.code == ERR_OUT_OF_BOUNDS


def test_mount_rejects_empty_relative_and_critical_subpaths() -> None:
    from megaparted.core.ops_advanced_extra import mount_or_unmount_part

    for bad in ("", "   ", "rel/mnt", "/etc/sub", "/usr/local/mnt", "/mnt/../etc"):
        with pytest.raises(DiskEngineError) as exc:
            mount_or_unmount_part("sdb1", bad)
        assert exc.value.code == ERR_OUT_OF_BOUNDS


def test_staging_enqueue_many_atomic_and_single_undo() -> None:
    from megaparted.ui.staging_state import StagingController

    st = StagingController()
    st.set_real_disks([sample_audit_disk()])
    op1 = QueuedOp("1", "label", "sdb", "sdb1", "Label sdb1", {"fs_type": "ext4", "new_label": "A"})
    op2 = QueuedOp("2", "label", "sdb", "sdb2", "Label sdb2", {"fs_type": "ext4", "new_label": "B"})
    bad = QueuedOp("3", "label", "sdb", "sdb99", "Bad", {"fs_type": "ext4", "new_label": "X"})

    with pytest.raises(DiskEngineError):
        st.enqueue_many([op1, bad])
    assert st.pending_ops == []

    st.enqueue_many([op1, op2])
    assert len(st.pending_ops) == 2
    assert st.undo() is True
    assert st.pending_ops == []


def test_format_wipe_before_invokes_zero_wipe(monkeypatch: pytest.MonkeyPatch) -> None:
    from megaparted.workers import task_worker

    order: list[str] = []
    monkeypatch.setattr(
        task_worker, "wipe_block_device", lambda p, m="zero": order.append(f"wipe:{p}:{m}") or "ok"
    )
    monkeypatch.setattr(
        task_worker,
        "format_partition_task",
        lambda p, fs, lbl: order.append(f"fmt:{p}:{fs}:{lbl}") or "formatted",
    )
    op = QueuedOp(
        "f1", "format", "sdb", "sdb1", "Format sdb1",
        {"fs_type": "ext4", "label": "DATA", "wipe_before": True},
    )
    task_worker.execute_staged_op(op, {})
    assert order == ["wipe:sdb1:zero", "fmt:sdb1:ext4:DATA"]
