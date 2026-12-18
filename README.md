# MegaParted v0.2.1

Pengelola partisi disk desktop native Linux berbasis PyQt6 untuk meja servis perangkat keras. Aplikasi ini menjalankan langsung utilitas block kernel Linux tanpa runtime browser, dilengkapi proteksi otomatis untuk disk sistem OS aktif.

## Topologi

```text
[ ./launch.sh / Desktop Launcher ]
        |
        v
[ megaparted/ui/ ]       PyQt6 Fusion, 100% borderless OLED
        |  Qt Signals
        v
[ megaparted/workers/ ]  QThread asinkron (ScanWorker, QueueWorker)
        |  Typed DiskEngineError (ERR_*)
        v
[ megaparted/core/ ]     safety, scanner, queue_validator, ops_*
        |  subprocess.run(argv, shell=False) + sudo -n
        v
[ Kernel Block Layer ]   /dev/sd*, /dev/nvme*, /dev/mmcblk*
```

## Kemampuan & Angka Terukur

- **Deteksi Drive Fisik**: memisahkan USB removable, drive internal, disk sistem OS, dan drive tanpa tabel partisi (`pttype=None`).
- **Operasi Disk**: inisialisasi tabel partisi (`GPT`, `MBR/msdos`, `Raw` + opsional zero-fill 10 MiB), buat partisi baru, format dan ubah label (`FAT32`, `exFAT`, `NTFS`, `EXT2/3/4`), resize aman (`EXT2/3/4`, `NTFS`), dan hapus partisi.
- **Antrean Non-Blocking**: berjalan di `QThread` terpisah dengan matriks anti-konflik, hapus item instan + bar Undo inline 6 detik, serta konfirmasi tunggal sebelum tulis fisik.
- **Footprint Terukur**: `VmRSS 73.2 MB` saat aktif (Python 3.14 + Qt 6.10.2), `0%` CPU idle, seluruh berkas sumber `<300` baris, lolos `67` tes otomatis (termasuk uji loopback E2E `/tmp/*.img` dan Break-It Pass).

## Tech Stack & Prasyarat

- **Runtime**: Linux x86_64 (X11/Wayland), Python 3.10+, `python3-pyqt6` (Qt6 `Fusion`).
- **Utilitas Sistem**: `util-linux`, `parted`, `e2fsprogs`, `dosfstools`, `ntfs-3g`, `exfatprogs`, `udev`, dan akses `sudo -n`.
- **Pengujian**: `python3-pytest`, `ruff`, `xvfb-run`.

## Struktur Direktori

```text
megaparted/
|-- docs/                # BRIEF.md, adr/0001..0005, RUNBOOK.md
|-- megaparted/
|   |-- __main__.py      # Entrypoint `python3 -m megaparted`
|   |-- core/            # Validasi, scanner, anti-konflik, operasi disk
|   |-- workers/         # QThread ScanWorker & QueueWorker
|   \-- ui/              # Komponen PyQt6 OLED borderless
|-- scripts/
|   \-- check.sh         # Gate ruff, bash -n, compile, <300L, R3 UI, OPSEC, pytest
|-- tests/               # Unit, UI smoke, worker, loopback E2E, Break-It Pass
|-- launch.sh            # Peluncur desktop X11/Wayland
\-- pyproject.toml       # Metadata versi, konfigurasi ruff & pytest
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

Dilisensikan di bawah **MIT License** (c) 2026 Hizam Nahari / Megapass Intra Solusindo (`LICENSE`). Nama perangkat lunak pihak ketiga (`GNU Parted`, `util-linux`, `e2fsprogs`, `ntfs-3g`, `dosfstools`, `exfatprogs`, `PyQt6`/`Qt`) disebutkan semata untuk kompatibilitas (*nominative fair use*) tanpa afiliasi resmi.
