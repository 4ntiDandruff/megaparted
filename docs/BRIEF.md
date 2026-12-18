# BRIEF: MegaParted v1.0.0

## Masalah Nyata & Pengguna
- **Pengguna**: Teknisi perangkat keras laptop & ponsel pada workstation Linux desktop (X11/Wayland) di meja servis.
- **Masalah**: Kebutuhan pengelola partisi dan alat servis storage lengkap bergaya AOMEI Partition Assistant (multi-disk overview, simulasi staging virtual, geometri penuh, konversi MBR <-> GPT, diagnostik S.M.A.R.T./Surface Test, kloning tahan bad-sector, pemulihan partisi terhapus, serta utilitas servis Windows) secara 100% native Linux tanpa webview dan tanpa risiko menimpa disk OS aktif.

## Lingkup Aktual (In Scope - v1.0.0)
- **Antarmuka 3 Zona Gaya AOMEI (Full English, Light Mode Solid Matte 100% Borderless)**:
  - Top Toolbar (`Apply`, `Undo`, `Redo`, `Discard`, `Refresh`, `Clone`, `Recover`, `Win Tools`, `Health`, `Surface`, `Check FS`), Left Contextual Sidebar + `Pending Operations`, Right Split (Volume Table + usage bar + Stacked Multi-Disk Map + Right-Click Context Menu), Status Bar, visual ruler + drag bar di dialog ukuran dengan toggle satuan terpadu `GB`/`MB` (`.000`), serta ikon Solid Matte native.
- **Virtual Staging Engine**: simulasi murni antrean berantai (`virt:<disk>:<seq>`) + `Undo`/`Redo`/`Discard` + resolusi otomatis saat `Apply`.
- **Operasi Partisi & Tabel (Terkunci 100% dari Disk OS)**: Wipe & Init (`GPT`/`MBR`/`Raw` + zero-fill 10 MiB), Create, Delete, Format & Label (`EXT2/3/4`, `NTFS`, `FAT32`, `exFAT`, `BTRFS`, `linux-swap`), `Resize/Move` (`sfdisk --move-data --move-use-fsync`), `Split`, `Merge` (Unallocated & 2 partisi data), `Allocate Free Space`, `Change Flags`, cek 4K alignment, `Convert MBR <-> GPT` (`sgdisk`).
- **Diagnostik Read-Only (Diizinkan pada Disk OS)**: `Disk Health (S.M.A.R.T.)`, `Check Partition` read-only/repair, dan `Surface Test` read-only (`badblocks`, grid 200 blok + Cancel aman).
- **Disk/Partition Clone & Partition Recovery**:
  - `Clone Disk` (`ddrescue`, OS disk diizinkan sebagai Source, terkunci sebagai Target, auto `sgdisk -e`).
  - `Clone Partition` (`partclone` Smart used-blocks & `ddrescue` Rescue, target partisi atau Unallocated gap, regenerasi UUID opsional).
  - `Partition Recovery` (`testdisk` quick scan + pemulihan tabel partisi tanpa format data).
- **Windows Bench Servicing Tools**: `UEFI Boot Manager` (`efibootmgr`), `Windows Password Reset` (`chntpw` dengan backup atomik wajib `SAM.bak_YYYYMMDD_HHMMSS` + `SYSTEM.bak_*`), dan `BitLocker Unlock` (`dislocker` + mount read-only/read-write & unmount 2 lapis).
- **Hak Akses & Portabilitas**: root pass-through, default `sudo -n`, fallback `"Relaunch as Root (pkexec)"`, serta deteksi kapabilitas CLI dinamis (`tool_caps.py`).

## Bukan Lingkup (Out of Scope)
- Fitur Windows-only non-relevan (PC Cleaner, App Mover, Defrag NTFS, WinPE Maker, Windows To Go, Dynamic Disk) serta `SSD Secure Erase` (`hdparm`/`nvme format`).
- Runtime webview/Electron, server HTTP lokal, database SQLite, atau telemetri jaringan.

## Batasan Keras
- Runtime: Linux x86_64, Python 3.10+ (teruji Python 3.14.4), `python3-pyqt6` (Qt 6.10.2 `Fusion`), utilitas inti Linux + paket opsional ringan (`gddrescue`, `partclone`, `testdisk`, `chntpw`, `dislocker`, `efibootmgr`).
- Kualitas & Resource: seluruh berkas kode `<300` baris, `VmRSS` terukur `72.9 MB`, `0` warning stderr, lolos `108` tes otomatis (102 unit/UI + 6 loopback E2E).
