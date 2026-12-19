# ADR 0010 - Suite Tool Native Linux v1.0 Cancellable, Safety Hardening & Packaging `.deb` Zero-Bloat

- **Status**: Accepted
- **Tanggal**: 2026-12-19
- **Bukti**: `megaparted/core/ops_speed.py`, `megaparted/core/ops_wipe.py`, `megaparted/core/ops_freeup.py`, `megaparted/core/ops_backup.py`, `megaparted/core/ops_boot_repair.py`, `megaparted/core/ops_vhd.py`, `megaparted/core/ops_users.py`, `megaparted/core/ops_advanced_extra.py`, `scripts/build_deb.sh`, commit `47a7876`, `d4c69e9`, `b913ae7`, `bb3a733`, `ba96574`, `9b410ce`, `fa1f7ba`

## Konteks
Untuk menyamai cakupan operasional AOMEI v11.0 di meja servis Linux (Speed Test, 4-Method Wipe, Shred Files, SSD Secure Erase, Free up suite, Backup/Restore terkompresi, Data Recovery, Boot Repair, Virtual Disk, Bootable USB, Users & HW Readiness) sekaligus memasang aplikasi secara permanen di workstation tanpa menjalankan dari folder git, diperlukan kontrak keselamatan ketat terhadap cancel mid-run, swap berkas, restore format image, dan packaging ringan.

## Keputusan
1. **Eksekusi Subprocess Cancellable & Deteksi Biner `/usr/sbin`**: seluruh proses destruktif/panjang (`wipe_block_device`, `write_iso_to_usb`, `backup_device_image`, `restore_device_image`, `PhotoRec`) wajib memakai `Popen` + polling `cancel_ev` + pembuangan stderr ke `TemporaryFile` (nol deadlock 64 KB) serta `find_tool()` (`PATH` + `/usr/sbin:/sbin`).
2. **Fail-Closed Backup Restore & Swap Folder Atomik**: `restore_device_image` mendeteksi header magic `partclone-image` pada stream `.zst` untuk memakai `partclone.restore` secara wajib (menolak fallback `dd` mentah agar tidak merusak filesystem); `move_folder_with_symlink` memakai rename backup temporer sebelum membuat symlink dan otomatis memulihkan sumber jika symlink ditolak filesystem.
3. **Alokasi Multi-NBD Dinamis & Pagar Path Kritis**: `ops_vhd.py` memindai `/sys/block/nbd0..15/pid` untuk memilih slot kosong dan mendaftar seluruh loop + NBD aktif; `shred_paths`, `clean_pc_junk`, dan `mount_or_unmount_part` memblokir seluruh root & prefix OS kritis (`CRITICAL_SYSTEM_PREFIXES`).
4. **Packaging `.deb` Zero-Bloat (`scripts/build_deb.sh`)**: bangun paket `Architecture: all` langsung lewat `dpkg-deb --build` ke `/tmp` tanpa `dh-python`, `setuptools`, `pip`, atau bundle Python eksternal (`~136 KB`).

## Alternatif yang Ditolak
- **Restore `.img.zst` selalu via `dd`**: terbukti merusak filesystem target saat arsip berasal dari `partclone.<fs>`.
- **`shutil.rmtree(src)` sebelum `symlink_to` pada `App/Folder Mover`**: berisiko menghilangkan data sumber jika filesystem sumber (mis. FAT32/NTFS) menolak symlink.
- **Bundling PyInstaller / Nuitka / AppImage untuk workstation Debian/Ubuntu**: menambah ukuran puluhan MB dan memperlambat rilis ulang dibanding paket `.deb` native `136 KB` berbasis `python3-pyqt6` sistem.

## Konsekuensi
- **Lebih mudah**: instalasi sistem 1 baris (`apt-get install --reinstall`), seluruh pembatalan mid-run bersih tanpa proses `dd`/`shred`/`photorec` yatim, dan risiko kehilangan data saat error I/O ditekan secara struktural.
- **Perlu diawasi**: paket `.deb` menargetkan ekosistem Debian/Ubuntu/Kubuntu; distro non-Debian tetap memakai peluncur sumber `./launch.sh`.

## Syarat Tinjau Ulang
Buka kembali jika distribusi lintas keluarga distro (Arch/Fedora) memerlukan format paket tambahan selain `.deb`.
