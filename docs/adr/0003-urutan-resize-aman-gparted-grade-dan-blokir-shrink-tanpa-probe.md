# ADR 0003 - Urutan Resize Aman Ala GParted dan Blokir Shrink Bila Data Terpakai Tidak Terbaca

- **Status**: Superseded by ADR 0007 (bagian resize ujung kanan saja; urutan shrink aman & blokir tanpa probe tetap berlaku)
- **Tanggal**: 2026-12-18
- **Bukti**: `megaparted/core/ops_resize.py`, `megaparted/core/scanner.py`, `tests/test_loopback_e2e.py`, commit `81609a7`, `03e99e2`

## Konteks
`parted resizepart` menerima posisi akhir byte (`end_b`), bukan panjang ukuran, dan tidak memperkecil filesystem secara otomatis. Kesalahan urutan atau tebakan ukuran minimum (seperti hardcode block size `4096` atau menebak `20 MiB` saat `used_bytes` tidak terbaca) berisiko memotong data pelanggan.

## Keputusan
Batasi resize aman hanya untuk `ext2/3/4` dan `ntfs` dengan headroom `16 MiB` di atas data terpakai. Pada shrink: cek integritas (`e2fsck -f -p` / `ntfsresize --info`), ukur batas minimum dari `Estimated minimum size of the filesystem:` x `Block size` aktual `dumpe2fs -h`, perkecil FS dulu (`-4 MiB` guard), jalankan `resizepart <num> <end_b>B`, reload kernel, lalu fit ulang FS sambil memverifikasi exit code `0` di setiap tahap. Jika `used_bytes is None`, `get_resize_bounds` menonaktifkan shrink (hanya ekspansi diizinkan).

## Alternatif yang Ditolak
- **Mengizinkan resize `FAT32`/`exFAT` atau fallback shrink ke 20 MiB saat probe gagal**: berisiko tinggi menimbulkan korupsi data pada media unmounted atau NTFS dirty.

## Konsekuensi
- **Lebih mudah**: integritas data shrink dan grow terbukti utuh (verifikasi SHA-256 + `e2fsck -fn`) pada uji loopback nyata.
- **Perlu diawasi**: partisi `FAT32`/`exFAT` sengaja dikunci dari tombol `Resize` (operator diarahkan backup lalu format ulang bila perlu ubah ukuran).

## Syarat Tinjau Ulang
Buka kembali jika dukungan shrink/grow aman untuk `FAT32` (via `libparted-fs-resize`) dibutuhkan secara rutin di meja servis.
