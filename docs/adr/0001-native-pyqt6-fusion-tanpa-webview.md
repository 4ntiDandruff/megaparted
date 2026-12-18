# ADR 0001 - Gunakan PyQt6 Native (Qt6 Fusion) 100% Borderless OLED Tanpa Webview

- **Status**: Superseded by ADR 0006 (palet & tata letak multi-disk)
- **Tanggal**: 2026-12-18
- **Bukti**: `megaparted/__main__.py`, `megaparted/ui/theme.py`, `megaparted/ui/icons.py`, commit `7232ce1`, `50b46f4`, `d9a746f`

## Konteks
MegaParted berjalan di workstation desktop Linux 4-core (KDE Plasma 6 / Qt6) dan seluruh implementasi serta pemeliharaan didelegasikan ke AI agent harness. Aplikasi harus ringan, instan dijalankan, bebas glitch compositing webview, dan mematuhi standar visual 100% borderless solid matte OLED.

## Keputusan
Bangun antarmuka dengan Python 3.10+ dan `PyQt6` native berbasis style `QApplication.setStyle("Fusion")`, QSS 100% borderless OLED, ikon solid inline SVG 24x24 yang dirender in-memory ke `QPixmap` (termasuk chevron dropdown/spinbox tanpa berkas temp `/tmp`), dan batas `<300` baris per berkas sumber.

## Alternatif yang Ditolak
- **Tauri v2 (Rust + WebKitGTK)**: menghasilkan biner tunggal, tetapi membebani RAM WebKit (~140-200 MB), memperlambat siklus kompilasi Cargo di CPU 4-core, dan rawan anomali compositing WebKitGTK pada Linux X11/Wayland.
- **Electron / QtWebEngine / Web lokal HTTP**: melanggar prinsip Zero-Bloat karena membuka proses browser dan port lokal untuk utilitas disk.

## Konsekuensi
- **Lebih mudah**: startup `<0.5s`, nol proses kompilasi, traceback Python langsung menunjuk berkas dan baris, dan pengujian GUI headless berjalan cepat via `xvfb-run` + `QWidget.grab()`.
- **Perlu diawasi**: bergantung pada paket OS `python3-pyqt6`; `VmRSS` baseline di Python 3.14 + Qt 6.10.2 berada di kisaran `~73 MB`.

## Syarat Tinjau Ulang
Buka kembali jika MegaParted perlu didistribusikan sebagai biner statis lintas distro Linux tanpa prasyarat `python3-pyqt6`.
