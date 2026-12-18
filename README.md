# MegaParted

Pengelola partisi disk desktop native Linux berbasis PyQt6 untuk meja servis perangkat keras. Berjalan langsung di atas utilitas block kernel Linux tanpa browser, webview, atau server HTTP lokal.

## Topologi Sistem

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
[ Linux Kernel Block Subsystem (/dev/sd*, /dev/nvme*, /dev/mmcblk*) ]
```

## Fitur Utama

- **Single Drive Focus**: daftar drive fisik murni (`TYPE=disk`, skip `zram`/`loop`) dipisahkan jelas antara USB removable, internal, dan disk sistem OS.
- **Operasi Lengkap**: Wipe & Inisialisasi Tabel Partisi (`GPT`, `MBR/msdos`, `Raw` + opsional zero-fill 10 MiB), Create Partition (offset byte presisi + auto-format), Format (`FAT32`, `exFAT`, `NTFS`, `EXT4`), Resize aman (`EXT2/3/4`, `NTFS`), Ganti Label (`FAT32`, `exFAT`, `NTFS`, `EXT2/3/4`), dan Hapus Partisi.
- **Antrean Non-Blocking & Undo**: eksekusi di `QThread` terpisah dengan log langsung, matriks anti-konflik antrean, hapus item instan dengan bar `Undo` inline 6 detik, dan satu gerbang konfirmasi fisik sebelum tulis ke disk.
- **Proteksi Whole-OS-Disk**: melacak partisi hingga disk induk (`PKNAME`) dan memblokir seluruh operasi mutasi jika memuat `/`, `/boot`, `/boot/efi`, atau `[SWAP]`.

## Tech Stack & Prasyarat

- **OS & Runtime**: Linux x86_64 (X11/Wayland), Python 3.10+, `python3-pyqt6` (Qt6 `Fusion`).
- **Utilitas Sistem**: `util-linux` (`lsblk`, `wipefs`), `parted`, `e2fsprogs` (`mkfs.ext4`, `e2label`, `e2fsck`, `dumpe2fs`, `resize2fs`), `dosfstools` (`mkfs.vfat`, `fatlabel`), `ntfs-3g` (`mkfs.ntfs`, `ntfslabel`, `ntfsinfo`, `ntfsresize`), `exfatprogs` (`mkfs.exfat`, `exfatlabel`), `udev` (`udevadm`), serta akses `sudo -n`.
- **Dev & Gate**: `python3-pytest`, `ruff`, `xvfb-run`.

## Struktur Proyek

```text
megaparted/
|-- docs/                     # Dokumentasi kerja (BRIEF, ADR, RUNBOOK)
|-- pyproject.toml            # Konfigurasi ruff & pytest
|-- launch.sh                 # Peluncur desktop Wayland/X11
|-- scripts/check.sh          # Gate lint, compile, <300L, R3 UI, OPSEC & pytest
|-- megaparted/
|   |-- __main__.py           # Entrypoint `python3 -m megaparted`
|   |-- core/                 # errors, models, safety, scanner, queue_validator, ops_*
|   |-- workers/              # ScanWorker & QueueWorker (QThread)
|   \-- ui/                   # PyQt6 100% borderless OLED (theme, icons, dialogs, panels)
\-- tests/                    # Unit, UI smoke, worker, loopback E2E, dan Break-It Pass
```

## Menjalankan & Verifikasi

```bash
chmod +x launch.sh
./launch.sh
```

Smoke test read-only & gate kualitas:

```bash
python3 -c "from megaparted.core.scanner import scan_all_disks; print('Disks:', len(scan_all_disks()))"
xvfb-run -a ./scripts/check.sh
xvfb-run -a ./scripts/check.sh --e2e
```

## Dokumentasi Kerja

- Ringkasan lingkup & batasan: `docs/BRIEF.md`
- Keputusan arsitektur bernomor: `docs/adr/`
- SOP operasional & pemulihan insiden: `docs/RUNBOOK.md`

## Lisensi & Atribusi

Dilisensikan di bawah **MIT License** (c) 2026 Hizam Nahari / Megapass Intra Solusindo. Lihat berkas `LICENSE`. Nama perangkat lunak sistem Linux pihak ketiga (`GNU Parted`, `util-linux`, `e2fsprogs`, `ntfs-3g`, `dosfstools`, `exfatprogs`, `PyQt6`/`Qt`) disebutkan untuk tujuan kompatibilitas (*nominative fair use*) tanpa afiliasi resmi.
