# ADR 0006 - Antarmuka 3 Zona Gaya AOMEI Light Mode Solid Matte 100% Borderless (Full English)

- **Status**: Superseded by ADR 0009 (shell Royal Blue 2 lapis, sidebar kanan & 9 kategori popover)
- **Tanggal**: 2026-12-18
- **Menggantikan**: ADR 0001 (bagian palet OLED Dark & tata letak single-drive; keputusan runtime PyQt6 native tanpa webview tetap berlaku)
- **Bukti**: `megaparted/ui/theme.py`, `megaparted/ui/top_toolbar.py`, `megaparted/ui/action_sidebar.py`, `megaparted/ui/volume_table.py`, `megaparted/ui/disk_map.py`, `megaparted/ui/partition_bar.py`, `megaparted/ui/context_menu.py`, `megaparted/ui/main_window.py`

## Konteks
Operator membutuhkan alur kerja visual multi-disk yang familier seperti AOMEI Partition Assistant (tabel volume seluruh disk di atas, peta disk bertumpuk di bawah, toolbar atas `Apply`/`Undo`/`Redo`/`Discard`/`Refresh`, sidebar aksi kontekstual + antrean tertunda di kiri, klik kanan menu konteks, serta label UI Full English) dengan tema terang klasik yang tetap 100% borderless solid matte.

## Keputusan
Terapkan antarmuka PyQt6 `Fusion` 3 zona Full English bergaya AOMEI menggunakan palet **Light Mode Solid Matte 100% Borderless**:
- Kanvas luar `#EAEEF3`, kartu/panel `#FFFFFF`, permukaan input/baris selang `#F2F5F9`, hover `#DFE7F2`, seleksi `#D4E4FA`, aksen utama biru solid `#0B5ED7` (kontras putih `6.0:1`), teks utama `#0F172A`, tanpa `border`, `outline`, `box-shadow`, `backdrop-filter`, atau efek kaca `rgba()`.
- Blok partisi pada `AomeiPartitionBar` menggunakan garis warna atas 6px solid matte per tipe filesystem (`EXT` biru, `NTFS` teal, `FAT32` amber, `exFAT` oranye, `BTRFS` biru langit, `swap` ungu, `OS Disk` merah, `Pending` kuning-amber) dan bar pemakaian ruang di sisi bawah.
- Seluruh berkas UI dijaga `<300` baris dengan ikon solid inline SVG 24x24 yang dirender in-memory.

## Konsekuensi
- **Lebih mudah**: semua disk fisik terlihat bersamaan tanpa pindah tab, interaksi klik kiri & klik kanan sinkron antara tabel volume, peta disk, dan sidebar kontekstual.
- **Perlu diawasi**: pembersihan widget dinamis di layout Qt wajib memakai `hide() + setParent(None) + deleteLater()` untuk mencegah tumpang tindih render dalam satu tick event loop.
