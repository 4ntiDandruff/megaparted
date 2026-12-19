# Changelog

Semua perubahan penting pada proyek ini dicatat dalam berkas ini.
Format berbasis [Keep a Changelog](https://keepachangelog.com/en/1.0.0/) dan mematuhi [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-12-19

### Added
- Shell 3 zona identik AOMEI v10.10-v11.0 (Opsi A Solid Matte borderless): Royal Blue 2 lapis (`#2D54FF`/`#2D66FF`), badge oranye `Apply` (`#1530A5`/`#FF8E47`), 9 tab kategori dropdown popover (`Clone`, `Convert`, `Free up`, `Recover`, `Wipe`, `Test`, `Tools`, `Virtual Disk`, `Backup`), menu hamburger (`Settings`, `Copy Logs`, `About`), serta dialog banner Royal Blue (`#2665FF`).
- Right Contextual Sidebar (`284px`) dengan `UsagePieWidget` dan `InlineInspectorPanel` (`Properties` / `Properties & Health`, tombol kembali, salin clipboard, dan kartu S.M.A.R.T. inline).
- Sensor suhu disk non-blocking (`temp_probe.py`: `hwmon` sysfs + fallback `smartctl`), tabel 7 kolom AOMEI dengan tombol toggle kolom, serta Disk Map 3-state usage bar (`#93A5C1`/`#2568FF`/`#F63F42`) + pil suhu live `°C`.
- Operasi inti baru: `1-Click Adjust Space` (`dialogs_adjust.py`), `Quick Partition` 1-9 dengan shortcut angka `1..9` + lock/unlock + preview (`ops_quick.py`, `dialogs_quick.py`), submenu `Advanced >` 12 item (`ops_advanced_extra.py`, `dialogs_advanced.py`), serta `Pending Operations` & `Operation Progress` 2 kolom dual progress bar.
- Suite Wave 2 native Linux: `Disk Speed Test` Simple + Pro Mode (`ops_speed.py`, `dialogs_speed.py`), upgrade `Disk Surface Test` grid 20x10 + Quick Check (`dialog_surface.py`), 4-Method Wipe + `Shred Files` + `SSD Secure Erase` (`ops_wipe.py`, `dialogs_wipe.py`), `Free up` (`Disk Space Analyzer`, `Duplicate Files Finder` SHA-256, `Delete Large Files`, `PC Cleaner`, `App/Folder Mover` symlink), `Backup & Restore` (`partclone`/`dd` + `zstd`), `Clone Settings` & `Migrate OS`, `Recover Data` (`photorec`), `Boot Repair`, `Virtual Disk` (`VHD/VHDX/IMG/QCOW2`), `Make Bootable Media`, `Extend Wizard`, `Users & Groups`, `Hardware/Win11 Readiness`, serta upgrade 2 kolom + 7 ikon `UEFI Boot Manager` dengan backup/restore JSON.

### Changed
- Layout utama dibalik ke kanan untuk sidebar kontekstual sesuai AOMEI v10.10-v11.0; seluruh berkas tetap modular (`<300` baris/berkas) dan 100% patuh R3 borderless.
- Paket Debian `megaparted_1.0.0_all.deb` dibentuk lewat `scripts/build_deb.sh` dengan total 141 tes otomatis (135 unit/UI + 6 kernel loopback E2E), 100% type hints, dan dokumentasi kerja `docs/` (`BRIEF.md`, `RUNBOOK.md`, ADR `0009`-`0010`).

### Fixed
- Hardening 17 bug fungsional & keselamatan v1.0.0: deteksi header `partclone-image` -> `partclone.restore` fail-closed pada Restore + stderr `TemporaryFile` bebas deadlock 64 KB (`ops_backup.py`), penggantian seluruh `shutil.which` ke `find_tool` (`/usr/sbin`), pembatalan mid-run `Popen` pada Wipe/ISO-to-USB/Restore + validasi error nyata `dd` zero-wipe (`ops_wipe.py`, `ops_users.py`), swap folder atomik rename-backup + rollback pada `App/Folder Mover` (`ops_freeup.py`), alokasi & daftar multi-NBD `/dev/nbd0..15` (`ops_vhd.py`), dan pagar path kritis `mount_or_unmount_part` (`ops_advanced_extra.py`).
- Perbaikan sinkronisasi UI & kontrol v1.0.0: staging atomik multi-op `enqueue_many` (1 langkah Undo), sinkronisasi spinbox & lock `Quick Partition`, pelacakan partisi donor di strip `1-Click Adjust`, routing tab `Windows Servicing Tools` (0/1/2), `PhotoRec` non-blocking `QThread`, error inline `Clone Settings` & Free up, ikon `chevron_up`/`chevron_down` UEFI, wiring `Quick Check` Surface Test & `Wipe Before Format`, propagasi live suhu `°C`/`°F`, guard OS disk di ribbon, serta submenu `Advanced >` di right sidebar.

### Removed
- Dead code transisi v0.4: kelas `UsageBarDelegate` + `ROLE_USAGE_PCT` (`table_delegates.py`), 7 signal legacy yang tidak pernah di-emit (`top_toolbar.py`, `action_sidebar.py`, `status_bar.py`), 2 slot yatim (`main_window.py`), dan entri SVG yatim `chevron_right` (`icons.py`).

## [0.5.0] - 2026-12-19

### Added
- Toggle satuan terpadu `GB`/`MB` (`megaparted/ui/unit_controls.py`: `SmartSizeSpinBox`, `UnitToggle`), pemformatan pemisah ribuan titik (`.000`) dan desimal koma gaya Indonesia, dukungan tombol titik numpad, serta snapping drag 1 GB pada mode `GB`.
- Ruler visual proporsional dan drag bar interaktif pada seluruh dialog ukuran (`Resize/Move`, `Create`, `Split`, `Allocate Free Space`) melalui `resize_slider.py` dan `split_slider.py`.
- Ikon aplikasi Solid Matte MegaParted (`megaparted/ui/svg/megaparted.svg` & `megaparted.png`) pada window icon, top toolbar, dan launcher desktop.
- Status bar khusus (`status_bar.py`), delegasi usage bar (`table_delegates.py`), serta tambahan tes regresi dan E2E (`tests/test_audit_regressions.py`, `tests/test_loopback_v04_e2e.py`) hingga total 108 tes otomatis.

### Changed
- Antarmuka 3 zona AOMEI diselaraskan menyeluruh: ribbon toolbar (`Check FS`), sidebar kontekstual, peta partisi bebas distorsi skala (`partition_bar.py`), kartu S.M.A.R.T., serta konsistensi warna semantik, input, dan footer di seluruh dialog.
- Docstring `megaparted/ui/__init__.py`, `README.md`, `docs/BRIEF.md`, dan `docs/RUNBOOK.md` disinkronkan ke `v0.5.0` berdasarkan pengukuran runtime aktual.

### Fixed
- Hardening cleanup `QThread` saat dialog ditutup (`dialogs_base.py`, `dialogs_clone.py`, `dialogs_diag.py`, `dialogs_recovery.py`, `dialogs_windows.py`), batas endpoint `SmartSizeSpinBox` mode `GB`, lantai ukuran minimum filesystem pada `Split`, race condition refresh `UEFI Boot Manager` (`tab_uefi.py`), locale `LC_ALL=C` pada `badblocks`, dan penutupan pipe FD di `clone_stream.py`.
- Hardening pengecekan partisi termount untuk SAM/BTRFS/NTFS (`ops_windows.py`, `ops_diagnostics.py`), validasi batas `Allocate`, penjaga ruang bebas `Merge`, blokir no-op `Resize`, dan regenerasi UUID NTFS pasca-kloning (`ops_clone.py`).

### Removed
- Helper tak terpakai `make_mb_spinbox()` beserta import yatim `QLocale`/`QSpinBox` di `dialogs_base.py`, entri ikon yatim `"tools"` di `icons.py`, dan parameter mati `status_text` pada `TopToolbar.update_state()`.

## [0.4.0] - 2026-12-18

### Added
- Deteksi kapabilitas CLI dinamis (`megaparted/core/tool_caps.py`) untuk `ddrescue`, `partclone.*`, `testdisk`, `efibootmgr`, `chntpw`, dan `dislocker` lintas `$PATH` + `/usr/sbin` agar fitur degradasi halus jika biner opsional tidak terpasang.
- Mesin kloning `Clone Disk` (`ddrescue`, auto-fix backup GPT `sgdisk -e`, OS disk diizinkan sebagai Source dan terkunci dari Target) dan `Clone Partition` (`partclone` Smart used-blocks + `ddrescue` Rescue, target partisi/Unallocated gap, regenerasi UUID) lengkap dengan dialog progres & `Cancel` aman (`clone_stream.py`, `ops_clone.py`, `dialogs_clone.py`).
- Wizard `Partition Recovery` berbasis `testdisk` quick search non-interaktif (`ops_recovery.py`, `dialogs_recovery.py`) untuk memindai dan memulihkan entri partisi terhapus tanpa memformat data.
- Toolbox 3 tab `Windows Servicing Tools` (`ops_uefi.py`, `ops_windows.py`, `tab_uefi.py`, `dialogs_windows.py`): `UEFI Boot Manager` (`efibootmgr`), `Windows Password Reset` (`chntpw` dengan backup atomik wajib `SAM.bak_YYYYMMDD_HHMMSS` + `SYSTEM.bak_*`), dan `BitLocker Unlock` (`dislocker` dengan tombol `Lock & Unmount` 2 lapis).
- ADR `0008`, worker `v04_worker.py`, tombol toolbar `Clone`/`Recover`/`Win Tools`, serta suite uji loopback E2E `tests/test_loopback_v04_e2e.py` (total 102 tes otomatis).

## [0.3.0] - 2026-12-18

### Added
- Antarmuka 3 zona bergaya AOMEI Partition Assistant Full English dengan tema Light Mode Solid Matte 100% borderless (`TopToolbar`, `ActionSidebar`, `VolumeTableWidget`, `StackedDiskMapWidget`, `AomeiPartitionBar`, dan Right-Click Context Menu penuh).
- `VirtualLayoutEngine` (`megaparted/core/virtual_engine.py`) dan `StagingController` untuk simulasi langsung antrean multi-operasi berantai (`virt:<disk>:<seq>`) lengkap dengan `Undo`, `Redo`, `Discard`, serta pemetaan ID virtual otomatis pada `QueueWorker`.
- Operasi geometri & tabel penuh: `Resize/Move Partition` (geser offset awal via `sfdisk --move-data --move-use-fsync`), `Split Partition`, `Merge Partitions` (Unallocated maupun copy-merge 2 partisi data ke folder), `Allocate Free Space`, `Change Flags` (`parted set`), deteksi 4K alignment, `Convert MBR <-> GPT` non-destruktif (`sgdisk`), serta dukungan `BTRFS` dan `linux-swap`.
- Diagnostik langsung (read-only diizinkan pada disk OS aktif): `Disk Health (S.M.A.R.T.)` (`smartctl -j`), `Check Partition` (`e2fsck`/`fsck.vfat`/`fsck.exfat`/`ntfsfix`/`btrfs check --readonly`), dan `Surface Test` read-only (`badblocks` dengan peta grid 200 blok real-time & Cancel aman).
- Jalur elevasi hak akses fleksibel: pass-through langsung saat `uid == 0`, default `sudo -n` non-interaktif, serta tombol banner `"Relaunch as Root (pkexec)"` untuk mesin Linux tanpa `NOPASSWD`.
- ADR baru `0006` (UI Light Matte 3 Zona AOMEI) dan `0007` (Virtual Staging & Geometri Penuh), finalisasi ADR `0005` (`Accepted`), serta suite uji loopback E2E `tests/test_loopback_v03_e2e.py` (total 91 tes otomatis).

### Changed
- Seluruh operasi tulis tetap mengunci penuh disk sistem OS aktif (`PKNAME`), sementara inspeksi read-only (`Disk Health`, `Surface Test`, `Check Partition` read-only, `Properties`) kini diizinkan pada disk OS.
- Penutupan jendela (`closeEvent`) dan tombol `Cancel Remaining` dikunci selama fase mutasi struktur in-place agar tabel partisi tidak korup.

### Removed
- Komponen antarmuka single-drive v0.2 (`drive_delegate.py`, `sidebar_panel.py`, `workspace_card.py`, `queue_panel.py`) yang digantikan penuh oleh tata letak multi-disk 3 zona AOMEI.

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
