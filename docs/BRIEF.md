# BRIEF: MegaParted v0.2.1

## Masalah Nyata & Pengguna
- **Pengguna**: Teknisi perangkat keras laptop & ponsel pada workstation Linux desktop (X11/Wayland) di meja servis.
- **Masalah**: Kebutuhan utilitas partisi cepat dan bebas bloat untuk pemulihan, inisialisasi, format, rename label, serta resize flashdisk, SSD, HDD, dan SD card tanpa overhead browser/webview dan tanpa risiko menyentuh disk sistem OS aktif.

## Lingkup Aktual (In Scope)
- Deteksi drive fisik murni (`TYPE=disk`, `size > 0`, skip `zram*`/`loop*`) dengan klasifikasi USB removable, internal, OS disk, serta deteksi disk belum terinisialisasi (`pttype=None`).
- Operasi antrean terverifikasi pada `megaparted/core/`:
  - Wipe & Inisialisasi Tabel Partisi (`gpt`, `msdos`, atau `none` raw-wipe + opsional zero-fill 10 MiB).
  - Create Partition dengan offset byte presisi, diff `lsblk`, batas minimum `36 MiB` (`FAT32`) / `20 MiB` (`exFAT`/`NTFS`/`EXT4`), serta batas 4 primary MBR (`dos`).
  - Format dan Ganti Label untuk `FAT32`, `exFAT`, `NTFS`, dan `EXT2/3/4` (termasuk unmount rekursif sebelum mutasi).
  - Resize aman (`EXT2/3/4`, `NTFS`) dengan headroom 16 MiB dan penonaktifan shrink bila ruang terpakai tidak terbaca.
  - Delete Partition dan sinkronisasi kernel (`partprobe` + `udevadm settle`).
- Antarmuka PyQt6 100% borderless OLED solid matte (`Fusion`), eksekusi `QThread` non-blocking (`ScanWorker`, `QueueWorker`), validasi konflik antrean 4 aturan, hapus item instan + bar `Undo` inline 6 detik, dan satu dialog konfirmasi fisik sebelum tulis ke disk.

## Bukan Lingkup (Out of Scope)
- Geser `start_b` (move partition), manajemen LVM/RAID/LUKS, filesystem Btrfs/XFS/ZFS, atau pemulihan data terhapus.
- Server HTTP lokal, webview/Electron/WebKitGTK, database lokal/SQLite, telemetri, atau auto-updater jaringan.

## Batasan Keras
- Runtime: Linux x86_64, Python 3.10+ (teruji di Python 3.14.4), `python3-pyqt6` (Qt 6.10.2 `Fusion`), utilitas standar block Linux, `sudo -n` (non-interaktif).
- Keamanan: nol `shell=True`, sanitasi regex strict `\A[a-zA-Z0-9_-]+\Z`, proteksi total seluruh disk OS induk via `PKNAME` (`/`, `/boot`, `/boot/efi`, `[SWAP]`).
- Kualitas & Resource: seluruh berkas kode `<300` baris, 0% CPU saat idle, `VmRSS` aktual terukur `73.3 MB` di Python 3.14 + Qt 6.10.2.

## Asumsi Belum Terverifikasi
- Sesi Wayland murni belum diuji langsung di workstation target (mesin berjalan di KDE Plasma 6 X11; jalur Wayland diverifikasi melalui logika deteksi socket `wayland-0` di `launch.sh` dan `megaparted/__main__.py`).
- Akses `sudo -n` (NOPASSWD) diasumsikan aktif pada workstation operator; fallback prompt Polkit/`pkexec` belum dibangun (lihat `docs/adr/0005-eksklusif-sudo-non-interaktif-untuk-operasi-blok.md`).
- Deteksi OS disk ber-LVM/dm-crypt bersarang baru diverifikasi via unit test mock (`tests/test_safety_and_parsers.py`), belum pada disk fisik ber-LUKS/LVM nyata.

## Kriteria Hijau Manual Operator
1. Buka aplikasi lewat menu desktop (`MegaParted`) atau `./launch.sh` dari terminal tanpa warning stderr.
2. Pastikan disk sistem OS bertanda ikon perisai merah dan seluruh tombol aksi (termasuk `Wipe & Inisialisasi`) dalam keadaan nonaktif.
3. Colok flashdisk uji, tambahkan 1 operasi ke antrean, hapus item secara instan, lalu klik `Urungkan` dalam 6 detik untuk memastikan item kembali di posisi semula.
4. Uji minimal 1 siklus nyata (mis. `Wipe & Inisialisasi` -> `Partisi Baru` -> `Ganti Label`) pada flashdisk uji dan pastikan progress berjalan mulus tanpa freeze UI serta hasil tampil otomatis setelah selesai.
