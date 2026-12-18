# ADR 0004 - Worker QThread Asinkron, Matriks Konflik 4 Aturan, dan Fail-Fast Parsial

- **Status**: Superseded by ADR 0007
- **Tanggal**: 2026-12-18
- **Bukti**: `megaparted/workers/task_worker.py`, `megaparted/core/queue_validator.py`, `megaparted/ui/queue_panel.py`, commit `03e99e2`, `5f497f1`

## Konteks
Pada v0.1.0, eksekusi antrean berjalan sinkron di main Qt thread (`processEvents()`), membuat jendela freeze saat `mkfs`/`ntfsresize`/`e2fsck` berjalan. Selain itu, mengantrekan dua perubahan geometri berantai pada satu disk berisiko menabrak offset/nomor partisi yang bergeser pasca-`partprobe`.

## Keputusan
Jalankan pemindaian (`ScanWorker`) dan eksekusi antrean (`QueueWorker`) pada `QThread` terpisah. Terapkan matriks konflik 4 aturan di `queue_validator.py` (larang campur `wipe_init` dengan op lain di disk sama, larang op pada partisi yang akan dihapus, larang duplikat/campur `format+resize`, dan batasi maks 1 op geometri `create`/`delete`/`resize` per disk per batch). Saat satu langkah gagal, hentikan sisa antrean, tandai sisa sebagai `cancelled`, kosongkan antrean basi, dan pindai ulang disk otomatis. Hapus item antrean berjalan instan dengan bar `Undo` inline 6 detik.

## Alternatif yang Ditolak
- **Eksekusi sinkron di main thread (`processEvents()`)**: menyebabkan UI tidak responsif pada operasi I/O disk lambat.
- **Simulasi virtual layout multi-geometri di memori (gaya GParted penuh)**: kompleksitas tinggi dan rawan mismatch offset alignment sektor kernel.

## Konsekuensi
- **Lebih mudah**: antarmuka selalu responsif, status gagal parsial jelas (`Berhasil`/`Gagal [ERR_*]`/`Dibatalkan`), dan risiko tabrakan offset antar-operasi dihilangkan.
- **Perlu diawasi**: untuk membuat beberapa partisi berurutan pada satu disk, operator menerapkan per langkah (1 klik Apply lalu antre berikutnya setelah auto-refresh).

## Syarat Tinjau Ulang
Buka kembali jika operator sering membutuhkan pembuatan batch 3-4 partisi sekaligus pada 1 drive dalam satu klik Apply.
