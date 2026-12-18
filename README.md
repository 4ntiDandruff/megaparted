# MegaParted v0.3.0

Pengelola partisi disk desktop native Linux (PyQt6) bergaya AOMEI Partition Assistant untuk meja servis perangkat keras. Aplikasi menjalankan utilitas block kernel Linux secara langsung tanpa webview/browser, dengan proteksi tulis total pada disk sistem OS aktif.

## Topologi

```text
[ ./launch.sh / Desktop Launcher ]
        |
        v
[ megaparted/ui/ ]       PyQt6 Fusion, 3-zone AOMEI Light Matte (100% borderless)
        |  Qt Signals + Virtual Staging Engine
        v
[ megaparted/workers/ ]  QThread asinkron (ScanWorker, QueueWorker, DiagWorkers)
        |  Typed DiskEngineError (ERR_*)
        v
[ megaparted/core/ ]     safety, scanner, virtual_engine, ops_partition/resize/table/advanced/diagnostics
        |  subprocess(argv, shell=False) + root / sudo -n / pkexec relaunch
        v
[ Kernel Block Layer ]   /dev/sd*, /dev/nvme*, /dev/mmcblk*
```

## Kemampuan & Angka Terukur

- **Antarmuka 3 Zona Gaya AOMEI (Full English)**: Top Toolbar (`Apply`, `Undo`, `Redo`, `Discard`, `Refresh`, `Disk Health`, `Surface Test`, `Check Partition`), Left Contextual Operations & Pending Operations sidebar, serta Right Split berisi Tree/List Volume Table semua disk di atas dan Stacked Multi-Disk Map di bawah dengan Right-Click Context Menu penuh.
- **Virtual Staging Engine**: simulasi langsung antrean multi-operasi berantai (mis. `Delete` -> `Create` beberapa partisi -> `Label` -> `Flags`) di tabel & peta disk sebelum eksekusi fisik, lengkap dengan `Undo`/`Redo`/`Discard` dan pemetaan ID virtual otomatis saat `Apply`.
- **Operasi Partisi & Tabel Lengkap**: Wipe & Initialize (`GPT`, `MBR`, `Raw` + zero-fill 10 MiB), Create, Delete, Format & Label (`EXT2/3/4`, `NTFS`, `FAT32`, `exFAT`, `BTRFS`, `linux-swap`), `Resize/Move` (geser offset via `sfdisk --move-data --move-use-fsync`), `Split`, `Merge` (Unallocated & 2 partisi data), `Allocate Free Space`, `Change Flags`, cek 4K alignment, serta `Convert MBR <-> GPT` non-destruktif (`sgdisk`).
- **Diagnostik Langsung (Read-Only Diizinkan pada OS Disk)**: `Disk Health (S.M.A.R.T.)` via `smartctl -j`, `Check Partition`, dan `Surface Test` read-only via `badblocks` dengan peta grid 200 blok + Cancel aman.
- **Footprint Terukur**: `VmRSS 78.9 MB` saat aktif (4 disk fisik terdeteksi, Python 3.14 + Qt 6.10.2), `0` baris warning stderr, seluruh berkas sumber `<300` baris, lolos `91` tes otomatis (termasuk uji kernel loopback E2E SHA-256 untuk Move, Split, Merge, Convert, BTRFS/swap, dan Surface Test).

## Tech Stack & Prasyarat

- **Runtime**: Linux x86_64 (X11/Wayland), Python 3.10+, `python3-pyqt6` (Qt6 `Fusion`).
- **Utilitas Sistem**: `util-linux` (`lsblk`, `sfdisk`, `wipefs`, `mkswap`), `parted`, `gdisk` (`sgdisk`), `e2fsprogs` (`badblocks`, `e2fsck`, `resize2fs`), `dosfstools`, `ntfs-3g`, `exfatprogs`, `btrfs-progs`, `smartmontools`, `udev`, serta `sudo -n` atau `pkexec`.
- **Pengujian**: `python3-pytest`, `ruff`, `xvfb-run`.

## Struktur Direktori

```text
megaparted/
|-- docs/                # BRIEF.md, adr/0001..0007, RUNBOOK.md
|-- megaparted/
|   |-- __main__.py      # Entrypoint `python3 -m megaparted`
|   |-- core/            # Safety, scanner, virtual_engine, ops_* & diagnostics
|   |-- workers/         # QThread ScanWorker, QueueWorker, DiagWorkers
|   \-- ui/              # Komponen PyQt6 Light Matte AOMEI 3 zona & dialog
|-- scripts/
|   \-- check.sh         # Gate ruff, bash -n, compile, <300L, R3 UI, OPSEC, pytest
|-- tests/               # Unit, UI smoke, virtual staging, loopback E2E, Break-It Pass
|-- launch.sh            # Peluncur desktop X11/Wayland
\-- pyproject.toml       # Metadata versi 0.3.0, konfigurasi ruff & pytest
```

## Menjalankan & Smoke Test

Jalankan antarmuka desktop:

```bash
./launch.sh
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

Dilisensikan di bawah **MIT License** (c) 2026 Hizam Nahari / Megapass Intra Solusindo (`LICENSE`). Nama perangkat lunak pihak ketiga (`GNU Parted`, `util-linux`, `GPT fdisk`/`sgdisk`, `e2fsprogs`, `ntfs-3g`, `dosfstools`, `exfatprogs`, `btrfs-progs`, `smartmontools`, `PyQt6`/`Qt`) disebutkan semata untuk kompatibilitas (*nominative fair use*) tanpa afiliasi resmi.
