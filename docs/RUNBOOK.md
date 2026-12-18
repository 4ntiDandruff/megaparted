# RUNBOOK: MegaParted v0.3.0

## Pagar Merah Insiden (Baca Dulu Sebelum Tindakan)
1. **DILARANG** memutus daya, mencabut USB, atau membunuh proses `sfdisk --move-data`, `resize2fs`, `ntfsresize`, `sgdisk`, atau `parted` di tengah fase tulis (`Apply`). Tombol `Cancel Remaining` dan penutupan jendela sengaja dikunci selama mutasi in-place berjalan.
2. **DILARANG** menjalankan uji loopback E2E atau perintah tulis langsung ke disk produksi (`/dev/nvme0n1`, `/dev/sda`, dll.). Seluruh pengujian otomatis wajib memakai citra sementara `/tmp/*.img` via `losetup`.
3. Jika sebuah langkah `Apply` gagal di tengah antrean, sisa antrean otomatis dibatalkan (`cancelled`) dan disk dipindai ulang. Periksa kode error `[ERR_*]` pada banner sebelum mengantrekan aksi baru.

## Menjalankan & Verifikasi Sehat
- Peluncuran desktop normal:
  ```bash
  ./launch.sh
  ```
- Verifikasi cepat mesin & gerbang kualitas penuh (unit + UI smoke + R3 + `<300L` + OPSEC):
  ```bash
  xvfb-run -a ./scripts/check.sh
  ```
- Verifikasi penuh termasuk uji kernel loopback nyata (Move SHA-256, Split, Merge, Convert MBR <-> GPT, Flags, BTRFS/swap, Surface Test):
  ```bash
  xvfb-run -a ./scripts/check.sh --e2e
  ```
- Verifikasi tanpa `sudoers NOPASSWD`: jalankan `./launch.sh` lalu klik tombol **"Relaunch as Root (pkexec)"** pada banner merah di bagian atas.

## Pemulihan Masalah Umum
- **`ERR_PRIVILEGE_REQUIRED`**: pastikan aturan `sudoers` `NOPASSWD` aktif untuk operator, atau klik tombol `Relaunch as Root (pkexec)` pada banner aplikasi.
- **`ERR_DEVICE_BUSY`**: tutup file manager/terminal yang masih mengakses folder mount partisi target, lalu klik `Refresh` dan ulangi.
- **`ERR_OUT_OF_BOUNDS` saat Convert GPT -> MBR**: MBR dibatasi maksimal 4 partisi primary dan batas akhir `< 2 TiB`. Hapus/gabung partisi berlebih sebelum konversi.
- **Sisa loopback atau mount `/tmp` bila uji dihentikan paksa**:
  ```bash
  losetup -a | grep megaparted
  ```
  Lepas dengan `sudo losetup -d /dev/loopX` lalu hapus `/tmp/megaparted_*.img`.

## Rollback Cepat
- Kembali ke rilis stabil sebelumnya (`v0.2.1`) tanpa kehilangan riwayat:
  ```bash
  git checkout v0.2.1
  ```
- Kembali ke rilis arsip monolit awal:
  ```bash
  git checkout v0.1.0-legacy
  ```

## Known Limits
- Sesi Wayland murni belum diuji langsung pada mesin target X11 (deteksi otomatis socket `wayland-0` tersedia di `launch.sh` dan `megaparted/__main__.py`).
- Resize aman dibatasi untuk `EXT2/3/4` dan `NTFS` (headroom 16 MiB); `FAT32`, `exFAT`, `BTRFS`, dan `linux-swap` hanya mendukung Create, Format, Label, Delete, Move, dan Check (sesuai dukungan tool kernel).
- `Merge Partitions` antara 2 partisi data membutuhkan ruang kosong cukup pada partisi target untuk menyalin data partisi donor sebelum menghapus donor dan memperluas batas partisi.
