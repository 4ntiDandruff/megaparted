# ADR 0005 - Gunakan `sudo -n` Non-Interaktif dengan Pra-Cek Tanpa Fallback Polkit

- **Status**: Proposed
- **Tanggal**: 2026-12-18
- **Bukti**: `megaparted/core/safety.py` (`check_sudo_ready`), `megaparted/workers/task_worker.py`, commit `03e99e2`, `5f497f1`

## Konteks
Operasi partisi Linux memerlukan hak akses root, sementara aplikasi desktop GUI tidak memiliki TTY interaktif untuk prompt password `sudo`. Pemanggilan `sudo` tanpa `-n` akan menggantung proses background tanpa batas waktu.

## Keputusan
Gunakan `sudo -n` pada seluruh perintah privileg disertai pra-cek `check_sudo_ready()` (`sudo -n true`) yang mengembalikan `ERR_PRIVILEGE_REQUIRED` dan menampilkan banner panduan pada antarmuka jika sudoers `NOPASSWD` belum aktif.

## Alternatif yang Ditolak
- **Tidak tercatat di repo (lihat daftar pertanyaan operator)**: belum ada keputusan final apakah MegaParted perlu mendukung workstation tanpa `NOPASSWD` melalui dialog autentikasi `pkexec`/Polkit.

## Konsekuensi
- **Lebih mudah**: nol popup password berulang (*Zero-Friction*) di workstation meja servis yang sudah mengatur `NOPASSWD`, dan aman dari hang proses.
- **Perlu diawasi**: jika dipakai di mesin Linux lain tanpa konfigurasi `NOPASSWD`, seluruh operasi tulis dan probe unmounted akan ditolak `ERR_PRIVILEGE_REQUIRED`.

## Syarat Tinjau Ulang
Buka kembali jika MegaParted akan dipakai di workstation teknisi lain atau dirilis ke pengguna publik Linux umum yang tidak memakai `NOPASSWD`.
