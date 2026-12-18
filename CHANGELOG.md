# Changelog

Semua perubahan penting pada proyek ini dicatat dalam berkas ini.
Format berbasis [Keep a Changelog](https://keepachangelog.com/en/1.0.0/) dan mematuhi [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.2.1] - 2026-12-18

### Added
- Fixture bersama `qt_app` di `tests/conftest.py` dan pemeriksaan sintaks shell `bash -n` pada `scripts/check.sh`.

### Changed
- Aturan linter `ruff` di `pyproject.toml` diperketat mencakup `SIM`, `C4`, `ARG`, `PIE`, dan `RUF`; seluruh kode dan tes disesuaikan hingga 0 peringatan.
- Helper deteksi mountpoint sistem disatukan ke `megaparted.core.safety.has_system_mount` dan atribut `WipeInitDialog.OPTIONS` dikunci menjadi `tuple` immutable.
- `README.md` diselaraskan ke gaya Mode D yang ringkas dengan angka ukur runtime aktual (`VmRSS 73.2 MB`, 67 tes otomatis).
- `.gitignore` menambahkan `.ruff_cache/` serta ekstensi berkas kredensial (`*.p12`, `*.pfx`, `*.jks`, `*.kdbx`, `*.session-journal`).

### Removed
- Duplikasi fixture `qt_app` lokal pada berkas tes UI, helper duplikat `_has_sys_mount`, pola `npm`/`yarn` usang di `.gitignore`, dan cabang pemeriksaan `blueprint.md` yang sudah dipensiunkan dari `scripts/check.sh`.

## [0.2.0] - 2026-12-18

### Added
- Arsitektur clean-room modular `megaparted/` (`core/`, `workers/`, `ui/`) dengan seluruh berkas sumber `<300` baris dan kode error mesin terstruktur (`ERR_*`).
- Worker asinkron `QThread` (`ScanWorker`, `QueueWorker`) + `ProgressDialog` live log dan penanganan gagal parsial (berhenti aman + ringkasan + refresh otomatis).
- `WipeInitDialog` & `wipe_and_init_table` terpadu (`GPT`, `MBR/msdos`, atau `Raw/none` + opsional zero-fill 10 MiB) serta penanganan visual drive tanpa tabel partisi.
- Dukungan penuh `exfat` termasuk `exfatlabel` dan pemetaan `parted` `exfat -> ntfs` sebelum `mkfs.exfat`.
- `QueuePanel` dengan matriks anti-konflik (`queue_validator`), hapus item instan + bar `Undo` inline 6 detik, dan `ConfirmApplyDialog` tunggal sebelum eksekusi fisik.
- Dokumentasi kerja `docs/BRIEF.md`, `docs/adr/0001..0005`, dan `docs/RUNBOOK.md` (menggantikan `blueprint.md` pra-build).
- Gerbang kualitas `./scripts/check.sh` (`ruff`, `pytest`, `<300L`, R3 UI borderless check, pemindai OPSEC), suite E2E loopback `/tmp/*.img` (`--e2e`), Break-It Pass (`tests/test_breakit.py`), serta `LICENSE` MIT.

### Changed
- Antarmuka PyQt6 dirombak total menjadi 100% Borderless Solid Matte OLED (`Fusion`, palet WCAG terverifikasi, radius konsentris, ikon solid inline SVG 24x24, chevron `QPixmap` in-memory tanpa berkas `/tmp`).
- Refresh drive mempertahankan seleksi disk dan partisi aktif; `Ganti Label` dinonaktifkan otomatis untuk filesystem yang belum didukung.

### Fixed
- `unmount_device` kini melepas seluruh mountpoint anak secara rekursif terdalam lebih dulu sebelum `wipe` atau `change_label`.
- Parser `resize2fs -P` menggunakan regex ketat dikalikan `Block size` aktual `dumpe2fs -h`, dan `get_resize_bounds` menonaktifkan shrink bila ruang terpakai tidak terbaca.
- `split_part_name` dan `validate_dev_name` menutup celah newline trailing (`\Z`) dan menolak nama disk utuh (`nvme0n1`, `mmcblk0`, `loop0`).
- Penanganan disk MBR (`lsblk PTTYPE=dos`) dengan batas aman 4 partisi primary serta batas minimum `36 MiB` untuk `FAT32`.

### Removed
- Berkas monolit legacy `main_qt.py` (1.513 baris) dan `disk_engine.py` (705 baris); tetap tersimpan pada tag arsip `v0.1.0-legacy`.

## [0.1.0] - 2026-11-30

### Added
- Rilis awal MegaParted v0.1.0 desktop native Linux PyQt6 dengan backend `disk_engine.py`, antarmuka *Single Drive Focus*, dan proteksi `is_system_device`.
