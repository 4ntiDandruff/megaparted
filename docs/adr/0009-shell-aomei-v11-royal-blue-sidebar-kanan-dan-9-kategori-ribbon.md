# ADR 0009 - Shell AOMEI v10.10-v11.0 Royal Blue 2 Lapis, Sidebar Kontekstual Kanan & 9 Kategori Popover

- **Status**: Accepted
- **Tanggal**: 2026-12-19
- **Menggantikan**: ADR 0006
- **Bukti**: `megaparted/ui/palette.py`, `megaparted/ui/theme.py`, `megaparted/ui/top_toolbar.py`, `megaparted/ui/ribbon_menus.py`, `megaparted/ui/action_sidebar.py`, `megaparted/ui/pie_chart.py`, `megaparted/ui/inspector_panel.py`, `megaparted/ui/volume_table.py`, `megaparted/ui/disk_map.py`, `megaparted/ui/partition_bar.py`, `megaparted/core/temp_probe.py`, commit `b937dd6`, `51cf4d3`, `f17902a`, `49d0951`, `b260d5b`, `fa1f7ba`, `2fa0eb9`

## Konteks
Pada v0.5.0 (ADR 0006), sidebar kontekstual berada di kiri dan toolbar atas berupa deretan tombol datar sehingga ruang toolbar cepat penuh saat cakupan fitur meluas ke seluruh suite AOMEI v10.10-v11.0 (Backup, Wipe, Free up, Speed Test, Virtual Disk, Tools, Advanced 12-item). Operator meminta antarmuka sedekat mungkin dengan AOMEI Partition Assistant v10.10-v11.0 namun tetap 100% borderless solid matte tanpa blur/bayangan/webview.

## Keputusan
1. **Chrome Royal Blue 2 Lapis & 9 Kategori Popover**: gunakan header Royal Blue (`#2D54FF`) + pita aksi (`#2D66FF`), tombol `Apply` gelap (`#1530A5`) dengan badge oranye (`#FF8E47`), serta 9 tab dropdown popover (`Clone`, `Convert`, `Free up`, `Recover`, `Wipe`, `Test`, `Tools`, `Virtual Disk`, `Backup`) dan menu hamburger (`Settings`, `Copy Logs`, `About`).
2. **Tata Letak 3 Zona Terbalik (Sidebar Kanan)**: pindahkan `ActionSidebar` ke sisi kanan lengkap dengan `UsagePieWidget`, tombol `Properties` yang beralih ke `InlineInspectorPanel` (spesifikasi + kartu S.M.A.R.T. inline + clipboard), submenu `Advanced >` 12 item, dan `Pending Operations`.
3. **Volume Table 7 Kolom & Disk Map Ber-Sensor Suhu**: tampilkan 7 kolom AOMEI dengan toggle visibilitas kolom, bar pemakaian 3 status (`#93A5C1` normal, `#2568FF` terpilih, `#F63F42` kritis >=90%), dan pil suhu disk non-blocking (`hwmon` sysfs + fallback `smartctl`, mendukung unit `°C`/`°F`).
4. **Staging Multi-Op Atomik**: tambahkan `Quick Partition` (1-9 partisi + shortcut angka), `1-Click Adjust Space`, dan `StagingController.enqueue_many()` agar batch multi-operasi tervalidasi atomik dan dapat di-Undo dalam 1 langkah.

## Alternatif yang Ditolak
- **Mempertahankan toolbar tombol datar + sidebar kiri (v0.5.0)**: meluap pada resolusi 1320px saat menambah >25 aksi baru dan tidak seragam dengan ergonomi AOMEI v10.10-v11.0.
- **Meniru border tipis dan drop-shadow persis Windows**: ditolak karena melanggar standar R3 100% borderless solid matte (`scripts/check.sh` memblokir `border`, `outline`, `box-shadow`, dan `backdrop-filter`).

## Konsekuensi
- **Lebih mudah**: seluruh 57 aksi terorganisir rapi di 9 kategori + sidebar kanan tanpa kepadatan visual, inspeksi spesifikasi/suhu berlangsung inline tanpa popup berulang, dan seluruh 7 signal legacy v0.4 dapat dipensiunkan (`2fa0eb9`).
- **Perlu diawasi**: popover kategori wajib ditutup otomatis saat seleksi berganti atau scan dimulai agar tidak tertinggal mengambang di atas dialog modal.

## Syarat Tinjau Ulang
Buka kembali jika MegaParted membutuhkan tema gelap OLED tambahan atau dukungan layar kompak di bawah `1040x640`.
