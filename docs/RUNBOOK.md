# RUNBOOK: MegaParted v0.5.0

## Pagar Merah Insiden (Baca Dulu Sebelum Tindakan)
1. **DILARANG** memutus daya, mencabut USB, atau menghentikan paksa proses `sfdisk --move-data`, `resize2fs`, `ntfsresize`, `sgdisk`, atau `parted` saat fase tulis `Apply`.
2. **DILARANG** mengarahkan target `Clone Disk` / `Clone Partition` ke disk yang berisi data aktif (data target ditimpa penuh). Disk sistem OS aktif dikunci total dari seluruh target tulis.
3. Sebelum mengubah akun Windows lewat `chntpw`, aplikasi otomatis membuat backup `SAM.bak_YYYYMMDD_HHMMSS` dan `SYSTEM.bak_*` di `Windows/System32/config/`; simpan cadangan tersebut hingga Windows berhasil login normal.
4. Setelah selesai menyelamatkan data dari partisi BitLocker, wajib klik **"Lock & Unmount"** sebelum mencabut drive agar layer `dislocker-file` dan mount NTFS tertutup bersih.

## Menjalankan & Verifikasi Sehat
- Peluncuran desktop normal:
  ```bash
  ./launch.sh
  ```
- Verifikasi gerbang kualitas cepat (unit + UI smoke + R3 + `<300L` + OPSEC):
  ```bash
  xvfb-run -a ./scripts/check.sh
  ```
- Verifikasi penuh termasuk uji kernel loopback nyata (Resize/Move/Split/Merge/Convert/BTRFS/Swap + Disk Clone `ddrescue` + Smart PartClone `partclone` + Partition Recovery `testdisk` + `efibootmgr`):
  ```bash
  xvfb-run -a ./scripts/check.sh --e2e
  ```

## Pemulihan Masalah Umum
- **Tombol `Clone`, `Recover`, atau `Win Tools` nonaktif**: periksa tooltip tombol; pasang paket opsional yang kurang (`sudo apt-get install gddrescue partclone testdisk chntpw dislocker efibootmgr`).
- **`ERR_PRIVILEGE_REQUIRED`**: klik tombol **"Relaunch as Root (pkexec)"** pada banner merah atau aktifkan aturan `sudoers` `NOPASSWD`.
- **Sisa mount BitLocker `/tmp/mp_bl_*` atau loopback jika proses dimatikan paksa**:
  ```bash
  mount | grep mp_bl_ ; losetup -a | grep -E "megaparted|mp_v04"
  ```
  Lepas mount NTFS (`_mnt_`) lebih dulu, baru layer raw (`_raw_`), lalu hapus direktori `/tmp/mp_bl_*`.

## Rollback Cepat
- Kembali ke rilis `v0.4.0`: `git checkout v0.4.0`
- Kembali ke rilis Milestone 1 (`v0.3.0`): `git checkout v0.3.0`
- Kembali ke rilis single-drive (`v0.2.1`): `git checkout v0.2.1`
- Kembali ke arsip monolit awal: `git checkout v0.1.0-legacy`

## Known Limits
- Sesi Wayland murni belum diuji fisik pada mesin target X11 (jalur deteksi socket `wayland-0` tersedia di `launch.sh` dan `megaparted/__main__.py`).
- Reset password Windows (`chntpw`) hanya bekerja untuk akun lokal Windows (bukan akun Microsoft online / PIN Windows Hello cloud) dan dikunci pada disk sistem OS Linux aktif.
- `BitLocker Unlock` memerlukan Recovery Key 48-digit atau password user valid yang diberikan pemilik perangkat.
