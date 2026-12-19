# RUNBOOK: MegaParted v1.0.0

## Pagar Merah Insiden (Baca Dulu Sebelum Tindakan)
1. **DILARANG** memutus daya, mencabut USB, atau membunuh paksa proses `sfdisk --move-data`, `resize2fs`, `ntfsresize`, `sgdisk`, `parted`, atau `partclone.restore` saat fase tulis aktif.
2. **DILARANG** mengarahkan target `Clone`, `Restore Image`, `Wipe`, `SSD Secure Erase`, atau `Make Bootable Media` ke disk berisi data aktif (data target tertimpa permanen). Disk sistem OS aktif dikunci total di lapisan core dan UI.
3. Sebelum reset akun Windows lewat `chntpw`, biarkan backup atomik `SAM.bak_YYYYMMDD_HHMMSS` dan `SYSTEM.bak_*` di `Windows/System32/config/` hingga Windows berhasil login normal.
4. Setelah selesai memakai sesi `BitLocker Unlock`, wajib klik **"Lock & Unmount"** sebelum mencabut drive agar mount NTFS dan layer `dislocker-file` lepas bersih.

## Proses Aktif, Build & Cara Menjalankan
- **Aplikasi Desktop Terpasang (Paket `.deb`)**:
  - Biner sistem: `/usr/bin/megaparted` (`megaparted`), paket Python: `/usr/lib/python3/dist-packages/megaparted/`.
  - Jalankan langsung: `megaparted` (atau dari repo sumber: `./launch.sh`).
- **Build & Pasang Ulang Paket `.deb` (Zero-Bloat via `/tmp`)**:
  ```bash
  ./scripts/build_deb.sh /tmp
  sudo apt-get install -y --reinstall /tmp/megaparted_1.0.0_all.deb
  rm -f /tmp/megaparted_1.0.0_all.deb
  ```

## Cek Sehat & Lokasi Log
- **Cek Integritas & Runtime Paket Terpasang**:
  ```bash
  dpkg -V megaparted && python3 -c "import megaparted; from megaparted.core.scanner import scan_all_disks; print(f'OK v{megaparted.__version__} disks={len(scan_all_disks())}')"
  ```
  Keluaran normal: `OK v1.0.0 disks=<N>` dengan `exit 0` (nol berkas paket hilang/berubah).
- **Gerbang Kualitas Cepat (Lint, `<300L`, R3 UI, OPSEC, 135 Tes Unit/UI)**:
  ```bash
  xvfb-run -a ./scripts/check.sh
  ```
- **Gerbang Kualitas Penuh (Termasuk 6 Uji Kernel Loopback E2E SHA-256)**:
  ```bash
  xvfb-run -a ./scripts/check.sh --e2e
  ```
- **Cek Residu Virtual Disk (Harus Kosong Pasca-Sesi)**:
  ```bash
  losetup -a ; ls /sys/block/nbd*/pid 2>/dev/null || true
  ```
- **Log Sesi**: tidak menulis berkas log persisten (stateless); gunakan menu hamburger -> **Copy Logs** untuk menyalin ringkasan topologi & antrean ke clipboard, atau jalankan `megaparted` dari terminal untuk melihat stderr langsung.

## Gejala Umum & Penanganan
- **Tombol fitur (`Clone`, `Recover`, `Win Tools`, `SSD Secure Erase`, `Virtual Disk`) nonaktif** -> Cek tooltip tombol (`tool_caps.py`) -> Pasang paket opsional yang kurang:
  ```bash
  sudo apt-get install -y gddrescue partclone testdisk chntpw dislocker efibootmgr hdparm nvme-cli qemu-utils zstd
  ```
- **Muncul `ERR_PRIVILEGE_REQUIRED`** -> `sudo -n` belum diizinkan -> Klik tombol **"Relaunch as Root (pkexec)"** di banner merah atau konfigurasikan aturan `sudoers` `NOPASSWD`.
- **Restore `.img.zst` gagal dengan pesan `partclone.restore is required`** -> Arsip dibuat oleh `partclone.<fs>`, aplikasi sengaja menolak fallback `dd` mentah -> Pasang paket `partclone` lalu ulangi Restore.
- **Sisa mount BitLocker `/tmp/mp_bl_*`, loopback, atau `/dev/nbd*` pasca-crash** -> Cek mount/device aktif lalu lepas berurutan (NTFS dulu, baru raw `dislocker` / NBD / loop):
  ```bash
  mount | grep mp_bl_ ; losetup -a ; ls /sys/block/nbd*/pid 2>/dev/null || true
  sudo qemu-nbd --disconnect /dev/nbd0   # bila ada nbd aktif
  sudo losetup -d /dev/loop0             # bila ada loop uji tersisa
  ```
- **`SSD Secure Erase` melapor `Drive is FROZEN`** -> BIOS mengunci perintah ATA Security saat boot -> Lakukan suspend/sleep lalu wake ulang workstation agar status freeze lepas, lalu probe ulang.

## Backup, Pemulihan & Cek Integritas Data
- MegaParted **stateless** (tanpa database lokal).
- **Backup & Restore Partisi/Disk**: gunakan tab `Backup` (menghasilkan arsip `.img.zst` via `partclone`/`dd` + `zstd`).
- **Cek Integritas Arsip Backup (menjamin `exit 0/1`)**:
  ```bash
  zstd -t /path/ke/backup.img.zst
  ```
- **Backup & Restore UEFI Boot Order**: gunakan tombol Backup/Restore JSON pada tab `UEFI Boot Manager`.

## Rollback Cepat
- **Copot paket `.deb` bila pembaruan bermasalah**:
  ```bash
  sudo apt-get remove -y megaparted
  ```
- **Kembali ke tag rilis stabil sebelumnya di repo Git**:
  - Rilis sebelum overhaul v1.0.0: `git checkout v0.5.0` (atau `v0.4.0`, `v0.3.0`, `v0.2.1`, `v0.1.0-legacy`)
  - Kembali ke rilis produksi `v1.0.0`: `git checkout main` (atau `git checkout v1.0.0`)
- **Verifikasi Pasca-Rollback**:
  ```bash
  xvfb-run -a ./scripts/check.sh
  ```

## Batas Sadar (Known Limits)
- Sesi Wayland murni belum diuji fisik pada host X11 saat ini (deteksi otomatis `wayland-0` tersedia di `launch.sh` dan `megaparted/__main__.py`).
- `Windows Password Reset` (`chntpw`) hanya mendukung akun lokal Windows (bukan akun Microsoft online / Windows Hello cloud).
- `BitLocker Unlock` memerlukan Recovery Key 48-digit atau password valid dari pemilik perangkat.
- Tidak ada konverter in-place `NTFS <-> FAT32` di Linux; gunakan Backup lalu Format Partition.
- Volume LVM/MDADM (`Dynamic Disk`) hanya dibaca secara read-only; operasi partisi ditujukan untuk disk Basic GPT/MBR.
- `App/Folder Mover` memerlukan filesystem asal yang mendukung symbolic link (otomatis rollback utuh bila ditolak FAT32/NTFS).
