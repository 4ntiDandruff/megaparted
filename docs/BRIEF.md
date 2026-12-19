# BRIEF: MegaParted v1.0.0

## Masalah Nyata & Pengguna
- **Pengguna**: Teknisi perangkat keras laptop & ponsel pada workstation Linux desktop (X11/Wayland) di meja servis.
- **Masalah**: Kebutuhan pengelola partisi dan alat servis storage lengkap bergaya AOMEI Partition Assistant v10.10-v11.0 (ringkasan multi-disk, simulasi staging virtual atomik, geometri penuh, konversi MBR <-> GPT, diagnostik & benchmark, pembersihan data, backup/restore terkompresi, pemulihan partisi/berkas, virtual disk, dan utilitas servis Windows) secara 100% native Linux tanpa webview dan tanpa risiko menimpa disk sistem OS aktif.

## Lingkup Aktual (In Scope - v1.0.0)
- **Antarmuka 3 Zona AOMEI v10.10-v11.0 (Full English, Solid Matte 100% Borderless)**:
  - Header Royal Blue 2 lapis (`#2D54FF`/`#2D66FF`) berisi tombol `Apply` (badge oranye), `Undo`/`Redo`/`Discard`, 9 tab popover kategori (`Clone`, `Convert`, `Free up`, `Recover`, `Wipe`, `Test`, `Tools`, `Virtual Disk`, `Backup`), dan menu hamburger (`Settings` satuan ukuran & `°C`/`°F`, `Copy Logs`, `About`).
  - Area utama kiri: Volume Table 7 kolom (toggle visibilitas kolom) di atas + Stacked Multi-Disk Map di bawah dengan pil suhu live (`hwmon`/`smartctl`) dan 3-state usage bar (`#93A5C1`/`#2568FF`/`#F63F42`).
  - Right Contextual Sidebar: kartu ringkasan dengan donut Pie Chart, daftar operasi kontekstual + submenu `Advanced >` 12 item, `Pending Operations`, serta `InlineInspectorPanel` (Properties & kartu S.M.A.R.T. inline + salin clipboard).
- **Virtual Staging & Operasi Partisi (Disk OS Terkunci Total)**:
  - `VirtualLayoutEngine` + `StagingController.enqueue_many` (batch atomik 1 langkah Undo) + `QueueWorker` asinkron.
  - `Create`, `Delete`, `Format` (termasuk opsi `Wipe Before Format`), `Label`, `Flags`, `Resize/Move` (`sfdisk --move-data --move-use-fsync`), `1-Click Adjust Space`, `Quick Partition` (1-9 partisi + shortcut angka `1..9` + lock/unlock + preview), `Split`, `Merge`, `Allocate Free Space`, `Convert MBR <-> GPT` (`sgdisk`), `Wipe & Init`, serta submenu `Advanced >` (`Type ID`, `Serial/UUID`, `Mountpoint`, `Set Active`, `Hide/Unhide`, `4K Alignment`, `Defrag EXT4/BTRFS`).
- **Diagnostik, Wipe & Free up**:
  - `Disk Speed Test` (Simple & Pro Mode `Seq/Rand 1MB/4KB`, pure Python), `Disk Surface Test` (grid 20x10 + `Quick Check`), `Disk Health (S.M.A.R.T.)`, `Check Partition`.
  - 4-Method Wipe (`Zero`/`Random`/`DoD 1-7x`/`Gutmann 35x` dengan cancel mid-run `Popen`), `Shred Files` (blokir root sistem kritis), `SSD Secure Erase` (`nvme-cli`/`hdparm`).
  - `Disk Space Analyzer` (`% of Parent` bar), `Duplicate Files Finder` (SHA-256), `Delete Large Files`, `PC Cleaner`, dan `App/Folder Mover` (swap atomik rename-backup + symlink dengan rollback otomatis).
- **Clone, Backup, Recovery, Virtual Disk & Windows Tools**:
  - `Clone Disk` (`ddrescue`) + `Clone Partition` (`partclone`/`ddrescue`) + `Clone Settings` + `Migrate OS`.
  - `Backup & Restore` (`partclone`/`dd` + `zstd` dengan deteksi otomatis magic `partclone-image` -> `partclone.restore` fail-closed).
  - `Partition Recovery` (`testdisk`), `Recover Data` (`photorec` asinkron `QThread` + cancel), `Boot Repair` (UEFI/GRUB2).
  - `Virtual Disk` (`IMG`/`VHD`/`VHDX`/`QCOW2` via `losetup` & multi-slot `/dev/nbd0..15`), `Make Bootable Media` (ISO-to-USB cancellable), `Extend Wizard`, `UEFI Boot Manager` (2 kolom + 7 ikon + Backup/Restore JSON), `Windows Password Reset` (`chntpw` + backup atomik `SAM`/`SYSTEM`), `BitLocker Unlock` (`dislocker`), `Users & Groups`, dan `Hardware/Win11 Readiness`.
- **Distribusi Paket Sistem**: skrip pembuat `.deb` zero-bloat (`scripts/build_deb.sh`) memakai `dpkg-deb` murni.

## Bukan Lingkup (Out of Scope)
- Konverter in-place `NTFS <-> FAT32` (Linux tidak memiliki konverter in-place aman; operator diarahkan backup lalu format).
- Manajemen tulis volume `Dynamic Disk` (LVM/MDADM ditampilkan read-only; partisi standar memakai disk Basic GPT/MBR).
- Pembuat WinPE/Windows To Go berbasis Windows ADK (Linux menggunakan `Make Bootable Media` ISO-to-USB).
- Runtime webview/Electron, server HTTP lokal, database SQLite lokal, atau telemetri jaringan.

## Batasan Keras
- **Runtime**: Linux x86_64, Python 3.10+ (teruji Python 3.14.4), `python3-pyqt6` (Qt 6.10.2 `Fusion`), utilitas blok kernel Linux + biner opsional terdeteksi dinamis via `find_tool()` (`PATH` + `/usr/sbin:/sbin`).
- **Kualitas & Resource Terukur**: seluruh berkas kode `<300` baris, 100% type hints (`0` parameter tanpa anotasi di `megaparted/`), 100% patuh R3 borderless, `0` kebocoran OPSEC, `VmRSS` terukur `69.1 MB`, `0` warning stderr, dan lolos `141` tes otomatis (`135` unit/UI + `6` uji kernel loopback E2E SHA-256).

## Asumsi Belum Terverifikasi
- Sesi Wayland murni belum diuji fisik pada workstation X11 saat ini (jalur deteksi socket `wayland-0` tersedia di `launch.sh` dan `megaparted/__main__.py`).
- Eksekusi destruktif langsung pada hardware fisik `nvme format`, `hdparm --security-erase`, `grub-install`, dan `qemu-nbd` baru diverifikasi lewat probe kapabilitas dan tes unit ter-mock (belum dijalankan destruktif pada SSD produksi).

## Kriteria Hijau Manual Operator
1. Jalankan `megaparted` dari menu aplikasi desktop atau terminal; pastikan seluruh disk fisik terbaca, disk OS bertanda merah `OS Disk (Read-Only)`, dan pil suhu live muncul.
2. Buka menu hamburger -> `Settings` -> ganti suhu ke `Fahrenheit (F)` -> `Save`; pastikan pil suhu di Disk Map, Volume Table, dan Inline Inspector berubah serentak lalu kembalikan ke `Celsius (C)`.
3. Buat image uji sementara via `Virtual Disk` -> `Create VHD` (`/tmp/uji.img`, 256 MB, RAW) -> `Attach VHD` -> jalankan `Quick Partition` 2 partisi -> `Apply` -> `Detach VHD` -> hapus `/tmp/uji.img` dan pastikan `losetup -a` bersih.
