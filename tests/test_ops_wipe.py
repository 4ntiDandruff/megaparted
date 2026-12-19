"""TDD tests for Task 7: 4-Method Wipe, Shred Files critical-root guard & SSD Secure Erase."""

from __future__ import annotations

import threading
from pathlib import Path

import pytest

from megaparted.core.errors import ERR_OUT_OF_BOUNDS, ERR_SYSTEM_DISK_LOCKED, DiskEngineError
from megaparted.core.models import DiskInfo


def test_wipe_methods_os_lock_pass_bounds_and_cancel(monkeypatch: pytest.MonkeyPatch) -> None:
    from megaparted.core.ops_wipe import (
        WIPE_METHODS,
        ssd_secure_erase,
        wipe_block_device,
    )

    assert set(WIPE_METHODS.keys()) == {"zero", "random", "dod", "gutmann"}
    assert WIPE_METHODS["zero"].safety == 1 and WIPE_METHODS["zero"].speed == 4
    assert WIPE_METHODS["gutmann"].default_passes == 35 and WIPE_METHODS["gutmann"].safety == 4

    def block_sys(dev: str) -> None:
        raise DiskEngineError(ERR_SYSTEM_DISK_LOCKED, f"OS locked: {dev}")

    monkeypatch.setattr("megaparted.core.ops_wipe.guard_not_system_device", block_sys)
    with pytest.raises(DiskEngineError) as exc:
        wipe_block_device("nvme0n1", "zero")
    assert exc.value.code == ERR_SYSTEM_DISK_LOCKED

    os_disk = DiskInfo("nvme0n1", "/dev/nvme0n1", 10**11, "100,0 GB", is_system=True, is_ssd=True)
    with pytest.raises(DiskEngineError) as exc2:
        ssd_secure_erase(os_disk)
    assert exc2.value.code == ERR_SYSTEM_DISK_LOCKED

    # Non-OS disk validates pass bounds & cancels before subprocess
    monkeypatch.setattr("megaparted.core.ops_wipe.guard_not_system_device", lambda _d: None)
    monkeypatch.setattr("megaparted.core.ops_wipe.unmount_device", lambda _d: None)
    monkeypatch.setattr("megaparted.core.ops_wipe.priv_prefix", list)

    with pytest.raises(DiskEngineError) as bad_p:
        wipe_block_device("sdb", "dod", passes=99)
    assert bad_p.value.code == ERR_OUT_OF_BOUNDS

    ev = threading.Event()
    ev.set()
    msg = wipe_block_device("sdb", "zero", cancel_ev=ev)
    assert "cancel" in msg.lower()

    called: list[list[str]] = []

    class _OkPopen:
        def __init__(self, cmd, **_kw) -> None:
            called.append(list(cmd))
            self.returncode = 0

        def poll(self) -> int:
            return 0

        def wait(self, _timeout=None) -> int:
            return 0

    monkeypatch.setattr("megaparted.core.ops_wipe.subprocess.Popen", _OkPopen)
    wipe_block_device("sdb", "dod", passes=5)
    assert called[-1] == ["shred", "-n", "5", "-z", "/dev/sdb"]


def test_shred_paths_blocks_system_roots_and_destroys_tmp_file(tmp_path: Path) -> None:
    from megaparted.core.ops_wipe import assert_safe_shred_path, shred_paths

    for bad in ("/", "/etc", "/etc/passwd", "/usr/bin", "/boot", "/var/lib/dpkg", "/dev/sda"):
        with pytest.raises(DiskEngineError) as exc:
            assert_safe_shred_path(bad)
        assert exc.value.code == ERR_SYSTEM_DISK_LOCKED

    victim = tmp_path / "secret.txt"
    victim.write_text("top-secret-service-note", encoding="utf-8")
    count = shred_paths([victim], passes=1)
    assert count == 1
    assert not victim.exists()


@pytest.mark.usefixtures("qt_app")
def test_task7_wipe_dialogs_construct_cleanly() -> None:
    from megaparted.ui.dialogs_wipe import (
        ShredFilesDialog,
        SsdSecureEraseDialog,
        WipeMethodDialog,
    )

    d = DiskInfo("sdb", "/dev/sdb", 10**10, "10,0 GB", model="Samsung 870", is_ssd=True)
    w = WipeMethodDialog("Disk /dev/sdb", "sdb")
    assert len(w.method_radios) == 4
    w.close()

    s = ShredFilesDialog()
    assert s.windowTitle() == "Shred Files"
    s.close()

    e = SsdSecureEraseDialog([d])
    assert e.windowTitle() == "SSD Secure Erase"
    e.close()
