# Changelog

Semua perubahan penting pada proyek ini dicatat dalam berkas ini.
Format berbasis [Keep a Changelog](https://keepachangelog.com/en/1.0.0/) dan mematuhi [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-11-30

### Added
- Inisialisasi awal arsitektur desktop native Linux MegaParted v0.1.0 berbasis PyQt6 murni tanpa runtime browser/webview.
- Desain antarmuka 2D Flat Matte mengadaptasi Hälsa Design System dengan konsolidasi kartu tunggal anti-tumpuk, tombol aksi taktil kontras tinggi, dan diagram visual proporsional.
- Backend `disk_engine.py` untuk deteksi drive fisik murni (`lsblk -d`) terpisah dari partisi anak.
- Dukungan operasi partisi Linux:
  - Pembuatan partisi baru (`parted mkpart` terintegrasi format otomatis).
  - Penghapusan partisi terpilih (`parted rm`).
  - Format ulang volume (dukungan sistem berkas EXT4, FAT32, dan NTFS).
  - Pengubahan label volume (`e2label`, `fatlabel`, `ntfslabel`) dengan validasi panjang karakter ketat.
  - Inisialisasi partition table baru (GPT dan MBR/DOS via `wipefs` & `parted mklabel`).
- Launcher mandiri `launch.sh` dengan auto-detection environment Wayland dan X11 fallback.

### Security
- Sekring proteksi `is_system_device` untuk memblokir operasi manipulasi partisi pada drive sistem operasi aktif (`/`, `/boot`, `/boot/efi`).
- Sanitasi input nama perangkat dan sanitasi string karakter label sistem berkas untuk mencegah injeksi argumen CLI.
- Sinkronisasi otomatis kernel partition table pasca modifikasi via `partprobe` dan `udevadm settle`.
