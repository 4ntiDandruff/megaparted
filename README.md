# MegaParted v1.0.0

Pengelola partisi disk dan alat servis storage desktop native Linux (PyQt6) dengan antarmuka dan fitur bergaya AOMEI Partition Assistant v10.10-v11.0 (Solid Matte 100% borderless) untuk meja servis perangkat keras. Aplikasi memanggil langsung utilitas block kernel Linux tanpa webview, mengunci tulis total pada disk sistem OS aktif, dan menurunkan fitur secara halus saat paket CLI opsional belum terpasang.

## Topologi

```text
[ megaparted (/usr/bin/megaparted) / ./launch.sh ]
        |
        v
[ megaparted/ui/ ]       PyQt6 Fusion, 3-zone AOMEI Royal Blue + White Matte (borderless)
        |  9 Category Popovers + Right Contextual Sidebar + Inline Inspector + Staging
        v
[ megaparted/workers/ ]  QThread asinkron (Scan+Temp, Queue, Diag, Clone, Recovery, AsyncTask)
        |  Typed DiskEngineError (ERR_*)
        v
[ megaparted/core/ ]     safety, scanner, temp_probe, virtual_engine, tool_caps, ops_*
        |  subprocess(argv, shell=False, LC_ALL=C) + root / sudo -n / pkexec
        v
[ Kernel Block Layer ]   /dev/sd*, /dev/nvme*, /dev/mmcblk*, /dev/loop*, /dev/nbd*, UEFI NVRAM
```

## Kemampuan & Angka Terukur

- **Antarmuka 3 Zona AOMEI v10.10-v11.0**: Header Royal Blue 2 lapis (`Apply` dengan badge oranye + Undo/Redo/Discard + 9 tab popover kategori `Clone`, `Convert`, `Free up`, `Recover`, `Wipe`, `Test`, `Tools`, `Virtual Disk`, `Backup` + menu hamburger), tabel 7 kolom dengan toggle kolom, Stacked Disk Map dengan pil suhu live `°C` + 3-state usage bar (`#93A5C1`/`#2568FF`/`#F63F42`), serta Right Contextual Sidebar dengan Pie Chart & Inline Properties/S.M.A.R.T. Inspector.
- **Operasi Partisi & Disk**: `Resize/Move`, `1-Click Adjust Space`, `Quick Partition` (1-9 partisi + shortcut angka + lock/unlock + preview), `Split`, `Merge`, `Allocate Free Space`, `Create`, `Format` (Cluster Size + Wipe), `Delete`, `Convert MBR <-> GPT`, serta submenu `Advanced >` 12 item (`Type ID`, `Serial/UUID`, `Mountpoint`, `Set Active`, `Hide/Unhide`, `4K Alignment`, `Check Partition`, `Defrag`).
- **Diagnostik, Wipe & Free up**: `Disk Speed Test` (Simple & Pro Mode `Seq/Rand 1MB/4KB`), `Disk Surface Test` (grid 20x10 + Quick Check), `Disk Health (S.M.A.R.T.)`, 4-Method Wipe (`Zero`/`Random`/`DoD 1-7x`/`Gutmann 35x`), `Shred Files`, `SSD Secure Erase`, `Disk Space Analyzer` (`% of Parent` bar), `Duplicate Files Finder` (SHA-256), `Delete Large Files`, `PC Cleaner`, dan `App/Folder Mover` (symlink).
- **Clone, Recovery, Backup, Tools & VHD**: `Clone Disk/Partition` (`Clone Settings` + `Migrate OS`), `Partition Recovery` (`testdisk`), `Recover Data` (`photorec`), `Boot Repair`, `Backup & Restore` (`partclone`/`dd` + `zstd`), `Virtual Disk` (`IMG`/`VHD`/`VHDX`/`QCOW2`), `Make Bootable Media` (ISO-to-USB), `Extend Wizard`, `UEFI Boot Manager` (2 kolom + 7 ikon + Backup/Restore JSON), `Windows Password Reset` (`chntpw`), `BitLocker` (`dislocker`), `Users & Groups`, dan `Hardware/Win11 Readiness`.
- **Verifikasi**: seluruh berkas sumber `<300` baris, 100% patuh R3 borderless, 0 leak OPSEC, lolos `141` tes otomatis (135 unit/UI + 6 uji kernel loopback E2E SHA-256) dan 100% type hints.

## Tech Stack & Prasyarat

- **Runtime**: Linux x86_64 (X11/Wayland), Python 3.10+, `python3-pyqt6` (Qt6 `Fusion`).
- **Utilitas Inti**: `util-linux`, `parted`, `gdisk` (`sgdisk`), `e2fsprogs`, `dosfstools`, `ntfs-3g`, `exfatprogs`, `btrfs-progs`, `smartmontools`, `udev`, `zstd`, `sudo -n` / `pkexec`.
- **Utilitas Opsional (Deteksi Dinamis)**: `gddrescue`, `partclone`, `testdisk` (`photorec`), `efibootmgr`, `chntpw`, `dislocker`, `hdparm`, `nvme-cli`, `qemu-utils`.
- **Pengujian & Paket**: `python3-pytest`, `ruff`, `xvfb-run`, `dpkg-deb`.

## Struktur Direktori

```text
megaparted/
|-- docs/                # BRIEF.md, adr/0001..0010, RUNBOOK.md
|-- megaparted/
|   |-- __main__.py      # Entrypoint `python3 -m megaparted`
|   |-- core/            # Safety, scanner, temp_probe, virtual_engine, ops_*
|   |-- workers/         # QThread Scan, Queue, Diag, Clone, Recovery, AsyncTask
|   \-- ui/              # Shell AOMEI Royal Blue + White Matte, popovers, dialogs, icons
|-- scripts/
|   |-- check.sh         # Gate ruff, bash -n, compile, <300L, R3 UI, OPSEC, pytest
|   \-- build_deb.sh     # Pembuat paket .deb zero-bloat (dpkg-deb)
|-- tests/               # Unit, UI smoke, audit regresi, loopback E2E, Break-It (141 tes)
|-- launch.sh            # Peluncur desktop X11/Wayland
\-- pyproject.toml       # Metadata versi 1.0.0, konfigurasi ruff & pytest
```

## Menjalankan & Smoke Test

Jalankan langsung atau via launcher desktop:

```bash
megaparted
```

Bangun paket `.deb`:

```bash
./scripts/build_deb.sh /tmp
```

Verifikasi cepat backend dan gerbang kualitas dalam satu baris:

```bash
python3 -c "import megaparted; from megaparted.core.scanner import scan_all_disks; print(f'MegaParted v{megaparted.__version__} OK | Disks: {len(scan_all_disks())}')" && xvfb-run -a ./scripts/check.sh
```

## Dokumentasi Kerja

- Lingkup & batasan sistem: `docs/BRIEF.md`
- Keputusan arsitektur: `docs/adr/`
- SOP operasional & pemulihan insiden: `docs/RUNBOOK.md`

## Lisensi & Atribusi

Dilisensikan di bawah **MIT License** (c) 2026 Hizam Nahari / Megapass Intra Solusindo (`LICENSE`). Nama perangkat lunak pihak ketiga (`GNU Parted`, `util-linux`, `GPT fdisk`/`sgdisk`, `GNU ddrescue`, `Partclone`, `TestDisk`/`PhotoRec`, `chntpw`, `dislocker`, `efibootmgr`, `e2fsprogs`, `ntfs-3g`, `dosfstools`, `exfatprogs`, `btrfs-progs`, `smartmontools`, `zstd`, `QEMU`, `PyQt6`/`Qt`) disebutkan semata untuk kompatibilitas (*nominative fair use*) tanpa afiliasi resmi.
