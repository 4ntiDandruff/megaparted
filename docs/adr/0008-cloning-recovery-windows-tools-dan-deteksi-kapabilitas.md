# ADR 0008 - Disk/Partition Clone, Partition Recovery, Alat Servis Windows, dan Deteksi Kapabilitas Dinamis

- **Status**: Accepted
- **Tanggal**: 2026-12-18
- **Bukti**: `megaparted/core/tool_caps.py`, `megaparted/core/clone_stream.py`, `megaparted/core/ops_clone.py`, `megaparted/core/ops_recovery.py`, `megaparted/core/ops_uefi.py`, `megaparted/core/ops_windows.py`, `megaparted/workers/v04_worker.py`, `tests/test_loopback_v04_e2e.py`

## Konteks
Operasi meja servis modern memerlukan penyelamatan/kloning disk bermasalah (`ddrescue`), kloning cepat blok terpakai (`partclone`), pemulihan partisi terhapus (`testdisk`), serta utilitas servis Windows langsung dari Linux (`efibootmgr`, `chntpw`, `dislocker`). Namun saat aplikasi dijalankan di mesin Linux lain yang belum memasang seluruh paket opsional tersebut, aplikasi tidak boleh crash.

## Keputusan
1. **Deteksi Kapabilitas Dinamis (`tool_caps.py`)**: pindai biner lintas `$PATH` + `/usr/sbin:/sbin` tanpa subprocess saat startup; tombol fitur otomatis nonaktif dengan tooltip panduan paket jika biner opsional tidak terpasang.
2. **Disk & Partition Clone (`ops_clone.py`, `clone_stream.py`)**: paksa `LC_ALL=C` agar format progres stabil lintas locale; izinkan disk OS sebagai **Source** (read-only) sambil mengunci 100% disk OS dari **Target**; perbaiki header GPT cadangan (`sgdisk -e`) saat target lebih besar dan regenerasi UUID pasca-kloning partisi (`tune2fs -U random` / `btrfstune -f -u`) agar bebas bentrok mount.
3. **Partition Recovery (`ops_recovery.py`)**: jalankan `testdisk /log /cmd <dev> analyze,search` dengan `stdin=DEVNULL` di folder `/tmp` terisolasi, saring temuan vs tabel aktif, dan pulihkan entri partisi via `parted mkpart` tanpa memformat ulang data.
4. **Windows Bench Servicing (`ops_uefi.py`, `ops_windows.py`)**: validasi ketat ID hex 4-digit pada `efibootmgr`, wajibkan backup atomik bertanda waktu (`SAM.bak_YYYYMMDD_HHMMSS` dan `SYSTEM.bak_*`) sebelum mutasi `chntpw`, serta bersihkan dua lapis mount (`mount_dir` lalu `raw_dir`) pada sesi `dislocker`.

## Konsekuensi
- **Lebih mudah**: fitur meja servis lengkap ala AOMEI + alat penyelamatan Windows berjalan native dengan degradasi halus di host minimal, seluruh alur kloning & recovery terverifikasi SHA-256 pada loopback kernel nyata.
- **Perlu diawasi**: biner opsional yang dijalankan via `sudo` membuat berkas `/tmp` milik root; pembersihan wajib melalui `cleanup_root_dir()` di blok `finally`.
