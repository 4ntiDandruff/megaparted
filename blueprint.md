# BLUEPRINT: MegaParted v1.0 (Zero-Bloat Partition Assistant)
**Status**: Spesifikasi Arsitektur Definitif & Master Plan Rekayasa Dari Nol  
**Target Proyek**: `/home/hizam/proyek/megaparted`  
**Arsitek & Operator**: Cak (Hizam Nahari) & Antigravity AI  

---

## 1. Executive Summary & Visi Produk
MegaParted adalah aplikasi manajemen partisi disk desktop modern, native, dan zero-bloat untuk Linux meja servis ruko. Mengadopsi ergonomi fungsional **AOMEI Partition Assistant** (interactive slider bar, operasi instan tanpa CLI, antrean operasi aman), dibangun di atas **Tauri v2 + Rust Backend** dengan frontend webview ringan.

### Masalah Utama yang Diselesaikan:
1. **Eliminasi Kerumitan CLI**: Format, wipe, create, resize partisi flashdisk/SSD cukup via klik mouse dan drag slider tanpa perintah terminal.
2. **Pengganti GParted/KDE Partition Manager**: Menghadirkan UI kontemporer, responsif, anti-kuno, tanpa dependensi GTK/Qt yang lambat.
3. **RAM & CPU Ringan**: Idle <40MB RAM, start instan <300ms, zero background polling daemon saat idle.

---

## 2. Klausul Anti-AI Slop & Precision Engineering UI

Sesuai aturan direktive operator meja servis R3 dan standar Anti-Slop:
1. **DIBUANG TOTAL (Banned AI Slop Tropes)**:
   - DILARANG efek neon glow, lighting pendar ungu-biru, atau background mesh gradient.
   - DILARANG badge kapsul/pil hiasan status (`Live`, `Engine`, `Zero-*`, rounded-full text-[10px] non-tombol).
   - DILARANG kartu mengambang dengan drop-shadow buram raksasa atau animasi lambat bouncing/floating.
   - DILARANG emoji di antarmuka (wajib inline SVG Lucide/Heroicons teknikal).
2. **STANDAR VISUAL TERKUNCI (Workbench Precision Tool)**:
   - **Palet Warna Datar (Matte Solid)**: Latar `#0F172A` / `#111827`, border 1px tegas `#1E293B`, tanpa blur berlebih.
   - **Warna Partisi Fungsional**: Flat solid berdasar filesystem: FAT32 (`#15803D`), NTFS (`#1D4ED8`), ext4 (`#6D28D9`), exFAT (`#B45309`), Unallocated (abu-abu gelap arsir diagonal tegas).
   - **Geometri Tegas**: Sudut terukur `rounded-md` / `rounded-lg`. Bentuk pil lonjong HANYA untuk tombol aksi.
   - **Tipografi Teknis**: Angka kapasitas, sektor, dan telemetri wajib `font-mono` tabular agar rata vertikal.
   - **Mikro-Interaksi Taktil**: Klik instan tanpa lag; tombol memberikan umpan balik mekanikal 1px press.

---

## 3. Rincian Fitur Lengkap (AOMEI Equivalent)

### A. Antarmuka Visual & Ergonomi Utama
- **Interactive Disk Bar Slider**:
  - Setiap disk fisik (Flashdisk, HDD, SSD, NVMe) ditampilkan sebagai bar horizontal besar.
  - Setiap partisi digambar proporsional sesuai kapasitas aslinya dengan garis pemisah 1px solid.
- **Drag-to-Resize Handle**:
  - Ujung setiap blok partisi memiliki handle tarik interaktif tegas (`<->`).
  - Klik dan geser (*drag*) mouse ke kanan/kiri untuk memperbesar (*extend*) atau memperkecil (*shrink*) partisi secara visual.
- **Pending Operations Queue (Antrean Eksekusi Aman)**:
  - Setiap perubahan (format, resize, hapus) ditampung di antrean operasi virtual.
  - Tombol **"Apply (X)"** di pojok kiri atas untuk mengeksekusi antrean berurutan dengan dialog progress bar live.
  - Tombol **"Discard / Undo"** untuk membatalkan antrean virtual sebelum ditulis ke disk fisik.
- **Sidebar Quick Wizards**:
  - Kolom kiri (280px) menampilkan info disk terpilih (Model, Serial, Kapasitas, MBR/GPT) dan grup tombol aksi cepat.
- **Context Menu Klik Kanan**:
  - Klik kanan pada blok partisi memunculkan menu instan: *Format, Resize/Move, Wipe, Delete, Change Label, Check File System*.

### B. Operasi Partisi Harian (Flashdisk & SSD Servis)
- **1-Click Quick Format**:
  - Mengubah flashdisk bootable (bekas ISO Ventoy, Ubuntu, Windows) kembali jadi flashdisk data normal dalam 1 klik.
  - Dukungan filesystem: FAT32, NTFS, exFAT, ext4, ext3, ext2, Btrfs.
  - Input Volume Label (contoh: `SANDISK`, `SERVIS-16GB`) dan cluster size otomatis.
- **Zero-Touch Auto-Unmount**:
  - Otomatis melakukan `umount` pada partisi yang sedang aktif/terkunci file manager sebelum eksekusi format/wipe.
- **Wipe Disk / Wipe Partition**:
  - Quick Wipe: Membersihkan tuntas signature tabel partisi (`wipefs -a`).
  - Zero-Fill Wipe: Menimpa seluruh sektor dengan byte nol (`dd if=/dev/zero`) untuk sanitasi data pelanggan.
- **Create & Delete Partition**:
  - Alokasi instan dari unallocated space (geser slider atau ketik MB/GB).
  - Hapus partisi lama menjadi unallocated space untuk digabung ke partisi lain.
- **Change Label / Volume Name**:
  - Mengubah nama label partisi langsung (`fatlabel`, `e2label`, `ntfslabel`) tanpa format ulang.

### C. Tool Meja Servis Hardware (Workbench Diagnostics)
- **4K Alignment Otomatis**:
  - Setiap pembuatan atau pergeseran partisi otomatis di-align pada batas 2048 sektor (1 MiB boundary) demi performa SSD & flashdisk USB 3.0/3.2.
- **Convert MBR ↔ GPT**:
  - Konversi skema partisi disk antara MBR (Legacy) dan GPT (UEFI) tanpa kehilangan data jika struktur mengizinkan.
- **Surface Test / Bad Sector Scan**:
  - Pengecekan kesehatan fisik blok storage via wrapper `badblocks -sv`.
  - Visual grid blok kotak-kotak (Hijau = Sehat, Merah = Rusak) dengan progress live sektor dan kecepatan baca.
- **Rebuild MBR / Partition Table Repair**:
  - Menulis ulang Master Boot Record atau GPT header yang korup pada flashdisk/HDD eksternal agar terbaca normal.
- **Hardware Telemetry**:
  - Deteksi tipe bus (USB, SATA, NVMe), SMART status health (Passed/Failed), serial number, dan firmware disk.

### D. Sistem Keamanan Fisik (Safety Guardrails)
- **Hardcoded OS Lock (Anti-Bencana Meja Servis)**:
  - Backend Rust secara mutlak mengunci disk yang menjalankan sistem aktif Kubuntu (`/`, `/boot`, `/boot/efi`, dan `swap`).
  - Tombol *Wipe Disk* dan *Delete System* dinonaktifkan permanen di level kode backend Rust.
- **Badge Tipe Drive (USB vs Internal)**:
  - Flashdisk atau HDD eksternal otomatis diberi tanda teks pembeda `[USB Storage]` yang jelas.
- **Separation of Privilege (Polkit Helper)**:
  - Antarmuka GUI berjalan di user biasa (*non-root*). Eksekusi privileged didelegasikan ke daemon internal (`megaparted-helper`) lewat Polkit (`pkexec`).

---

## 4. Spesifikasi Tata Letak UI & Wireframe (AOMEI Utility Anatomy)

```text
┌──────────────────────────────────────────────────────────────────────────────────────────────────┐
│ [✓ Apply (2)] [↺ Discard]  |  [Format] [Resize] [Create] [Delete] [Wipe] [Surface]  |  [↻ Rescan]│
├──────────────────────────┬───────────────────────────────────────────────────────────────────────┤
│ ▼ WIZARDS                │ Disks & Partitions List Table                                         │
│  • Format Flashdisk      │ ┌────────┬──────────┬───────────┬────────────┬───────────┬──────────────┐│
│  • Surface Test (Bad)    │ │ Device │ Label    │ FS Type   │ Capacity   │ Used      │ Status       ││
│  • Wipe Disk             │ ├────────┼──────────┼───────────┼────────────┼───────────┼──────────────┤│
│  • Convert to GPT/MBR    │ │ sdd    │ SanDisk  │ (Disk)    │ 28.7 GB    │ -         │ USB Storage  ││
│                          │ │ ├─sdd1 │ SANDISK  │ FAT32     │ 28.7 GB    │ 12.4 MB   │ Normal       │���
│ ▼ DISK OPERATIONS        │ └────────┴──────────┴───────────┴────────────┴───────────┴──────────────┘│
│  • Rebuild MBR           │                                                                       │
│  • Surface Test          │ Visual Graphical Disk View (Clean Solid Bars, Zero Slop)              │
│  • Wipe Hard Drive       │ ┌───────────────────────────────────────────────────────────────────┐ │
│  • Disk Properties       │ │ Disk 1 [USB] - SanDisk 3.2Gen1 (28.7 GB, MBR)                     │ │
│                          │ │ ┌──────────────────────────────────────────────┬────────────────┐ │ │
│ ▼ PARTITION OPERATIONS   │ │ │ [*] sdd1: SANDISK (FAT32)                    │ Unallocated    │ │ │
│  • Resize / Move         │ │ │ 25.0 GB [============== Free 99% ============]│ 3.7 GB [░░░░░] │ │ │
│  • Format Partition      │ │ ���──────────────────────────────────────────────┴────────────────┘◄┼─┤ Drag Handle
│  • Delete Partition      │ └───────────────────────────────────────────────────────────────────┘ │
│  • Change Label          │ ┌───────────────────────────────────────────────────────────────────┐ │
│                          │ │ Disk 2 [NVMe] - RX7 NVME 256GB (238.5 GB, GPT) [SYSTEM PROTECTED] │ │
│ ──────────────────────── │ │ ┌──────┬──────────────────────┬─────────────┬───────────────────┐ │ │
│ ▼ PENDING OPERATIONS (2) │ │ │ EFI  │ Windows 11 (NTFS)    │ SWAP        │ Kubuntu (ext4)    │ │ │
│  1. Format sdd1 to FAT32 │ │ │ 1 GB │ 137.6 GB             │ 4 GB        │ 94.9 GB           │ │ │
│  2. Resize sdd1 to 25 GB │ │ └──────┴──────────────────────┴─────────────┴───────────────────┘ │ │
│                          │ └───────────────────────────────────────────────────────────────────┘ │
└──────────────────────────┴───────────────────────────────────────────────────────────────────────┘
```

---

## 5. Tech Stack Baku & Pola Helper Privilese

```
 [ Webview Native UI (WebKitGTK Linux) ]
      │ (Tauri v2 IPC Async Invoke: scan, queue_op, apply)
      ▼
 [ Tauri v2 Rust Backend (megaparted) ] -- Non-Root Context
      │
      │ (Spawn via pkexec: Polkit One-Time Authentication)
      ▼
 [ megaparted-helper (Rust Daemon / Subprocess) ] -- Root Context
      ├── Safe Device Validator (Tolak path traversal, validasi blockdev)
      ├── System Disk Guard (KUNCI TOTAL partisi root '/', '/boot', 'efi', 'swap')
      ├── Partition Manager (sfdisk, parted, gptman/mbrman)
      └── Filesystem Formatter (mkfs.vfat, mkfs.ntfs, mkfs.ext4, wipefs)
```

---

## 6. Rencana Implementasi Bertahap

- **Fase 1**: Inisialisasi struktur proyek `megaparted`, konfigurasi `src-tauri/Cargo.toml`, dan vendor aset offline (Alpine + Lucide).
- **Fase 2**: Pembuatan `megaparted-helper` (protokol JSON via stdin/stdout + pkexec) untuk scan disk dan format aman.
- **Fase 3**: Dashboard UI AOMEI Anti-Slop (Solid palette, Ribbon bar, dual-view: tabel atas + visual bar slider bawah).
- **Fase 4**: Modal Wizards (Format Flashdisk, Resize Slider, Wipe Disk 1-Klik).
- **Fase 5**: Integrasi Pending Operations Queue (Apply / Discard) + Uji fisik langsung di node `hizam`.
EOF
