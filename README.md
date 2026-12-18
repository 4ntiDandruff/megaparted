# MegaParted v0.4.0

Pengelola partisi disk dan alat servis storage desktop native Linux (PyQt6) bergaya AOMEI Partition Assistant untuk meja servis perangkat keras. Aplikasi menjalankan langsung utilitas block kernel Linux tanpa webview/browser, dengan proteksi tulis total pada disk sistem OS aktif dan degradasi halus jika paket CLI opsional belum terpasang.

## Topologi

```text
[ ./launch.sh / Desktop Launcher ]
        |
        v
[ megaparted/ui/ ]       PyQt6 Fusion, 3-zone AOMEI Light Matte (100% borderless)
        |  Qt Signals + Virtual Staging Engine + ToolCapabilities
        v
[ megaparted/workers/ ]  QThread asinkron (Scan, Queue, Diag, Clone, Recovery, AsyncTask)
        |  Typed DiskEngineError (ERR_*)
        v
[ megaparted/core/ ]     safety, scanner, virtual_engine, tool_caps, ops_*, clone_stream
        |  subprocess(argv, shell=False, LC_ALL=C) + root / sudo -n / pkexec
        v
[ Kernel Block Layer ]   /dev/sd*, /dev/nvme*, /dev/mmcblk*, UEFI NVRAM
```

## Kemampuan & Angka Terukur

- **Antarmuka 3 Zona Gaya AOMEI (Full English)**: Top Toolbar (`Apply`, `Undo`, `Redo`, `Discard`, `Refresh`, `Clone`, `Recover`, `Health`, `Surface`, `Check`, `Win Tools`), Left Contextual Sidebar + `Pending Operations`, serta Right Split berisi Volume Table seluruh disk + Stacked Multi-Disk Map + Right-Click Context Menu penuh.
- **Virtual Staging Engine**: simulasi langsung antrean multi-operasi berantai di tabel & peta disk (`Undo`/`Redo`/`Discard`), dipetakan otomatis ke device kernel aktual saat `Apply`.
- **Operasi Partisi & Tabel**: Wipe & Init (`GPT`/`MBR`/`Raw` + zero-fill 10 MiB), Create, Delete, Format & Label (`EXT2/3/4`, `NTFS`, `FAT32`, `exFAT`, `BTRFS`, `linux-swap`), `Resize/Move` (`sfdisk --move-data --move-use-fsync`), `Split`, `Merge`, `Allocate Free Space`, `Change Flags`, cek 4K alignment, dan `Convert MBR <-> GPT` (`sgdisk`).
- **Diagnostik, Kloning & Pemulihan**: `Disk Health (S.M.A.R.T.)`, `Check Partition`, `Surface Test` read-only (`badblocks` grid 200 blok), `Clone Disk` (`ddrescue` + `sgdisk -e`), `Clone Partition` (`partclone` Smart & `ddrescue` Rescue + regenerasi UUID), dan `Partition Recovery` (`testdisk` scan + restore tanpa format).
- **Windows Bench Servicing Tools**: `UEFI Boot Manager` (`efibootmgr`), `Windows Password Reset` (`chntpw` dengan backup atomik wajib `SAM.bak_*`), dan `BitLocker Unlock` (`dislocker` + unmount 2 lapis).
- **Footprint Terukur**: `VmRSS 82.0 MB` saat aktif (4 disk fisik + live UEFI terdeteksi, Python 3.14 + Qt 6.10.2), `0` baris warning stderr, seluruh berkas sumber `<300` baris, lolos `102` tes otomatis (termasuk uji kernel loopback E2E SHA-256 untuk Move, Split, Merge, Convert, Clone `ddrescue`/`partclone`, dan Recovery `testdisk`).

## Tech Stack & Prasyarat

- **Runtime**: Linux x86_64 (X11/Wayland), Python 3.10+, `python3-pyqt6` (Qt6 `Fusion`).
- **Utilitas Inti**: `util-linux`, `parted`, `gdisk` (`sgdisk`), `e2fsprogs`, `dosfstools`, `ntfs-3g`, `exfatprogs`, `btrfs-progs`, `smartmontools`, `udev`, `sudo -n` / `pkexec`.
- **Utilitas Opsional (Deteksi Dinamis)**: `gddrescue`, `partclone`, `testdisk`, `efibootmgr`, `chntpw`, `dislocker`.
- **Pengujian**: `python3-pytest`, `ruff`, `xvfb-run`.

## Struktur Direktori

```text
megaparted/
|-- docs/                # BRIEF.md, adr/0001..0008, RUNBOOK.md
|-- megaparted/
|   |-- __main__.py      # Entrypoint `python3 -m megaparted`
|   |-- core/            # Safety, scanner, virtual_engine, tool_caps, ops_*, clone_stream
|   |-- workers/         # QThread Scan, Queue, Diag, Clone, Recovery, AsyncTask
|   \-- ui/              # Komponen PyQt6 Light Matte AOMEI 3 zona & dialog
|-- scripts/
|   \-- check.sh         # Gate ruff, bash -n, compile, <300L, R3 UI, OPSEC, pytest
|-- tests/               # Unit, UI smoke, virtual staging, loopback E2E v0.2-v0.4, Break-It
|-- launch.sh            # Peluncur desktop X11/Wayland
\-- pyproject.toml       # Metadata versi 0.4.0, konfigurasi ruff & pytest
```

## Menjalankan & Smoke Test

Jalankan antarmuka desktop:

```bash
./launch.sh
```

Verifikasi cepat backend dan gerbang kualitas dalam satu baris:

```bash
python3 -c "import megaparted; from megaparted.core.scanner import scan_all_disks; from megaparted.core.tool_caps import probe_capabilities; print(f'MegaParted v{megaparted.__version__} OK | Disks: {len(scan_all_disks())} | Caps: {probe_capabilities().has_clone}/{probe_capabilities().testdisk}/{probe_capabilities().has_windows_tools}')" && xvfb-run -a ./scripts/check.sh
```

## Dokumentasi Kerja

- Lingkup & batasan sistem: `docs/BRIEF.md`
- Keputusan arsitektur: `docs/adr/`
- SOP operasional & pemulihan insiden: `docs/RUNBOOK.md`

## Lisensi & Atribusi

Dilisensikan di bawah **MIT License** (c) 2026 Hizam Nahari / Megapass Intra Solusindo (`LICENSE`). Nama perangkat lunak pihak ketiga (`GNU Parted`, `util-linux`, `GPT fdisk`/`sgdisk`, `GNU ddrescue`, `Partclone`, `TestDisk`, `chntpw`, `dislocker`, `efibootmgr`, `e2fsprogs`, `ntfs-3g`, `dosfstools`, `exfatprogs`, `btrfs-progs`, `smartmontools`, `PyQt6`/`Qt`) disebutkan semata untuk kompatibilitas (*nominative fair use*) tanpa afiliasi resmi.
