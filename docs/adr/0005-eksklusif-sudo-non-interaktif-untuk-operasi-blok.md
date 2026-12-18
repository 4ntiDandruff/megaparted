# ADR 0005 - Default `sudo -n` Non-Interaktif dengan Fallback Relaunch `pkexec`

- **Status**: Accepted
- **Tanggal**: 2026-12-18
- **Bukti**: `megaparted/core/safety.py` (`is_root`, `priv_prefix`, `check_sudo_ready`, `build_pkexec_relaunch_argv`), `megaparted/ui/top_toolbar.py`, `megaparted/ui/main_window.py`

## Konteks
Operasi partisi Linux memerlukan hak akses root, sementara workstation meja servis utama memakai `sudoers` `NOPASSWD` agar nol popup (*Zero-Friction*). Namun saat MegaParted dijalankan di mesin Linux lain atau Live USB tanpa `NOPASSWD`, menolak seluruh operasi tanpa jalur pemulihan menghambat penggunaan lapangan.

## Keputusan
Gunakan urutan resolusi hak akses bertingkat:
1. Jika proses sudah berjalan sebagai root (`os.geteuid() == 0`), jalankan utilitas blok langsung tanpa prefiks `sudo`.
2. Jika bukan root, gunakan `sudo -n` non-interaktif dengan pra-cek `check_sudo_ready()` agar workstation `NOPASSWD` berjalan tanpa popup.
3. Jika `sudo -n` gagal (`ERR_PRIVILEGE_REQUIRED`), tampilkan banner peringatan inline berisi tombol `"Relaunch as Root (pkexec)"` yang membuka ulang `python3 -m megaparted` lewat `pkexec env ...` sekali saja sambil meneruskan variabel display X11/Wayland.

## Konsekuensi
- **Lebih mudah**: nol popup di workstation meja servis utama, sekaligus langsung bisa dipakai di distro Linux umum atau Live USB tanpa konfigurasi manual `sudoers`.
- **Perlu diawasi**: jika `pkexec` tidak terpasang pada sistem minimal, tombol menampilkan pesan error inline tanpa crash.
