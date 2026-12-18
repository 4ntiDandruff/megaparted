# ADR 0007 - Virtual Staging Engine Berantai, Geometri Penuh, dan Diagnostik Read-Only

- **Status**: Accepted
- **Tanggal**: 2026-12-18
- **Menggantikan**: ADR 0003, ADR 0004
- **Bukti**: `megaparted/core/virtual_engine.py`, `megaparted/core/ops_resize.py`, `megaparted/core/ops_table.py`, `megaparted/core/ops_advanced.py`, `megaparted/core/ops_diagnostics.py`, `megaparted/workers/task_worker.py`, `megaparted/workers/diag_worker.py`, `tests/test_loopback_v03_e2e.py`

## Konteks
Batasan ADR 0004 (maksimal 1 operasi geometri per disk tanpa simulasi virtual) dan ADR 0003 (resize ujung kanan saja) membatasi alur kerja meja servis yang ingin mengantrekan rangkaian mutasi (mis. `Delete` -> `Create` 2 partisi -> `Label` -> `Flags`) sekaligus melihat preview tata letak sebelum `Apply`, serta membutuhkan Move, Split, Merge, Allocate Free Space, konversi MBR <-> GPT non-destruktif, dan diagnostik S.M.A.R.T./Surface Test.

## Keputusan
1. **Virtual Staging Engine**: `virtual_engine.py` menjalankan simulasi murni (*immutable deep-copy*) atas seluruh antrean `QueuedOp`, menghasilkan ID partisi virtual (`virt:<disk>:<seq>`) yang langsung tampil di Volume Table dan Disk Map dengan tumpukan `Undo`/`Redo`/`Discard`. Saat `Apply`, `QueueWorker` memetakan ID virtual ke node kernel aktual via diff `lsblk`.
2. **Geometri Penuh & Tabel**: dukung geser awal partisi (`sfdisk --move-data --move-use-fsync`), `Split`, `Merge` (ruang Unallocated maupun copy-merge 2 partisi ke folder terpisah via mount `/tmp` ber-`try/finally`), `Allocate Free Space`, `Flags` allowlisted (`parted set`), konversi MBR <-> GPT (`sgdisk -g` / `sgdisk -m` dengan batas `<=4` partisi & `<=2 TiB`), serta filesystem `BTRFS` dan `linux-swap`.
3. **Diagnostik Read-Only pada OS Disk**: operasi baca murni (`Disk Health` via `smartctl -j`, `Check Partition` read-only, `Surface Test` read-only via `badblocks` tanpa `-w`/`-n`, dan `Properties`) diizinkan pada disk OS aktif, sementara seluruh mutasi tulis dan repair tetap terkunci 100% di lapisan core maupun UI.

## Konsekuensi
- **Lebih mudah**: alur staging penuh persis AOMEI, integritas data Move/Split/Merge/Convert terverifikasi SHA-256 pada loopback kernel nyata.
- **Perlu diawasi**: mutasi in-place (`resize`, `move`, `split`, `merge`, `allocate`, `convert_pt`, `wipe_init`) mengunci tombol `Cancel Remaining` pada dialog progress selama fase tulis berlangsung guna mencegah korupsi tabel partisi.
