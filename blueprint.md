# BLUEPRINT: MegaParted v0.2.0 (Python + PyQt6 Native Linux)
**Status**: Spesifikasi Arsitektur Definitif (Audit-Hardened)
**Target Proyek**: ./
**Operator & Orchestrator**: Cak (Hizam Nahari) & AI Orchestrator
**Skill Rujukan**: Fase 1: using-git-worktrees, python-patterns; Fase 2: python-testing; Fase 3: dark-modern-tech-ui-skill; Fase 5: verification-before-completion

## 1. Ringkasan Eksekutif & Batas Scope
- **Tujuan**: Pengelola partisi disk desktop native Linux untuk meja servis perangkat keras, cepat untuk pemulihan/formatting flashdisk, SSD, HDD, dan SD card tanpa overhead browser/webview.
- **Pengguna Target**: Teknisi perangkat keras laptop & ponsel pada workstation Linux desktop (X11/Wayland).
- **In-Scope**:
  - Deteksi drive fisik murni (`TYPE=disk`, `size > 0`, skip `zram*`/`loop*`) dengan pemisahan USB/internal/OS disk, plus pemetaan partisi + ruang `Unallocated` (`>=1 MiB`) dan deteksi disk tanpa tabel partisi (`pttype=None`).
  - Operasi antrean terverifikasi: Wipe & Inisialisasi Tabel Partisi (`gpt`, `msdos`, atau `none` raw-wipe + opsional zero-fill 10 MiB), Create Partition (offset byte presisi + auto-format), Format (`fat32`, `exfat`, `ntfs`, `ext4`), Resize aman (`ext2/3/4`, `ntfs`), Change Label (`fat32`, `exfat`, `ntfs`, `ext2/3/4`), dan Delete Partition.
  - Eksekusi non-blocking di `QThread` dengan log langsung, manajemen antrean (hapus instan + bar Undo inline 6 detik, kosongkan antrean, deteksi konflik deterministik), dan proteksi total seluruh disk OS aktif.
- **Non-Goals (Dilarang Masuk Scope)**:
  - Bukan kloning penuh GParted (tidak mendukung move start-offset partisi, LVM/RAID/LUKS management, Btrfs/XFS/ZFS, atau data recovery).
  - Tanpa server HTTP lokal, tanpa webview/Electron/WebKit, tanpa database lokal/SQLite (state murni berasal dari kernel block subsystem).
  - Tanpa fitur cloud, telemetri, atau auto-updater jaringan.

## 2. Audit Legacy vs Solusi Baru
### Emas (Dipertahankan & Diperkuat)
- Native PyQt6 tanpa webview/HTTP; memanggil langsung utilitas block kernel (`lsblk`, `parted`, `wipefs`, `mkfs.*`, `resize2fs`, `ntfsresize`, `e2fsck`, `dumpe2fs`, `ntfsinfo`, `*label`, `partprobe`, `udevadm`).
- *Single Drive Focus*: sidebar daftar drive fisik, balok partisi visual proporsional + arsir `Unallocated`, dan panel properti dalam satu tampilan terpadu.
- Proteksi whole-OS-disk (`is_system_device` menelusuri `PKNAME` ke disk induk) terhadap `/`, `/boot`, `/boot/efi`, `[SWAP]`.
- Urutan resize aman ala GParted (posisi `end_b`, shrink FS dulu lalu `resizepart`, grow `resizepart` dulu lalu expand FS, headroom 16 MiB) dan diff `lsblk` sebelum/sesudah `mkpart`.
- Auto-detect Wayland/X11 pada `launch.sh` dan kompatibilitas `.desktop` launcher eksisting.

### Ampas -> Solusi Bersih Baru
- 2 berkas monolit (`main_qt.py` 1.513L, `disk_engine.py` 705L) -> Paket modular `megaparted/` (`core/`, `workers/`, `ui/`) dengan plafon keras `<300` baris/berkas.
- Eksekusi sinkron di main Qt thread (`processEvents()`) memicu UI freeze -> `QThread` asinkron (`ScanWorker`, `QueueWorker`) dengan sinyal progress, live log, dan lock UI.
- `unmount_device(disk)` lama hanya cek mountpoint node induk (gagal saat child partition ter-mount) -> Unmount rekursif seluruh anak via `lsblk -rn -o PATH,MOUNTPOINT` (terdalam dulu).
- `wipe_disk_task` hanya menjalankan `wipefs -a` tanpa `parted mklabel` -> `wipe_and_init_table(disk, pttype, zero_fill)` mendukung `gpt`, `msdos`, dan `none` + UX khusus drive `uninitialized`.
- Regex `resize2fs -P` menangkap angka pertama (`(\d+)`) + hardcode block size `4096` + abaikan returncode step 3 -> Regex ketat `Estimated minimum size of the filesystem:\s*(\d+)` dikali `Block size` aktual dari `dumpe2fs -h` + verifikasi exit code semua langkah.
- `get_resize_bounds` lama mengizinkan shrink ke 20 MiB jika `used_b is None` -> Jika pemakaian tidak terbaca, shrink diblokir (`min_mb = curr_mb`, hanya ekspansi diizinkan).
- `split_part_name` lama (`^(.*?)p?(\d+)$`) salah memotong disk `nvme0n1` -> Regex tegas berbasis akhiran digit (`^(.+\d)p(\d+)$`) vs huruf (`^([a-zA-Z]+)(\d+)$`).
- Celah `exfat` (`change_label_task` belum dukung `exfat`, `parted mkpart primary exfat` rawan gagal, `change_label` tidak unmount) -> Dukung `exfatlabel`, unmount sebelum ganti label, map `exfat -> ntfs` saat `parted mkpart`, dan pakai nama partisi GPT `sanitized_label or "data"`.
- Antrean tanpa validasi konflik & tanpa hapus per item -> Matriks konflik deterministik di `queue_validator.py` + hapus instan dengan bar `Undo` inline.
- UI lama pakai `border: 1px solid`, ikon stroke wireframe, temp SVG `/tmp`, `QFontMetrics` legend keliru, dan refresh selalu lompat ke USB -> UI 100% Borderless Solid Matte OLED (rasio kontras terverifikasi), Qt `Fusion`, ikon solid inline SVG 24x24, chevron `QPixmap` in-memory, dan pertahankan seleksi disk aktif saat refresh.
- Nol automated test & gate kualitas -> `pyproject.toml`, `./scripts/check.sh` (unit/mock/lint/<300L/OPSEC), plus `./scripts/check.sh --e2e` pada image loopback `/tmp/*.img`.

## 3. Tech Stack, Resource Guard & Topologi
- **Stack Terkunci**:
  - Runtime: Python 3.10+ (target OS Python 3.14) + `PyQt6` native (`python3-pyqt6`, Qt6 `Fusion`, `QtSvg`, `QThread`).
  - Utilitas OS: `util-linux`, `parted`, `e2fsprogs`, `dosfstools`, `ntfs-3g`, `exfatprogs`, `udev`.
  - Kualitas & Uji: `pyproject.toml`, `pytest` (`apt-get -y install python3-pytest`), `ruff` (biner standalone di `~/.local/bin/ruff`), `xvfb-run` + `QWidget.grab()` bawaan PyQt6 untuk screenshot visual headless di `/tmp/` (tanpa dependensi `scrot`/`imagemagick`).
- **Alasan Pemilihan Stack & Trade-off**:
  - Ideal untuk workstation Linux 4-core/KDE6 (Qt6 sudah resident di RAM desktop), RAM idle `<65 MB`, startup `<0.5s`, nol proses kompilasi sehingga siklus edit-test AI agent `<2` detik dengan traceback langsung ke file & baris.
  - Trade-off vs Tauri v2 (Rust + WebKitGTK): Tauri menghasilkan biner tunggal, tetapi membebani RAM WebKit (`~140-200 MB`), kompilasi Cargo lambat di 4-core, dan rawan anomali compositing WebKitGTK pada Linux X11/Wayland; PyQt6 butuh paket OS `python3-pyqt6` yang sudah standar di Debian/Ubuntu/Kubuntu.
- **Teknologi Dilarang**: Electron, Tauri/WebKitGTK, QtWebEngine, Node.js/`node_modules`, server HTTP lokal (FastAPI/Flask), ORM/SQLite, `shell=True` pada `subprocess`.
- **Resource & Quality Guard**: RAM idle `<65 MB`, CPU idle `0%` (event-driven murni), plafon `<300` baris/berkas tulis-tangan (`blueprint.md` `<=350` baris), path internal dinamis (`Path(__file__).resolve().parent`).
- **Topologi Aliran Data**:
```text
[ Desktop Launcher / ./launch.sh ]
        |
        v
[ megaparted/ui/ (PyQt6 Fusion, 100% Borderless OLED) ]
        |  Qt Signals (non-blocking)
        v
[ megaparted/workers/ (QThread: ScanWorker & QueueWorker) ]
        |  Validated QueuedOp & Typed DiskEngineError
        v
[ megaparted/core/ (safety, scanner, ops_partition, ops_resize, queue_validator) ]
        |  subprocess.run(argv, shell=False) + sudo -n
        v
[ Linux Kernel Block Subsystem (/dev/sd*, /dev/nvme*, /dev/mmcblk*, /dev/loop* uji) ]
```

## 4. Struktur Folder & Kontrak Antarmuka
```text
megaparted/
|-- blueprint.md                     # Kontrak arsitektur tunggal (<=350 baris)
|-- pyproject.toml                   # Konfigurasi ruff & pytest (pythonpath = ["."], marker loopback)
|-- LICENSE                          # MIT License
|-- README.md                        # Dokumentasi ringkas berbasis runtime aktual
|-- CHANGELOG.md                     # Keep a Changelog
|-- launch.sh                        # Entrypoint Wayland/X11 (kompatibel .desktop eksisting)
|-- scripts/
|   \-- check.sh                     # Gate: ruff, pytest (non-loopback; --e2e utk loopback), <300L, OPSEC
|-- megaparted/
|   |-- __init__.py                  # __version__ = "0.2.0"
|   |-- __main__.py                  # Bootstrap env Wayland/X11, Qt Fusion, MainWindow
|   |-- core/
|   |   |-- __init__.py
|   |   |-- errors.py                # DiskEngineError(code, message) + konstanta ERR_*
|   |   |-- models.py                # Dataclass: DiskInfo, PartitionInfo, ResizeBounds, QueuedOp, OpResult
|   |   |-- safety.py                # validate_dev_name, split_part_name, is_system_device, unmount, check_sudo_ready
|   |   |-- scanner.py               # scan_all_disks, parser lsblk/parted/dumpe2fs/ntfsinfo, get_resize_bounds
|   |   |-- ops_partition.py         # format, label, create, delete, wipe_and_init_table
|   |   |-- ops_resize.py            # resize_partition_task (shrink/grow GParted-grade)
|   |   \-- queue_validator.py       # validate_enqueue(ops, new_op) anti-konflik antrean
|   |-- workers/
|   |   |-- __init__.py
|   |   \-- task_worker.py           # ScanWorker & QueueWorker (QThread + progress/log/finished signals)
|   \-- ui/
|       |-- __init__.py
|       |-- theme.py                 # Token OLED borderless matte, QSS Fusion, helper radius konsentris
|       |-- icons.py                 # Solid SVG 24x24 (fill=currentColor) & in-memory chevron pixmap
|       |-- drive_delegate.py        # Custom delegate daftar drive fisik
|       |-- partition_bar.py         # Segmented bar proporsional + arsir + legend QFontMetrics akurat
|       |-- dialogs_base.py          # MatteDialog dasar + komponen sinkron slider-spinbox
|       |-- dialogs_ops.py           # FormatDialog, LabelDialog, WipeInitDialog
|       |-- dialogs_size.py          # CreateDialog, ResizeDialog
|       |-- queue_panel.py           # Panel antrean + hapus instan dengan Undo inline + tombol Apply
|       |-- progress_dialog.py       # Modal progres non-blocking terhubung ke QueueWorker
|       \-- main_window.py           # MainWindow koordinator Single Drive Focus
\-- tests/
    |-- test_safety_and_parsers.py   # Uji validasi nama, split_part_name, OS-disk guard, parser CLI
    |-- test_queue_and_bounds.py     # Uji matriks konflik antrean, batas label, resize bounds
    |-- test_ops_mocked.py           # Uji argumen CLI semua operasi tanpa sentuh disk
    |-- test_loopback_e2e.py         # Marker @pytest.mark.loopback: E2E nyata pada /tmp/*.img via losetup
    \-- test_breakit.py              # Break-It Pass: payload berbahaya, boundary, simulasi gagal tool
```

### Kontrak Dataclass, Operasi & Kode Error Eksak
- **Model (`core/models.py`)**:
  - `PartitionInfo`: `name`, `disk`, `is_unallocated`, `start_b`, `end_b`, `size`, `size_human`, `fstype`, `label`, `mountpoints`, `is_system`, `fs_used`, `max_resize_bytes`, `right_free_end_b`.
  - `DiskInfo`: `name`, `path`, `size`, `size_human`, `model`, `serial`, `tran`, `pttype` (`"gpt"|"msdos"|None`), `is_usb`, `is_system`, `layout: list[PartitionInfo]`.
  - `ResizeBounds`: `supported`, `fstype`, `curr_bytes`, `used_bytes`, `min_bytes`, `max_bytes`, `curr_mb`, `min_mb`, `max_mb`, `can_shrink`, `reason`.
  - `QueuedOp`: `op_id`, `op_type` (`format`|`create`|`resize`|`label`|`delete`|`wipe_init`), `disk`, `partition` (`str|None`), `desc`, `params: dict`.
  - `OpResult`: `op_id`, `status` (`ok`|`failed`|`cancelled`), `message`, `error_code` (`str|None`).
- **Signature Inti**:
  - `scan_all_disks(loop_devices: set[str] | None = None) -> list[DiskInfo]`
  - `wipe_and_init_table(disk: str, pttype: str = "gpt", zero_fill: bool = False) -> str`
  - `create_partition_task(disk: str, start_b: int, size_mb: int, fs_type: str, label: str = "", max_end_b: int | None = None) -> str`
  - `format_partition_task(partition: str, fs_type: str, label: str = "") -> str`
  - `change_label_task(partition: str, fs_type: str, new_label: str) -> str`
  - `delete_partition_task(partition: str) -> str`
  - `resize_partition_task(disk: str, partition: str, new_size_mb: int) -> str`
- **Kode Error Eksak (`DiskEngineError(code, message)`)**:
  - `ERR_INVALID_DEVICE`: nama device kosong, mengandung `/`/`..`, gagal regex `^[a-zA-Z0-9_-]+$`, atau gagal pola `split_part_name`.
  - `ERR_SYSTEM_DISK_LOCKED`: disk atau disk induk memuat mountpoint `/`, `/boot`, `/boot/efi`, atau `[SWAP]`.
  - `ERR_PRIVILEGE_REQUIRED`: `sudo -n true` gagal (tidak ada akses sudo non-interaktif).
  - `ERR_DEVICE_BUSY`: `umount` gagal karena target atau anaknya sedang dipakai proses aktif.
  - `ERR_UNSUPPORTED_FS`: filesystem tidak didukung untuk operasi terkait.
  - `ERR_INVALID_PTTYPE`: `pttype` pada `wipe_and_init_table` di luar `{"gpt", "msdos", "none"}`, atau `pttype` disk bukan `gpt`/`msdos` saat `create`.
  - `ERR_OUT_OF_BOUNDS`: ukuran di bawah batas minimum (`fat32` `<36 MiB`; `exfat`/`ntfs`/`ext4` `<20 MiB`; resize `<20 MiB`), `end_b > max_end_b`, atau MBR sudah memiliki 4 partisi primary.
  - `ERR_INSUFFICIENT_FREE_DATA`: target shrink `< max(20 MiB, min_used_bytes + 16 MiB)`.
  - `ERR_QUEUE_CONFLICT`: operasi baru melanggar matriks konflik `queue_validator`.
  - `ERR_PART_NOT_FOUND`: partisi tidak ditemukan di geometri `parted` atau diff `mkpart` bukan 1 partisi.
  - `ERR_TOOL_FAILED`: perintah utilitas sistem exit code non-zero atau output probe wajib tidak terbaca.

## 5. Strategi Migrasi & Zero-Downtime Cutover
- **Stateless Hardware State**: Versi lama (`v0.1.0`) tidak memiliki database, berkas konfigurasi user, maupun cache persisten; tidak ada migrasi skema DB.
- **Isolasi Clean-Room Nol Downtime**:
  - Di awal Fase 1, beri tag git arsip `v0.1.0-legacy` pada commit `main` produksi saat ini (`81609a7`) tanpa mengubah berkas apa pun di `main`.
  - Bangun v0.2.0 di branch `rewrite/v0.2` melalui git worktree terpisah agar `launch.sh` dan shortcut `.desktop` produksi lama tetap berfungsi penuh sampai cutover.
- **Cutover & Rollback Fase 5**:
  - `launch.sh` mempertahankan kontrak `./launch.sh "$@"`: menghormati `QT_QPA_PLATFORM` yang sudah diset di environment (fallback `"wayland;xcb"`), mendeteksi `wayland-0` dan fallback `DISPLAY=":0"` hanya bila keduanya kosong, lalu menjalankan `exec python3 -m megaparted "$@"`.
  - Setelah seluruh gate Fase 5 hijau, merge `rewrite/v0.2` ke `main`, hapus berkas monolit lama (`main_qt.py`, `disk_engine.py`), dan bersihkan branch `master` usang. Rollback darurat: `git checkout v0.1.0-legacy`.

## 6. Aturan Bisnis, Ground Truth & Kriteria Penerimaan
- **Proteksi & Unmount**:
  - `is_system_device(dev)` menelusuri `lsblk -dno PKNAME` ke disk fisik induk lalu mengecek seluruh anak rekursif (termasuk partisi/LVM/dm-crypt) terhadap `/`, `/boot`, `/boot/efi`, dan `[SWAP]`.
  - `split_part_name(partition)`: cocokkan `^(.+\d)p(\d+)$` (untuk `nvme0n1p1`, `mmcblk0p1`, `loop0p1`) atau `^([a-zA-Z]+)(\d+)$` (untuk `sda1`, `vda2`); selain itu lempar `ERR_INVALID_DEVICE`.
  - `unmount_device(dev)` mendaftar semua mountpoint aktif pada `dev` dan seluruh anaknya via `lsblk -rn -o PATH,MOUNTPOINT /dev/<dev>`, mengurutkan terdalam dulu, menolak jika ada mountpoint sistem (`ERR_SYSTEM_DISK_LOCKED`), lalu menjalankan `sudo -n umount` (gagal -> `ERR_DEVICE_BUSY`).
- **Pemetaan Disk & Geometri**:
  - `scan_all_disks(loop_devices=None)` menampilkan `TYPE == "disk"` (`size > 0`, bukan `zram*`/`loop*`), plus `TYPE == "loop"` HANYA untuk nama yang disebut eksplisit di `loop_devices` (untuk uji loopback terisolasi).
  - Alignment gap `<1 MiB` diabaikan; segmen free `>=1 MiB` tampil sebagai `Unallocated`; `max_resize_bytes = size_b + right_free_size_b`.
  - Jika `pttype is None` (disk belum terinisialisasi), `layout` kosong (`[]`) agar UI menampilkan status `Belum Terinisialisasi` dan hanya mengaktifkan aksi `Wipe & Inisialisasi`.
- **Label, Format, Create & Wipe**:
  - Sanitasi label `[^a-zA-Z0-9_-]`: `fat32`/`vfat` maks 11 char uppercase; `ext2/3/4` maks 16 char; `ntfs`/`exfat` maks 32 char. Label kosong setelah sanitasi sah: pada `format`/`create` tidak mengirim flag label; pada `change_label` menghapus label volume (`""`).
  - `change_label_task` WAJIB `unmount_device(partition)` lebih dulu, lalu jalankan `fatlabel`/`exfatlabel`/`ntfslabel`/`e2label`, dan `reload_kernel_partition_table(disk)`.
  - `wipe_and_init_table(disk, pttype, zero_fill)`: validasi `pttype in {"gpt", "msdos", "none"}`, `unmount_device(disk)`, `wipefs -a /dev/<disk>`, opsional `dd` 10 MiB zero-fill, lalu `parted -s /dev/<disk> mklabel <pttype>` jika `pttype != "none"`, tutup dengan `reload_kernel_partition_table(disk)`.
  - `create_partition_task`: cek `pttype in {"gpt", "msdos"}` (`ERR_INVALID_PTTYPE`), cek batas minimum ukuran (`fat32 >= 36 MiB`, `exfat`/`ntfs`/`ext4 >= 20 MiB`), pada `msdos` cek jumlah partisi primary `<4` (`ERR_OUT_OF_BOUNDS`), pakai `parted_fs="ntfs"` saat `fs=="exfat"`, pakai `mkpart primary <parted_fs>` (MBR) atau `mkpart <part_name> <parted_fs>` (`part_name = sanitized_label or "data"`, GPT) dengan byte `safe_start_b = max(1048576, start_b)` s/d `min(safe_start_b + size_mb*1048576 - 1, max_end_b)`, diff `lsblk`, lalu format hanya partisi baru.
- **Resize Aman (`ext2/3/4`, `ntfs`)**:
  - `get_resize_bounds`: jika `used_bytes is None`, set `can_shrink=False` dan `min_mb=curr_mb` (hanya ekspansi diizinkan).
  - `resize_partition_task`: jika `abs(new_size_b - curr_size_b) < 1 MiB`, kembalikan pesan no-op sukses. Hitung `new_end_b = start_b + new_size_mb * 1048576 - 1`; cek `new_end_b <= max_end_b` (`ERR_OUT_OF_BOUNDS`).
  - Shrink: `unmount` -> cek integritas (`e2fsck -f -p`, hanya exit `0`/`1` valid; atau `ntfsresize --info -n -f -P`) -> ukur minimum wajib (`Estimated minimum size of the filesystem:\s*(\d+)` x `Block size` aktual `dumpe2fs -h`, atau `You might resize at (\d+) bytes`; gagal baca -> `ERR_TOOL_FAILED`) -> cek `new_size_b >= max(20 MiB, min_used + 16 MiB)` (`ERR_INSUFFICIENT_FREE_DATA`) -> shrink FS ke `max(min_used, new_size_b - 4 MiB)` -> `parted ---pretend-input-tty resizepart <num> <new_end_b>B` -> `reload_kernel_partition_table` -> fit ulang FS dan verifikasi exit code `0`.
  - Grow: `unmount` -> `parted -s resizepart <num> <new_end_b>B` -> `reload_kernel_partition_table` -> `e2fsck -f -p` (exit `0`/`1`) + `resize2fs` (atau `ntfsresize -f -P`), semua exit code wajib `0`.
- **Matriks Konflik Antrean (`queue_validator.py`) & Status Gagal Parsial**:
  - Tolak dengan `ERR_QUEUE_CONFLICT` jika: (a) disk sudah/akan punya `wipe_init` bersamaan operasi lain pada disk sama; (b) partisi sudah punya `delete` bersamaan operasi lain pada partisi sama; (c) operasi ganda bertipe sama pada target sama, atau `format` dicampur `resize` pada partisi sama; (d) dua operasi pengubah geometri (`create`, `delete`, `resize`) diantrekan pada disk yang sama (karena offset/nomor partisi bergeser pasca-eksekusi).
  - Saat eksekusi gagal di tengah antrean: operasi yang sudah sukses dihapus dari antrean, sisa operasi dibatalkan agar tidak memakai geometri basi, `ProgressDialog` menampilkan ringkasan (`Berhasil`, `Gagal [ERR_*]`, `Dibatalkan`), antrean dikosongkan, dan `ScanWorker` langsung refresh state disk nyata.

### Kriteria Penerimaan Bernomor
1. Nama device berisi `/`, `..`, spasi, simbol shell, atau disk utuh dikirim ke `split_part_name` ditolak `ERR_INVALID_DEVICE` tanpa memanggil `subprocess`.
2. Operasi mutasi apa pun pada disk OS (atau partisi anaknya) ditolak `ERR_SYSTEM_DISK_LOCKED`.
3. Jika `sudo -n true` gagal, engine mengembalikan `ERR_PRIVILEGE_REQUIRED` dan UI menampilkan banner instruksi jelas tanpa crash.
4. `scan_all_disks()` memetakan disk fisik, status USB/OS, `pttype` (`gpt`/`msdos`/`None`), segmen `Unallocated >=1 MiB`, dan `max_resize_bytes` akurat; disk `pttype=None` mengembalikan `layout=[]`.
5. `wipe_and_init_table(disk, pttype, zero_fill)` mendukung `gpt`, `msdos`, dan `none` (termasuk unmount rekursif partisi anak); `pttype` lain ditolak `ERR_INVALID_PTTYPE`.
6. `create_partition_task` menolak disk tanpa tabel partisi (`ERR_INVALID_PTTYPE`), ukuran `<36 MiB` untuk `fat32` atau `<20 MiB` untuk FS lain (`ERR_OUT_OF_BOUNDS`), dan MBR penuh 4 primary (`ERR_OUT_OF_BOUNDS`); pada kondisi valid mendukung `fat32`, `exfat`, `ntfs`, `ext4` dan memformat hanya partisi baru hasil diff `lsblk`.
7. `format_partition_task` dan `change_label_task` mendukung `fat32`, `exfat`, `ntfs`, `ext4` (termasuk unmount sebelum ganti label dan batas panjang label per FS); FS tak dikenal ditolak `ERR_UNSUPPORTED_FS`.
8. `resize_partition_task` menolak FS di luar `ext2/3/4/ntfs` (`ERR_UNSUPPORTED_FS`), target di luar `max_end_b` (`ERR_OUT_OF_BOUNDS`), dan shrink di bawah batas aman data (`ERR_INSUFFICIENT_FREE_DATA`); `get_resize_bounds` menonaktifkan shrink bila `used_bytes is None`.
9. Parser `resize2fs -P` menangkap angka dari baris `Estimated minimum size of the filesystem:` dan mengalikannya dengan `Block size` aktual (`1024`/`2048`/`4096`), gagal eksplisit (`ERR_TOOL_FAILED`) bila tidak terbaca.
10. Uji loopback E2E (`@pytest.mark.loopback`) memverifikasi siklus penuh `wipe_init (GPT/MBR) -> create (fat32/exfat/ntfs/ext4) -> label -> resize shrink/grow (ext4 & ntfs) -> delete` pada `/tmp/*.img` tanpa korupsi berkas uji dan tanpa sisa loop device.
11. `queue_validator` menegakkan seluruh 4 aturan matriks konflik dan melempar `ERR_QUEUE_CONFLICT`.
12. `QueueWorker` mengeksekusi antrean di `QThread` non-blocking dengan live log, progress, dan penanganan gagal parsial (stop segera + tampilkan ringkasan + kosongkan antrean basi + auto-refresh).
13. Hapus item antrean dan `Kosongkan Antrean` berjalan instan tanpa modal `confirm`, menampilkan bar `Undo` inline 6 detik (single-slot snapshot, batal otomatis jika `Terapkan Operasi` diklik); modal konfirmasi hanya muncul 1x saat klik `Terapkan Operasi`.
14. UI 100% borderless (0px border/outline/shadow), palet OLED kontras terverifikasi (`>=1.14:1` permukaan, `>=4.5:1` teks), ikon solid SVG 24x24, chevron in-memory, `Change Label` nonaktif untuk FS tak didukung, seleksi disk dipertahankan saat refresh, dan lolos audit screenshot headless `QWidget.grab()` di `/tmp/`.
15. `./scripts/check.sh` (non-root: `ruff`, `pytest -m "not loopback"`, `<300L`, OPSEC scan portabel) dan `./scripts/check.sh --e2e` (loopback) keluar dengan exit code `0`.

## 7. Standar UI/UX & Ergonomi Desktop
- **100% Borderless & Solid Matte (OLED Dark Terverifikasi WCAG)**:
  - Wajib `QApplication.setStyle("Fusion")` agar style desktop (Breeze/GTK) tidak menyuntikkan border atau shadow.
  - Token warna opaque (setiap pasangan permukaan `>=1.16:1`, setiap pasangan teks `>=5.45:1`): Ground/Sidebar `#000000`, Track Bar `#000000`, Card `#15171E`, Surface/Input/Button `#21242E`, Active/Hover `#2E3240`, Ink `#F5F5F7`, Muted `#A1A1A6`, Accent CTA `#0369A1` (hover `#075985`, teks `#F5F5F7`), Accent Highlight `#38BDF8`, Success `#4ADE80`, Danger Surface `#3A1C1B` (hover `#4D2422`, ink `#F7ABA0`).
  - Warna flat matte segmen `HalsaPartitionBar` (di atas track `#000000`): `ext2/3/4` `#2563EB`, `fat32/vfat` `#0D9488`, `exfat` `#7C3AED`, `ntfs` `#D97706`, `swap` `#475569`, `raw/other` `#374151`, `unallocated` `#15171E` dengan pita diagonal opaque `#21242E`. Seleksi segmen ditandai strip solid bawah `3px` `#38BDF8` (di dalam clip segmen) + legend pil aktif `#21242E`/`#F5F5F7` bold, tanpa `QPen` outer stroke.
  - Dilarang `border`, `stroke`, `outline`, `rgba()` tint kaca, blur, `box-shadow`/glow, teks gradien, stiker status hiasan (`Live`/`v0.2`), dot berkedip, dan em-dash.
- **Geometri, Ikon & Interaksi**:
  - Radius konsentris: outer card `20px` (padding `16px` -> inner `10px`), dialog `18px` (padding `20px` -> kontrol `9px`), segmen bar `8px`; `rounded-full` hanya untuk tombol/badge pil lepas.
  - Ikon solid inline SVG 24x24 (`fill="currentColor"`), tanpa kotak pembungkus warna-warni; chevron dropdown/spinbox dirender in-memory ke `QPixmap` (nol berkas `/tmp`).
  - Lantai teks `12px` (isi `13-14px`, judul drive `18-20px`); `font-mono` hanya untuk `/dev/*`, mountpoint, kapasitas tabular, dan log. Tinggi tombol aksi & baris drive `min-height: 44px`.
  - Disk `pttype=None` menampilkan banner matte pada bar partisi dan menonaktifkan seluruh aksi partisi selain `Wipe & Inisialisasi`. Refresh mempertahankan seleksi disk & partisi aktif (default USB non-OS hanya saat startup awal).

## 8. Keamanan & Kontrol Akses
- **Hak Akses**: Aplikasi desktop lokal non-web (tanpa auth HTTP). Baca daftar drive berjalan non-root; operasi blok/probe memakai `sudo -n` dengan pra-cek `check_sudo_ready()` agar tidak pernah hang pada prompt password.
- **Anti-Command Injection & Isolasi**: Wajib `subprocess.run(argv, shell=False)`, regex strict pada nama device & label FS, dan casting eksplisit `int` pada nilai byte/MiB.
- **Zero Residual & OPSEC Portabel**: Nol berkas temp persisten saat runtime; image loopback & screenshot audit wajib di `/tmp/` dan dihapus via `try/finally`. `./scripts/check.sh` menjalankan pemindai OPSEC Python bawaan (tanpa hardcode path home lokal) untuk memastikan nol kebocoran path home OS, IP privat/Tailscale, atau token.

## 9. Rencana Implementasi Bertahap & Phase Exit Gate
### Fase 1: Isolasi Clean-Room, Fondasi Paket & Gate `./scripts/check.sh`
- Beri tag `v0.1.0-legacy` pada `main` (`81609a7`), buat branch/worktree terisolasi `rewrite/v0.2`, pasang `python3-pytest` (apt) dan `ruff` standalone (`~/.local/bin/ruff`).
- Bangun `pyproject.toml`, `megaparted/__init__.py`, `core/errors.py`, `core/models.py`, tes awal, dan `./scripts/check.sh` (flag default non-root + `--e2e` untuk loopback, wajib fail bila `ruff`/`pytest` tidak ada).
- **Exit Gate**: `./scripts/check.sh` exit code `0`, tag `v0.1.0-legacy` ada, `main` lama 100% tidak tersentuh.

### Fase 2: Engine Keamanan, Scanner, Validator & Operasi Disk (TDD + Loopback E2E)
- Tulis tes lebih dulu (`test_safety_and_parsers.py`, `test_queue_and_bounds.py`, `test_ops_mocked.py`) sesuai Kriteria 1-11, lalu implementasikan `safety.py`, `scanner.py`, `queue_validator.py`, `ops_partition.py`, dan `ops_resize.py`.
- Implementasikan `test_loopback_e2e.py` (`@pytest.mark.loopback`) pada `/tmp/megaparted_e2e_*.img` untuk seluruh siklus FS & resize dengan auto-cleanup `try/finally`.
- **Exit Gate**: `./scripts/check.sh` dan `./scripts/check.sh --e2e` hijau penuh (`0` skip, `0` fail) dan `losetup -a` bersih dari image uji.

### Fase 3: Antarmuka PyQt6 100% Borderless OLED & Fitur Utama
- Implementasikan `ui/theme.py`, `ui/icons.py`, `ui/drive_delegate.py`, `ui/partition_bar.py`, `ui/dialogs_base.py`, `ui/dialogs_ops.py`, `ui/dialogs_size.py`, dan `ui/main_window.py` sesuai Bab 7.
- **Exit Gate**: Smoke test render GUI di `xvfb-run` + `QWidget.grab()` lolos tanpa warning Qt/QSS, `./scripts/check.sh` exit code `0`.

### Fase 4: Worker Asinkron, Panel Antrean Undo & Integrasi Penuh
- Implementasikan `workers/task_worker.py` (`ScanWorker`, `QueueWorker`), `ui/queue_panel.py` (hapus instan + Undo inline 6 detik + validasi konflik), `ui/progress_dialog.py`, `megaparted/__main__.py`, dan pembaruan `launch.sh`.
- Hubungkan seluruh sinyal ke `MainWindow` (lock UI saat apply, gagal parsial, refresh pertahankan seleksi, banner `ERR_PRIVILEGE_REQUIRED`, state disk `uninitialized`).
- **Exit Gate**: Uji worker non-blocking, gagal parsial, Undo, dan konflik antrean hijau penuh, `./scripts/check.sh` exit code `0`.

### Fase 5: Break-It Pass, Audit Visual Headless, Docs & Cutover Aman
- Implementasikan & jalankan `tests/test_breakit.py` (nama device berbahaya, disk OS, out-of-bounds, MBR 4-primary, shrink berlebih, corrupt output `parted`/`dumpe2fs`/`resize2fs`, simulasi gagal `sudo`/`umount`/`parted`).
- Tangkap screenshot visual nyata (window utama, drive uninitialized, dialog resize/wipe-init, panel antrean + Undo) via `xvfb-run` + `QWidget.grab()` ke `/tmp/`, inspeksi visual R3, ukur RAM RSS (`<65 MB`), lalu hapus semua berkas `/tmp/`.
- Perbarui `README.md`, `CHANGELOG.md`, tambah `LICENSE` (MIT), jalankan `./scripts/check.sh` + `./scripts/check.sh --e2e` + OPSEC pre-flight, lalu merge `rewrite/v0.2` ke `main`, hapus berkas monolit lama, verifikasi `./launch.sh` & `.desktop`, dan bersihkan worktree/branch `master` usang.
- **Exit Gate**: Seluruh 15 Kriteria Penerimaan terverifikasi nyata (exit code `0`), OPSEC steril, cutover mulus dengan rollback `v0.1.0-legacy` siap pakai.
