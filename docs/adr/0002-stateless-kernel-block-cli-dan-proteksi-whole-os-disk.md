# ADR 0002 - Arsitektur Stateless Berbasis CLI Kernel Block dengan Proteksi Whole-OS-Disk

- **Status**: Accepted
- **Tanggal**: 2026-12-18
- **Bukti**: `megaparted/core/safety.py`, `megaparted/core/scanner.py`, `megaparted/core/ops_partition.py`, commit `81609a7`, `03e99e2`

## Konteks
Media servis (flashdisk, SSD, HDD) sering dicabut-colok saat aplikasi aktif. Kesalahan mengidentifikasi partisi atau unmount parsial pada disk OS aktif dapat merusak sistem kerja secara fatal.

## Keputusan
Pertahankan desain 100% stateless tanpa database lokal: seluruh topologi disk dibaca langsung dari kernel (`lsblk -J -b`, `parted -m unit B print free`) dengan `subprocess.run(argv, shell=False)`. Semua mutasi wajib lolos `validate_dev_name` (`\A[a-zA-Z0-9_-]+\Z`), `guard_not_system_device` (melacak `PKNAME` sampai disk fisik induk terhadap `/`, `/boot`, `/boot/efi`, `[SWAP]`), dan `unmount_device` rekursif terdalam lebih dulu.

## Alternatif yang Ditolak
- **Menyimpan cache state disk di SQLite**: menambah ketergantungan state yang mudah basi terhadap hot-plug perangkat keras.
- **Proteksi hanya pada partisi bermountpoint sistem**: gagal melindungi disk OS jika operator menghapus partisi tetangga atau menjalankan `wipe` pada disk induk.

## Konsekuensi
- **Lebih mudah**: nol migrasi skema DB, nol risiko state stale, dan seluruh perintah CLI dapat diuji end-to-end pada loopback `/tmp/*.img` via `losetup`.
- **Perlu diawasi**: bergantung pada konsistensi format output utilitas sistem (`util-linux`, `parted`, `e2fsprogs`, `ntfs-3g`, `dosfstools`, `exfatprogs`).

## Syarat Tinjau Ulang
Buka kembali jika utilitas sistem menaikkan versi mayor dengan perubahan format keluaran CLI atau jika audit log persisten antar-sesi diminta operator.
