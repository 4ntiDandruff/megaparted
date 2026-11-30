"""
MegaParted Hardware Disk Engine
Menggunakan lsblk, parted, wipefs, mkfs, dd, fatlabel, e2label, ntfslabel
Dijalankan langsung oleh backend native PyQt6 tanpa HTTP overhead.
"""
__version__ = "0.1.0"
import json
import re
import subprocess

def format_bytes(b: int) -> str:
    kb = 1024.0
    mb = kb * 1024.0
    gb = mb * 1024.0
    tb = gb * 1024.0
    if b >= tb:
        return f"{b / tb:.1f} TB"
    if b >= gb:
        return f"{b / gb:.1f} GB"
    if b >= mb:
        return f"{b / mb:.1f} MB"
    if b >= kb:
        return f"{b / kb:.1f} KB"
    return f"{b} B"

def validate_dev_name(name: str):
    if not name or not re.match(r"^[a-zA-Z0-9_\-]+$", name) or "/" in name or ".." in name:
        raise ValueError(f"Nama perangkat tidak valid: {name}")

def is_system_device(dev_name: str) -> bool:
    validate_dev_name(dev_name)
    res = subprocess.run(
        ["lsblk", "-J", "-o", "NAME,MOUNTPOINTS", f"/dev/{dev_name}"],
        capture_output=True,
        text=True
    )
    if res.returncode == 0:
        try:
            data = json.loads(res.stdout)
            def check_mounts(item):
                mounts = item.get("mountpoints") or []
                for m in mounts:
                    if m in ["/", "/boot", "/boot/efi", "[SWAP]"]:
                        return True
                for child in item.get("children", []):
                    if check_mounts(child):
                        return True
                return False

            for block in data.get("blockdevices", []):
                if check_mounts(block):
                    return True
        except Exception:
            pass
    return False

def unmount_device(dev_name: str):
    validate_dev_name(dev_name)
    res = subprocess.run(
        ["findmnt", "-rn", "-o", "TARGET", f"/dev/{dev_name}"],
        capture_output=True,
        text=True
    )
    if res.returncode == 0:
        for line in res.stdout.strip().splitlines():
            mountpoint = line.strip()
            if mountpoint in ["/", "/boot", "/boot/efi"]:
                raise RuntimeError(f"DILARANG: Tidak boleh unmount partisi sistem: {mountpoint}")
            umount_res = subprocess.run(["sudo", "-n", "umount", mountpoint], capture_output=True, text=True)
            if umount_res.returncode != 0:
                raise RuntimeError(f"Gagal unmount {mountpoint}: {umount_res.stderr}")


def reload_kernel_partition_table(disk: str):
    validate_dev_name(disk)
    dev_path = f"/dev/{disk}"
    subprocess.run(["sudo", "-n", "partprobe", dev_path], capture_output=True)
    subprocess.run(["sudo", "-n", "udevadm", "settle", "--timeout=3"], capture_output=True)

def get_disk_layout_with_free(disk_name: str, total_size: int, partitions: list) -> list:
    """Menggabungkan partisi dan unallocated space fisik di antara/di akhir partisi"""
    validate_dev_name(disk_name)
    dev_path = f"/dev/{disk_name}"
    
    res = subprocess.run(
        ["sudo", "-n", "parted", "-m", "-s", dev_path, "unit", "B", "print", "free"],
        capture_output=True,
        text=True
    )
    
    layout = []
    part_map = {p["name"]: p for p in partitions}

    if res.returncode == 0:
        lines = [l.strip().rstrip(";") for l in res.stdout.strip().splitlines() if l.strip()]
        for line in lines[2:]:
            parts = line.split(":")
            if len(parts) >= 5:
                try:
                    start_b = int(parts[1].rstrip("B"))
                    end_b = int(parts[2].rstrip("B"))
                    size_b = int(parts[3].rstrip("B"))
                except ValueError:
                    continue
                fs_or_type = parts[4].lower()

                # Lewati alignment gap kecil di bawah 1MB
                if fs_or_type == "free":
                    if size_b >= 1024 * 1024:
                        layout.append({
                            "is_unallocated": True,
                            "name": "Unallocated",
                            "start_b": start_b,
                            "end_b": end_b,
                            "size": size_b,
                            "size_human": format_bytes(size_b),
                            "fstype": None,
                            "label": "Unallocated",
                            "mountpoints": [],
                            "is_system": False
                        })
                else:
                    part_num = parts[0]
                    matched_part = None
                    expected_1 = f"{disk_name}{part_num}"
                    expected_2 = f"{disk_name}p{part_num}"
                    for p_name, p_data in part_map.items():
                        if p_name == expected_1 or p_name == expected_2:
                            matched_part = p_data
                            break

                    if matched_part:
                        p_copy = dict(matched_part)
                        p_copy["is_unallocated"] = False
                        p_copy["start_b"] = start_b
                        p_copy["end_b"] = end_b
                        layout.append(p_copy)
                    else:
                        layout.append({
                            "is_unallocated": False,
                            "name": f"{disk_name}{part_num}",
                            "start_b": start_b,
                            "end_b": end_b,
                            "size": size_b,
                            "size_human": format_bytes(size_b),
                            "fstype": fs_or_type if fs_or_type != "free" else None,
                            "label": None,
                            "mountpoints": [],
                            "is_system": False
                        })
    
    if not layout:
        for p in partitions:
            p_copy = dict(p)
            p_copy["is_unallocated"] = False
            layout.append(p_copy)
            
    return layout

def scan_all_disks() -> list:
    """Scan seluruh disk block device menggunakan lsblk -J dan parted"""
    cmd = [
        "lsblk", "-J", "-b",
        "-o", "NAME,PATH,SIZE,MODEL,SERIAL,TRAN,TYPE,FSTYPE,LABEL,UUID,MOUNTPOINTS,RM,ROTA"
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Gagal mengeksekusi lsblk: {res.stderr}")

    data = json.loads(res.stdout)
    blockdevices = data.get("blockdevices", [])
    disks = []

    for dev in blockdevices:
        if dev.get("type") != "disk":
            continue
        # Abaikan zram, loop, atau dev kosong
        if dev["name"].startswith("zram") or dev["name"].startswith("loop"):
            continue
        if dev.get("size", 0) == 0:
            continue

        raw_size = int(dev.get("size", 0))
        is_usb = (dev.get("tran") == "usb") or (dev.get("rm") in [True, 1, "1"])
        
        # Baca partition table type
        pttype = None
        try:
            pt_res = subprocess.run(
                ["lsblk", "-dno", "PTTYPE", dev["path"]],
                capture_output=True,
                text=True
            )
            if pt_res.returncode == 0:
                pttype = pt_res.stdout.strip() or None
        except Exception:
            pass

        partitions = []
        for child in dev.get("children", []):
            if child.get("type") == "part":
                p_size = int(child.get("size", 0))
                p_mounts = child.get("mountpoints") or []
                p_is_sys = any(m in ["/", "/boot", "/boot/efi", "[SWAP]"] for m in p_mounts)
                partitions.append({
                    "name": child["name"],
                    "path": child["path"],
                    "size": p_size,
                    "size_human": format_bytes(p_size),
                    "fstype": child.get("fstype"),
                    "label": child.get("label"),
                    "uuid": child.get("uuid"),
                    "mountpoints": p_mounts,
                    "is_system": p_is_sys
                })

        def has_sys_mount(item):
            for m in item.get("mountpoints") or []:
                if m in ["/", "/boot", "/boot/efi", "[SWAP]"]:
                    return True
            for ch in item.get("children") or []:
                if has_sys_mount(ch):
                    return True
            return False

        is_sys_disk = has_sys_mount(dev)
        layout = get_disk_layout_with_free(dev["name"], raw_size, partitions)

        disks.append({
            "name": dev["name"],
            "path": dev["path"],
            "size": raw_size,
            "size_human": format_bytes(raw_size),
            "model": (dev.get("model") or "").strip() or None,
            "serial": (dev.get("serial") or "").strip() or None,
            "tran": dev.get("tran"),
            "pttype": pttype,
            "is_usb": is_usb,
            "is_system": is_sys_disk,
            "partitions": partitions,
            "layout": layout
        })

    return disks

def format_partition_task(device: str, fs_type: str, label: str):
    validate_dev_name(device)
    if is_system_device(device):
        raise RuntimeError(f"DILARANG: Partisi {device} adalah bagian OS aktif!")

    unmount_device(device)
    dev_path = f"/dev/{device}"

    wipe = subprocess.run(["sudo", "-n", "wipefs", "-a", dev_path], capture_output=True, text=True)
    if wipe.returncode != 0:
        raise RuntimeError(f"Wipefs failed: {wipe.stderr}")

    raw_sanitized = re.sub(r"[^a-zA-Z0-9_\-]", "", label)
    fs = fs_type.lower()
    if fs in ["fat32", "vfat"]:
        sanitized_label = raw_sanitized[:11].upper()
    elif fs in ["ext4", "ext3", "ext2"]:
        sanitized_label = raw_sanitized[:16]
    elif fs in ["ntfs", "exfat"]:
        sanitized_label = raw_sanitized[:32]
    else:
        sanitized_label = raw_sanitized[:16]

    if fs in ["fat32", "vfat"]:
        cmd = ["sudo", "-n", "mkfs.vfat", "-F", "32"]
        if sanitized_label:
            cmd.extend(["-n", sanitized_label.upper()])
        cmd.append(dev_path)
    elif fs == "ntfs":
        cmd = ["sudo", "-n", "mkfs.ntfs", "-f"]
        if sanitized_label:
            cmd.extend(["-L", sanitized_label])
        cmd.append(dev_path)
    elif fs == "exfat":
        cmd = ["sudo", "-n", "mkfs.exfat"]
        if sanitized_label:
            cmd.extend(["-n", sanitized_label])
        cmd.append(dev_path)
    elif fs in ["ext4", "ext3", "ext2"]:
        cmd = ["sudo", "-n", f"mkfs.{fs}", "-F"]
        if sanitized_label:
            cmd.extend(["-L", sanitized_label])
        cmd.append(dev_path)
    else:
        raise ValueError(f"Sistem berkas '{fs_type}' belum didukung.")

    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Format gagal ({fs}): {res.stderr}")

    return f"Sukses format {device} ke {fs.upper()} (Label: {sanitized_label or '-'})"

def wipe_disk_task(disk: str, zero_fill: bool = False):
    validate_dev_name(disk)
    if is_system_device(disk):
        raise RuntimeError(f"DILARANG: Disk {disk} memuat sistem OS aktif!")

    unmount_device(disk)
    dev_path = f"/dev/{disk}"

    wipe = subprocess.run(["sudo", "-n", "wipefs", "-a", dev_path], capture_output=True, text=True)
    if wipe.returncode != 0:
        raise RuntimeError(f"Wipefs failed: {wipe.stderr}")

    if zero_fill:
        subprocess.run(["sudo", "-n", "dd", "if=/dev/zero", f"of={dev_path}", "bs=1M", "count=10", "status=none"])
    reload_kernel_partition_table(disk)

    return f"Sukses wipe disk {disk} clean"

def change_label_task(partition: str, fs_type: str, new_label: str):
    validate_dev_name(partition)
    dev_path = f"/dev/{partition}"
    sanitized = re.sub(r"[^a-zA-Z0-9_\-]", "", new_label)
    fs = fs_type.lower()

    if fs in ["fat32", "vfat"]:
        cmd = ["sudo", "-n", "fatlabel", dev_path, sanitized.upper()]
    elif fs in ["ext4", "ext3", "ext2"]:
        cmd = ["sudo", "-n", "e2label", dev_path, sanitized]
    elif fs == "ntfs":
        cmd = ["sudo", "-n", "ntfslabel", dev_path, sanitized]
    else:
        raise ValueError(f"Ubah label belum didukung untuk filesystem {fs}")

    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Gagal ganti label: {res.stderr}")

    return f"Label {partition} berhasil diubah ke {sanitized}"

def delete_partition_task(partition: str):
    validate_dev_name(partition)
    if is_system_device(partition):
        raise RuntimeError(f"DILARANG: Partisi {partition} adalah bagian sistem OS!")

    unmount_device(partition)

    m = re.match(r"^(.*?)p?(\d+)$", partition)
    if not m:
        raise ValueError(f"Format penamaan partisi tidak valid: {partition}")
    disk, part_num = m.group(1), m.group(2)

    res = subprocess.run(["sudo", "-n", "parted", "-s", f"/dev/{disk}", "rm", part_num], capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Gagal hapus partisi: {res.stderr}")
    reload_kernel_partition_table(disk)

    return f"Partisi {partition} berhasil dihapus"

def create_partition_task(disk: str, start_b: int, size_mb: int, fs_type: str, label: str):
    validate_dev_name(disk)
    if is_system_device(disk):
        raise RuntimeError(f"DILARANG: Disk {disk} memuat sistem OS aktif!")

    dev_path = f"/dev/{disk}"
    fs = fs_type.lower()
    parted_fs = "fat32" if fs in ["fat32", "vfat"] else fs

    cmd = ["sudo", "-n", "parted", "-s", dev_path, "mkpart", "primary", parted_fs]
    if start_b is not None:
        start_mb = max(1, start_b // (1024 * 1024))
        end_mb = start_mb + size_mb
        cmd.extend([f"{start_mb}MiB", f"{end_mb}MiB"])
    else:
        cmd.extend(["1MiB", f"{size_mb}MiB"])

    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Gagal buat partisi: {res.stderr}")

    reload_kernel_partition_table(disk)

    # Identifikasi node partisi yang baru dibuat untuk diformat sesuai fs_type
    try:
        ls_res = subprocess.run(
            ["lsblk", "-J", "-o", "NAME,TYPE", dev_path],
            capture_output=True,
            text=True
        )
        if ls_res.returncode == 0:
            dev_json = json.loads(ls_res.stdout)
            parts = [c["name"] for c in dev_json.get("blockdevices", [{}])[0].get("children", []) if c.get("type") == "part"]
            if parts:
                new_part_name = parts[-1]
                format_partition_task(new_part_name, fs_type, label)
                return f"Sukses membuat partisi {new_part_name} ({fs.upper()}) di {disk}"
    except Exception as e:
        # Jika format gagal, partisi parted tetap terbentuk
        pass

    return f"Sukses membuat partisi baru di {disk}"

def resize_partition_task(disk: str, partition: str, new_size_mb: int):
    validate_dev_name(disk)
    validate_dev_name(partition)
    if is_system_device(partition):
        raise RuntimeError(f"DILARANG: Partisi {partition} adalah bagian sistem OS aktif!")

    unmount_device(partition)

    m = re.match(r"^(.*?)p?(\d+)$", partition)
    if not m:
        raise ValueError(f"Format penamaan partisi tidak valid: {partition}")
    _, part_num = m.group(1), m.group(2)

    res = subprocess.run(
        ["sudo", "-n", "parted", "-s", f"/dev/{disk}", "resizepart", part_num, f"{new_size_mb}MiB"],
        capture_output=True,
        text=True
    )
    if res.returncode != 0:
        raise RuntimeError(f"Gagal resize partisi: {res.stderr}")
    reload_kernel_partition_table(disk)

    return f"Partisi {partition} berhasil diubah ukurannya ke {new_size_mb} MB"
