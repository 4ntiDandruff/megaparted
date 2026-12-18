# BRIEF: MegaParted v0.3.0

## Masalah Nyata & Pengguna
- **Pengguna**: Teknisi perangkat keras laptop & ponsel pada workstation Linux desktop (X11/Wayland) di meja servis.
- **Masalah**: Kebutuhan pengelola partisi desktop native Linux dengan alur kerja visual lengkap bergaya AOMEI Partition Assistant (multi-disk overview, simulasi antrean virtual, geometri penuh, konversi MBR <-> GPT, serta diagnostik S.M.A.R.T. & Surface Test) tanpa bloat browser/webview dan tanpa risiko menimpa disk OS aktif.

## Lingkup Aktual (In Scope - v0.3.0)
- **Antarmuka 3 Zona Gaya AOMEI (Full English, Light Mode Solid Matte 100% Borderless)**:
  - Top Toolbar (`Apply`, `Undo`, `Redo`, `Discard`, `Refresh`, `Disk Health`, `Surface Test`, `Check Partition`).
  - Left Sidebar kontekstual (`Disk Operations` / `Partition Operations` / `Unallocated Space`) + daftar `Pending Operations` (hapus instan + bar `Undo` inline 6 detik).
  - Right Split (`QSplitter` vertikal): Tree/List Volume Table semua disk di atas + Stacked Multi-Disk Map di bawah dengan sinkronisasi klik dua arah dan Right-Click Context Menu penuh.
- **Virtual Staging Engine**: simulasi murni antrean berantai (`virt:<disk>:<seq>`) langsung pada tabel & peta disk + `Undo`/`Redo`/`Discard`, dipetakan otomatis ke device kernel aktual saat `Apply`.
- **Operasi Partisi & Tabel (Terkunci 100% dari Disk OS)**:
  - Wipe & Initialize (`GPT`, `MBR`, `Raw` + zero-fill 10 MiB), Create, Delete, Format & Label (`EXT2/3/4`, `NTFS`, `FAT32`, `exFAT`, `BTRFS`, `linux-swap`).
  - Geometri penuh: `Resize/Move` (geser `start_b` via `sfdisk --move-data --move-use-fsync`), `Split Partition`, `Merge Partitions` (Unallocated atau 2 partisi data ke folder), `Allocate Free Space`, `Change Flags` (`boot`, `esp`, `hidden`, `msftdata`, `lba`, `swap`), deteksi 4K alignment, dan `Convert MBR <-> GPT` non-destruktif (`sgdisk`).
- **Diagnostik Langsung (Read-Only Diizinkan pada Disk OS)**: `Disk Health (S.M.A.R.T.)` (`smartctl -j`), `Check Partition` (`e2fsck`/`fsck.vfat`/`fsck.exfat`/`ntfsfix`/`btrfs check --readonly`), dan `Surface Test` read-only (`badblocks` dengan peta grid 200 blok & Cancel aman).
- **Hak Akses**: default `sudo -n` non-interaktif (pass-through bila `uid == 0`) + tombol inline `"Relaunch as Root (pkexec)"` untuk mesin Linux tanpa `NOPASSWD`.

## Peta Milestone Berikutnya (v0.4.0 - Belum Masuk v0.3.0)
- `Clone Disk` / `Clone Partition` (`partclone`, `gddrescue`), `Partition Recovery` (`testdisk`), serta `Windows Servicing Tools` (`efibootmgr`, `chntpw`, `dislocker`) dengan deteksi paket dinamis.
- Fitur khusus Windows non-relevan (PC Cleaner, App Mover, Defrag, WinPE, Dynamic Disk) dan `SSD Secure Erase` sengaja tetap di luar lingkup.

## Batasan Keras
- Runtime: Linux x86_64, Python 3.10+ (teruji Python 3.14.4), `python3-pyqt6` (Qt 6.10.2 `Fusion`), utilitas standar block Linux (`util-linux`, `parted`, `gdisk`/`sgdisk`, `e2fsprogs`, `ntfs-3g`, `dosfstools`, `exfatprogs`, `btrfs-progs`, `smartmontools`).
- Keamanan: nol `shell=True`, sanitasi regex `\A[a-zA-Z0-9_-]+\Z`, fail-closed OS disk guard (`PKNAME` untuk `/`, `/boot`, `/boot/efi`, `[SWAP]`), seluruh berkas kode `<300` baris, `VmRSS` terukur `78.9 MB`.
