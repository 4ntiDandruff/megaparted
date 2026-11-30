# MegaParted

MegaParted adalah pengelola partisi disk desktop native Linux berbasis PyQt6 dengan antarmuka 2D flat matte berorientasi meja servis perangkat keras. Aplikasi ini berjalan langsung tanpa ketergantungan webview, browser headless, maupun server HTTP lokal untuk efisiensi resource maksimum.

---

## Arsitektur Sistem

```text
[ Linux Kernel Block Subsystem ] (/dev/sd*, /dev/nvme*, /dev/mmcblk*)
              │
              ▼ (Utilitas Sistem: lsblk, parted, wipefs, mkfs, blkid, udevadm)
       [ disk_engine.py ]  ── Backend partisi native (Verifikasi & Proteksi OS)
              │
              ▼ (Event Driven / Qt Signals)
       [ main_qt.py ]      ── Antarmuka PyQt6 Native (Hälsa 2D Flat Matte)
              │
              ▼ (Wayland / X11 Compositor)
       [ Layar Tampilan Meja Kerja ]
```

MegaParted menerapkan prinsip Single Drive Focus: panel kiri memuat daftar drive fisik terdeteksi, sementara panel kanan menyajikan diagram partisi visual, tombol aksi taktil kontras tinggi, dan tabel rincian volume secara terpadu dalam satu kartu tunggal tanpa tumpuk-tumpuk jendela dialog berlebih.

---

## Pohon Direktori

```text
megaparted/
├── disk_engine.py   # Backend operasi disk & partisi native Linux
├── launch.sh        # Skrip peluncur desktop environment Wayland/X11
├── main_qt.py       # Antarmuka desktop PyQt6 (Hälsa 2D Flat Matte)
├── CHANGELOG.md     # Catatan rilis dan riwayat pembaruan versi
├── README.md        # Dokumentasi arsitektur dan panduan penggunaan
└── .gitignore       # Konfigurasi pengabaian artefak dan dependensi
```

---

## Prasyarat Lingkungan

- **Sistem Operasi**: Linux x86_64 dengan display server Wayland atau X11
- **Python**: Versi 3.10 atau lebih baru
- **Dependensi GUI**: `python3-pyqt6`
- **Utilitas Sistem Linux**:
  - `util-linux` (`lsblk`, `wipefs`, `partx`, `blkid`)
  - `parted` (`parted`)
  - `e2fsprogs` (`mkfs.ext4`, `e2label`)
  - `dosfstools` (`mkfs.fat`, `fatlabel`)
  - `ntfs-3g` (`mkfs.ntfs`, `ntfslabel`)
  - `udev` (`udevadm`)

---

## Panduan Instalasi & Eksekusi

1. Berikan hak akses eksekusi pada launcher:
   ```bash
   chmod +x launch.sh
   ```

2. Jalankan aplikasi:
   ```bash
   ./launch.sh
   ```

Aplikasi secara otomatis mendeteksi socket Wayland aktif (`wayland-0`) dan melakukan fallback ke X11 jika Wayland tidak tersedia.

---

## Smoke Test Terminal

Verifikasi integritas modul backend dan ketersediaan drive fisik melalui satu baris perintah:

```bash
python3 -c "import disk_engine; print(f'MegaParted v{disk_engine.__version__} Engine OK | Physical Disks: {len(disk_engine.scan_all_disks())}')"
```
