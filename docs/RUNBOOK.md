# RUNBOOK: MegaParted v0.2.0

## Pagar Merah Insiden (Baca Sebelum Bertindak)
1. **DILARANG** menjalankan `parted`, `wipefs`, `mkfs.*`, atau `dd` manual ke disk OS aktif - cek dulu pohon mountpoint dengan `lsblk -o NAME,MOUNTPOINTS,PKNAME`.
2. **DILARANG** menjalankan `./launch.sh` sebagai `root` penuh atau melonggarkan `guard_not_system_device` (berisiko merusak izin sesi desktop/Qt dan mematikan proteksi disk OS).
3. **DILARANG** mencabut media USB secara paksa saat `ProgressDialog` sedang menjalankan `mkfs`, `resize2fs`, `ntfsresize`, atau `dd`.

## Cara Menjalankan & Integrasi Desktop
- **Direktori kerja**: root repositori `megaparted/`.
- **Entrypoint utama**: `./launch.sh` (atau `python3 -m megaparted`).
- **Deteksi Display**: `launch.sh` otomatis mengatur `QT_QPA_PLATFORM="wayland;xcb"` bila `WAYLAND_DISPLAY` aktif, atau `"xcb"` pada sesi X11 murni (menghormati override `QT_QPA_PLATFORM` dari environment).
- **Launcher Desktop**: berkas `~/.local/share/applications/megaparted.desktop` memanggil `./launch.sh` secara langsung.

## Update & Rollback Cepat
- **Update aman**:
  ```bash
  git pull --ff-only && xvfb-run -a ./scripts/check.sh
  ```
- **Rollback Cepat ke rilis legacy v0.1.0**:
  ```bash
  git checkout v0.1.0-legacy
  python3 -c "import disk_engine; print('Legacy OK | Disks:', len(disk_engine.scan_all_disks()))"
  ```
- **Kembali ke `main` pasca-investigasi**:
  ```bash
  git checkout main && xvfb-run -a ./scripts/check.sh
  ```

## Cek Sehat & Lokasi Log
- **Cek sehat read-only backend** (normal: mencetak jumlah disk fisik & `exit 0`):
  ```bash
  python3 -c "from megaparted.core.scanner import scan_all_disks; d = scan_all_disks(); print('OK disks:', len(d))"
  ```
- **Cek prasyarat hak akses non-interaktif** (normal: `exit 0`):
  ```bash
  sudo -n true
  ```
- **Gerbang kualitas penuh (lint, compile, `<300L`, R3 UI, OPSEC, pytest)**:
  ```bash
  xvfb-run -a ./scripts/check.sh
  xvfb-run -a ./scripts/check.sh --e2e
  ```
- **Lokasi log**: MegaParted adalah aplikasi desktop non-daemon (tanpa file log persisten). Log eksekusi operasi tampil real-time di `ProgressDialog`; output Qt/stderr dapat dipantau langsung dengan menjalankan `./launch.sh` dari terminal.

## Gejala Umum & Penanganan
- **Banner `[ERR_PRIVILEGE_REQUIRED]` saat membuka aplikasi** -> Cek akar: `sudo -n true` gagal karena sudoers `NOPASSWD` belum aktif -> Pemulihan: cek `sudo -l` dan pastikan aturan `NOPASSWD` aktif bagi operator sebelum menjalankan operasi tulis.
- **Eksekusi berhenti dengan `[ERR_DEVICE_BUSY]`** -> Cek akar: file manager atau terminal masih membuka mountpoint target -> Pemulihan: jalankan `lsblk -rn -o PATH,MOUNTPOINT /dev/<dev>` dan `fuser -vm <mountpoint>`, tutup proses pemakai, lalu jalankan ulang.
- **Bar partisi menampilkan `"Drive belum memiliki tabel partisi"`** -> Cek akar: `lsblk -dno PTTYPE /dev/<disk>` kosong (drive baru atau pasca raw-wipe) -> Pemulihan: klik `Wipe & Inisialisasi`, pilih `GPT` atau `MBR / DOS`, lalu terapkan sebelum membuat partisi.
- **Tombol `Resize` tidak bisa memperkecil (hanya ekspansi)** -> Cek akar: `used_bytes` tidak terbaca (mis. filesystem kotor/dirty) sehingga shrink diblokir demi keamanan data -> Pemulihan: cek integritas read-only (`sudo -n e2fsck -fn /dev/<part>` atau `sudo -n ntfsinfo -m /dev/<part>`), perbaiki FS bila perlu, lalu klik Refresh.
- **Sisa image atau loop device pasca pembatalan paksa `--e2e`** -> Cek akar: proses test dihentikan sebelum blok `finally` -> Pemulihan:
  ```bash
  losetup -a | grep megaparted
  sudo -n losetup -d /dev/loopN && rm -f /tmp/megaparted_e2e_*.img
  ```
- **Gagal membuka jendela saat dijalankan lewat SSH** -> Cek akar: sesi SSH tidak memiliki `DISPLAY`/`WAYLAND_DISPLAY` -> Pemulihan: jalankan di sesi desktop lokal, atau gunakan `xvfb-run -a ./scripts/check.sh` untuk verifikasi headless.

## Cek Integritas Filesystem Pasca-Insiden
MegaParted bersifat stateless (tanpa database lokal). Jika operasi terhenti akibat listrik padam atau kabel USB longgar, verifikasi integritas partisi target secara read-only sebelum digunakan kembali:
- **EXT2/3/4** (`exit 0` = bersih): `sudo -n e2fsck -fn /dev/<part>`
- **FAT32** (`exit 0` = bersih): `sudo -n fsck.vfat -n /dev/<part>`
- **exFAT** (`exit 0` = bersih): `sudo -n fsck.exfat -n /dev/<part>`
- **NTFS** (`exit 0` = struktur sehat): `sudo -n ntfsresize --info -n -f /dev/<part>`

## Batas Sadar (Known Limits)
- Memerlukan konfigurasi `sudo -n` (NOPASSWD); belum mendukung prompt autentikasi interaktif Polkit/`pkexec`.
- Tidak mendukung pergeseran awal partisi (`start_b`), manajemen LVM/RAID/LUKS, atau resize `FAT32`/`exFAT`.
- Maksimal 1 operasi pengubah geometri (`create`, `delete`, atau `resize`) per disk dalam satu antrean; perubahan geometri beruntun pada disk sama dilakukan per batch agar offset selalu segar dari kernel.
- Footprint `VmRSS` aktual di Python 3.14 + Qt 6.10.2 terukur `~73.3 MB` saat aktif (0% CPU saat idle).
