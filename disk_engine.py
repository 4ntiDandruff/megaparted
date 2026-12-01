"""
MegaParted Hardware Disk Engine
Menggunakan lsblk, parted, wipefs, mkfs, dd, fatlabel, e2label, ntfslabel, resize2fs, ntfsresize
Dijalankan langsung oleh backend native PyQt6 tanpa HTTP overhead.
"""
__version__ = "0.1.0"
import json
import math
import re
import subprocess

SUPPORTED_RESIZE_FS = {"ext2", "ext3", "ext4", "ntfs"}
RESIZE_HEADROOM_BYTES = 16 * 1024 * 1024  # 16 MiB headroom di atas ruang terpakai agar metadata FS aman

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

def format_part_name(disk_name: str, part_num: str) -> str:
    if disk_name and disk_name[-1].isdigit():
        return f"{disk_name}p{part_num}"
    return f"{disk_name}{part_num}"

def split_part_name(partition: str):
    m = re.match(r"^(.*?)p?(\d+)$", partition)
    if not m:
        raise ValueError(f"Format penamaan partisi tidak valid: {partition}")
    return m.group(1), m.group(2)

def is_system_device(dev_name: str) -> bool:
    """Memeriksa apakah device atau disk induknya memuat mountpoint sistem OS aktif."""
    validate_dev_name(dev_name)
    target = dev_name

    # Jika dev_name berupa partisi (mis. nvme0n1p3), periksa seluruh disk induknya (nvme0n1)
    pk_res = subprocess.run(
        ["lsblk", "-dno", "PKNAME", f"/dev/{dev_name}"],
        capture_output=True,
        text=True
    )
    if pk_res.returncode == 0 and pk_res.stdout.strip():
        parent_name = pk_res.stdout.strip()
        if re.match(r"^[a-zA-Z0-9_\-]+$", parent_name):
            target = parent_name

    res = subprocess.run(
        ["lsblk", "-J", "-o", "NAME,MOUNTPOINTS", f"/dev/{target}"],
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

def probe_fs_used_bytes(part_name: str, fstype: str, mountpoints: list = None):
    """
    Membaca jumlah byte terpakai secara READ-ONLY tanpa mengubah isi disk/filesystem.
    - Jika sedang ter-mount: gunakan df -B1 (instan).
    - Jika unmounted ext2/ext3/ext4: gunakan dumpe2fs -h superblock.
    - Jika unmounted ntfs: gunakan ntfsinfo -m (MFT/bitmap read-only).
    """
    validate_dev_name(part_name)
    for mp in (mountpoints or []):
        if mp and mp != "[SWAP]":
            r = subprocess.run(["df", "-B1", "--output=used", mp], capture_output=True, text=True)
            if r.returncode == 0:
                lines = r.stdout.strip().splitlines()
                if len(lines) >= 2:
                    try:
                        return int(lines[1].strip())
                    except ValueError:
                        pass

    fs = (fstype or "").lower()
    dev_path = f"/dev/{part_name}"
    if fs in {"ext2", "ext3", "ext4"}:
        r = subprocess.run(["sudo", "-n", "dumpe2fs", "-h", dev_path], capture_output=True, text=True)
        if r.returncode == 0:
            bc = fb = bs = None
            for line in r.stdout.splitlines():
                s = line.strip()
                if s.startswith("Block count:"):
                    bc = int(s.split(":")[1].strip())
                elif s.startswith("Free blocks:"):
                    fb = int(s.split(":")[1].strip())
                elif s.startswith("Block size:"):
                    bs = int(s.split(":")[1].strip())
            if bc is not None and fb is not None and bs is not None:
                return max(0, (bc - fb) * bs)

    if fs == "ntfs":
        r = subprocess.run(["sudo", "-n", "ntfsinfo", "-m", dev_path], capture_output=True, text=True)
        if r.returncode == 0:
            cs = vs = fc = None
            for line in r.stdout.splitlines():
                s = line.strip()
                if s.startswith("Cluster Size:"):
                    cs = int(s.split(":")[1].strip())
                elif s.startswith("Volume Size in Clusters:"):
                    vs = int(s.split(":")[1].strip())
                elif s.startswith("Free Clusters:"):
                    fc = int(s.split(":")[1].strip().split()[0])
            if cs is not None and vs is not None and fc is not None:
                return max(0, (vs - fc) * cs)

    return None

def get_resize_bounds(part_data: dict) -> dict:
    """
    Menghitung batas ukuran min/max resize yang AKURAT dalam byte & MiB berdasarkan:
    - Kapasitas fisik partisi saat ini (`size`)
    - Ruang unallocated yang langsung menempel di kanan partisi (`max_bytes`)
    - Pemakaian data aktual filesystem secara read-only (`min_bytes`)
    """
    size_b = int(part_data.get("size", 0))
    max_b = int(part_data.get("max_resize_bytes") or size_b)
    fs = (part_data.get("fstype") or "").lower()

    used_b = part_data.get("fs_used")
    if used_b is None and not part_data.get("is_unallocated") and part_data.get("name"):
        used_b = probe_fs_used_bytes(part_data["name"], fs, part_data.get("mountpoints") or [])

    if used_b is not None:
        min_b = min(size_b, int(used_b) + RESIZE_HEADROOM_BYTES)
    else:
        min_b = min(size_b, 20 * 1024 * 1024)

    curr_mb = max(20, int(size_b // (1024 * 1024)))
    max_mb = max(curr_mb, int(max_b // (1024 * 1024)))
    min_mb = max(20, int(math.ceil(min_b / (1024 * 1024))))
    if min_mb > curr_mb:
        min_mb = curr_mb

    return {
        "supported": fs in SUPPORTED_RESIZE_FS,
        "fstype": fs,
        "curr_bytes": size_b,
        "used_bytes": used_b,
        "min_bytes": min_b,
        "max_bytes": max_b,
        "curr_mb": curr_mb,
        "min_mb": min_mb,
        "max_mb": max_mb,
    }

def get_disk_layout_with_free(disk_name: str, total_size: int, partitions: list) -> list:
    """Menggabungkan partisi dan unallocated space fisik secara akurat."""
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
                            "name": format_part_name(disk_name, part_num),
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

    # Hitung kapasitas maksimal ekspansi untuk tiap partisi berdasarkan ruang free tepat di kanannya
    for idx, item in enumerate(layout):
        if item.get("is_unallocated"):
            continue
        max_b = int(item.get("size", 0))
        if idx + 1 < len(layout) and layout[idx + 1].get("is_unallocated"):
            max_b += int(layout[idx + 1].get("size", 0))
            item["right_free_end_b"] = layout[idx + 1].get("end_b")
        else:
            item["right_free_end_b"] = item.get("end_b")
        item["max_resize_bytes"] = max_b

    return layout

def scan_all_disks() -> list:
    """Scan seluruh disk block device menggunakan lsblk -J dan parted secara read-only."""
    cmd = [
        "lsblk", "-J", "-b",
        "-o", "NAME,PATH,SIZE,FSUSED,FSAVAIL,MODEL,SERIAL,TRAN,TYPE,FSTYPE,LABEL,UUID,MOUNTPOINTS,RM,ROTA"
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
        if dev["name"].startswith("zram") or dev["name"].startswith("loop"):
            continue
        if dev.get("size", 0) == 0:
            continue

        raw_size = int(dev.get("size", 0))
        is_usb = (dev.get("tran") == "usb") or (dev.get("rm") in [True, 1, "1"])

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
                p_used = child.get("fsused")
                p_avail = child.get("fsavail")
                p_mounts = child.get("mountpoints") or []
                p_is_sys = any(m in ["/", "/boot", "/boot/efi", "[SWAP]"] for m in p_mounts)
                partitions.append({
                    "name": child["name"],
                    "path": child["path"],
                    "size": p_size,
                    "size_human": format_bytes(p_size),
                    "fs_used": int(p_used) if p_used is not None else None,
                    "fs_avail": int(p_avail) if p_avail is not None else None,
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
        raise RuntimeError(f"DILARANG: Partisi {device} berada pada disk sistem OS aktif!")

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
    if is_system_device(partition):
        raise RuntimeError(f"DILARANG: Partisi {partition} berada pada disk sistem OS aktif!")

    dev_path = f"/dev/{partition}"
    sanitized = re.sub(r"[^a-zA-Z0-9_\-]", "", new_label)
    fs = fs_type.lower()

    if fs in ["fat32", "vfat"]:
        sanitized = sanitized[:11].upper()
        cmd = ["sudo", "-n", "fatlabel", dev_path, sanitized]
    elif fs in ["ext4", "ext3", "ext2"]:
        sanitized = sanitized[:16]
        cmd = ["sudo", "-n", "e2label", dev_path, sanitized]
    elif fs == "ntfs":
        sanitized = sanitized[:32]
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
        raise RuntimeError(f"DILARANG: Partisi {partition} berada pada disk sistem OS aktif!")

    unmount_device(partition)
    disk, part_num = split_part_name(partition)

    res = subprocess.run(["sudo", "-n", "parted", "-s", f"/dev/{disk}", "rm", part_num], capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Gagal hapus partisi: {res.stderr}")
    reload_kernel_partition_table(disk)

    return f"Partisi {partition} berhasil dihapus"

def create_partition_task(disk: str, start_b: int, size_mb: int, fs_type: str, label: str, max_end_b: int = None):
    validate_dev_name(disk)
    if is_system_device(disk):
        raise RuntimeError(f"DILARANG: Disk {disk} memuat sistem OS aktif!")

    dev_path = f"/dev/{disk}"
    fs = fs_type.lower()
    parted_fs = "fat32" if fs in ["fat32", "vfat"] else fs

    # Catat daftar partisi yang sudah ada SEBELUM mkpart agar tidak pernah salah format partisi lama
    before_parts = set()
    ls_before = subprocess.run(["lsblk", "-J", "-o", "NAME,TYPE", dev_path], capture_output=True, text=True)
    if ls_before.returncode == 0:
        dev_json = json.loads(ls_before.stdout)
        before_parts = {
            c["name"] for c in dev_json.get("blockdevices", [{}])[0].get("children", [])
            if c.get("type") == "part"
        }

    cmd = ["sudo", "-n", "parted", "-s", dev_path, "mkpart", "primary", parted_fs]
    if start_b is not None:
        # Gunakan batas byte presisi agar tidak mundur menabrak partisi sebelumnya saat start_b tidak bulat MiB
        safe_start_b = max(1048576, int(start_b))
        target_end_b = safe_start_b + (int(size_mb) * 1024 * 1024) - 1
        if max_end_b is not None:
            target_end_b = min(target_end_b, int(max_end_b))
        if target_end_b <= safe_start_b:
            raise ValueError("Batas offset ruang kosong tidak mencukupi untuk membuat partisi baru.")
        cmd.extend([f"{safe_start_b}B", f"{target_end_b}B"])
    else:
        cmd.extend(["1MiB", f"{int(size_mb) + 1}MiB"])

    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Gagal buat partisi: {res.stderr}")

    reload_kernel_partition_table(disk)

    ls_after = subprocess.run(["lsblk", "-J", "-o", "NAME,TYPE", dev_path], capture_output=True, text=True)
    if ls_after.returncode == 0:
        dev_json = json.loads(ls_after.stdout)
        after_parts = {
            c["name"] for c in dev_json.get("blockdevices", [{}])[0].get("children", [])
            if c.get("type") == "part"
        }
        diff_parts = sorted(after_parts - before_parts)
        if len(diff_parts) == 1:
            new_part_name = diff_parts[0]
            format_partition_task(new_part_name, fs_type, label)
            return f"Sukses membuat partisi {new_part_name} ({fs.upper()}) di {disk}"

    return f"Sukses membuat partisi baru di {disk}"

def _get_part_geometry_and_max_end(disk: str, part_num: str):
    """Membaca start_b, end_b, size_b, dan batas akhir ruang bebas di kanan partisi langsung dari parted."""
    res = subprocess.run(
        ["sudo", "-n", "parted", "-m", "-s", f"/dev/{disk}", "unit", "B", "print", "free"],
        capture_output=True,
        text=True
    )
    if res.returncode != 0:
        raise RuntimeError(f"Gagal membaca geometri partisi /dev/{disk}: {res.stderr}")

    entries = []
    for line in [l.strip().rstrip(";") for l in res.stdout.strip().splitlines() if l.strip()][2:]:
        cols = line.split(":")
        if len(cols) >= 5:
            try:
                entries.append({
                    "num": cols[0],
                    "start_b": int(cols[1].rstrip("B")),
                    "end_b": int(cols[2].rstrip("B")),
                    "size_b": int(cols[3].rstrip("B")),
                    "type": cols[4].lower(),
                })
            except ValueError:
                continue

    for idx, entry in enumerate(entries):
        if entry["type"] != "free" and entry["num"] == str(part_num):
            max_end_b = entry["end_b"]
            if idx + 1 < len(entries) and entries[idx + 1]["type"] == "free":
                max_end_b = entries[idx + 1]["end_b"]
            return entry["start_b"], entry["end_b"], entry["size_b"], max_end_b

    raise RuntimeError(f"Partisi nomor {part_num} tidak ditemukan pada /dev/{disk}")

def resize_partition_task(disk: str, partition: str, new_size_mb: int):
    """
    Mengubah ukuran partisi & filesystem secara aman (GParted-grade order):
    - Shrink: Validasi ruang terpakai -> Perkecil FS dulu -> Perkecil batas akhir partisi -> Fit FS ke partisi.
    - Grow: Validasi free space kanan -> Perbesar batas akhir partisi dulu -> Perbesar FS ke partisi.
    """
    validate_dev_name(disk)
    validate_dev_name(partition)
    if is_system_device(disk) or is_system_device(partition):
        raise RuntimeError(f"DILARANG: Partisi {partition} berada pada disk sistem OS aktif!")

    _, part_num = split_part_name(partition)
    dev_path = f"/dev/{disk}"
    part_path = f"/dev/{partition}"

    # Identifikasi filesystem aktual via lsblk
    fs_res = subprocess.run(["lsblk", "-dno", "FSTYPE", part_path], capture_output=True, text=True)
    fs = (fs_res.stdout.strip() if fs_res.returncode == 0 else "").lower()
    if fs not in SUPPORTED_RESIZE_FS:
        raise ValueError(
            f"Resize aman hanya mendukung EXT2/EXT3/EXT4 dan NTFS. "
            f"Filesystem '{fs or 'raw'}' diblokir demi keamanan data."
        )

    start_b, curr_end_b, curr_size_b, max_end_b = _get_part_geometry_and_max_end(disk, part_num)
    new_size_b = int(new_size_mb) * 1024 * 1024

    if abs(new_size_b - curr_size_b) < 1024 * 1024:
        return f"Ukuran {partition} sudah berada pada {new_size_mb} MB (tidak ada perubahan)"

    # parted resizepart menerima POSISI END (start_b + ukuran - 1), BUKAN panjang ukuran!
    new_end_b = start_b + new_size_b - 1
    if new_end_b > max_end_b:
        max_avail_mb = (max_end_b - start_b + 1) // (1024 * 1024)
        raise RuntimeError(
            f"Target ukuran ({new_size_mb} MB) melebihi batas ruang tersedia ({max_avail_mb} MB)."
        )

    unmount_device(partition)

    if new_size_b < curr_size_b:
        # SHRINK: ukur minimum aman pada filesystem terlebih dahulu
        used_b = probe_fs_used_bytes(partition, fs, [])
        if fs in {"ext2", "ext3", "ext4"}:
            chk = subprocess.run(["sudo", "-n", "e2fsck", "-f", "-p", part_path], capture_output=True, text=True)
            if chk.returncode not in (0, 1):
                raise RuntimeError(f"Pemeriksaan filesystem gagal sebelum shrink: {chk.stderr or chk.stdout}")
            min_p = subprocess.run(["sudo", "-n", "resize2fs", "-P", part_path], capture_output=True, text=True)
            if min_p.returncode == 0:
                m_blk = re.search(r"(\d+)", min_p.stdout)
                if m_blk and used_b is not None:
                    # Estimasi minimum dari e2fsck/resize2fs (ambil yang lebih konservatif)
                    used_b = max(used_b, int(m_blk.group(1)) * 4096)

        elif fs == "ntfs":
            ntfs_chk = subprocess.run(
                ["sudo", "-n", "ntfsresize", "--info", "-n", "-f", "-P", part_path],
                capture_output=True, text=True
            )
            if ntfs_chk.returncode != 0:
                raise RuntimeError(f"Pemeriksaan NTFS gagal sebelum shrink: {ntfs_chk.stderr or ntfs_chk.stdout}")
            m_ntfs = re.search(r"You might resize at (\d+) bytes", ntfs_chk.stdout)
            if m_ntfs:
                used_b = max(used_b or 0, int(m_ntfs.group(1)))

        min_safe_b = max(20 * 1024 * 1024, (used_b or 0) + RESIZE_HEADROOM_BYTES)
        if new_size_b < min_safe_b:
            raise RuntimeError(
                f"Target shrink ({format_bytes(new_size_b)}) lebih kecil dari batas aman data ({format_bytes(min_safe_b)})."
            )

        # 1. Shrink filesystem sedikit di bawah target agar alignment sector parted tidak memotong ekor FS
        fs_shrink_b = max(used_b or 0, new_size_b - (4 * 1024 * 1024))
        if fs in {"ext2", "ext3", "ext4"}:
            fs_shrink_k = max(1024, fs_shrink_b // 1024)
            r_fs = subprocess.run(["sudo", "-n", "resize2fs", part_path, f"{fs_shrink_k}K"], capture_output=True, text=True)
            if r_fs.returncode != 0:
                raise RuntimeError(f"Gagal mengecilkan filesystem {fs}: {r_fs.stderr or r_fs.stdout}")
        elif fs == "ntfs":
            r_fs = subprocess.run(
                ["sudo", "-n", "ntfsresize", "-f", "-P", "-s", str(fs_shrink_b), part_path],
                input="y\n", capture_output=True, text=True
            )
            if r_fs.returncode != 0:
                raise RuntimeError(f"Gagal mengecilkan NTFS: {r_fs.stderr or r_fs.stdout}")

        # 2. Perkecil batas akhir partisi di tabel partisi
        r_part = subprocess.run(
            ["sudo", "-n", "parted", "---pretend-input-tty", dev_path, "resizepart", part_num, f"{new_end_b}B"],
            input="Yes\n", capture_output=True, text=True
        )
        if r_part.returncode != 0:
            raise RuntimeError(f"Gagal mengecilkan partisi: {r_part.stderr or r_part.stdout}")
        reload_kernel_partition_table(disk)

        # 3. Sesuaikan kembali ukuran FS ke ukuran presisi batas partisi baru
        if fs in {"ext2", "ext3", "ext4"}:
            subprocess.run(["sudo", "-n", "resize2fs", part_path], capture_output=True, text=True)
        elif fs == "ntfs":
            subprocess.run(["sudo", "-n", "ntfsresize", "-f", "-P", part_path], input="y\n", capture_output=True, text=True)

    else:
        # GROW: 1. Perbesar batas akhir partisi terlebih dahulu
        r_part = subprocess.run(
            ["sudo", "-n", "parted", "-s", dev_path, "resizepart", part_num, f"{new_end_b}B"],
            capture_output=True, text=True
        )
        if r_part.returncode != 0:
            raise RuntimeError(f"Gagal memperbesar partisi: {r_part.stderr or r_part.stdout}")
        reload_kernel_partition_table(disk)

        # 2. Perluas filesystem mengisi kapasitas partisi baru
        if fs in {"ext2", "ext3", "ext4"}:
            chk = subprocess.run(["sudo", "-n", "e2fsck", "-f", "-p", part_path], capture_output=True, text=True)
            if chk.returncode not in (0, 1):
                raise RuntimeError(f"e2fsck gagal saat expand: {chk.stderr or chk.stdout}")
            r_fs = subprocess.run(["sudo", "-n", "resize2fs", part_path], capture_output=True, text=True)
            if r_fs.returncode != 0:
                raise RuntimeError(f"Gagal memperbesar filesystem {fs}: {r_fs.stderr or r_fs.stdout}")
        elif fs == "ntfs":
            r_fs = subprocess.run(
                ["sudo", "-n", "ntfsresize", "-f", "-P", part_path],
                input="y\n", capture_output=True, text=True
            )
            if r_fs.returncode != 0:
                raise RuntimeError(f"Gagal memperbesar NTFS: {r_fs.stderr or r_fs.stdout}")

    return f"Partisi {partition} berhasil di-resize ke {format_bytes(new_size_b)} ({new_size_mb} MB)"
