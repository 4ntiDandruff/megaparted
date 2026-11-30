# MegaParted v1.0 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (` - [x]`) syntax for tracking.

**Goal:** Membangun aplikasi desktop manajemen partisi disk Linux native modern (Tauri v2 + Rust Backend) dengan visual interaktif dan alur kerja aman ala AOMEI Partition Assistant, bebas AI slop.

**Architecture:** Frontend WebKitGTK ringan (Tailwind CLI + Alpine.js) berkomunikasi via IPC Tauri ke backend Rust non-root. Perintah privileged (format, wipe, partition) didelegasikan via `pkexec` ke daemon helper mandiri (`megaparted-helper`) dengan protokol JSON pipe steril dan hardcoded system OS lock.

**Tech Stack:** Rust 1.99+ (Tauri v2, Tokio, Serde), WebKitGTK Linux, Tailwind Standalone CLI v3.4, Alpine.js offline, Lucide SVG inline, Linux storage CLI (`parted`, `wipefs`, `mkfs.*`, `lsblk`).

**Spec:** `/home/hizam/proyek/megaparted/blueprint.md`

## Global Constraints
- RAM idle <40MB, cold start <300ms, zero background polling daemon saat idle.
- Zero Node.js di runtime produksi (Tailwind Standalone CLI + Alpine offline).
- Anti-Slop: Zero neon glow, zero purple-blue gradient, zero floating badges, zero emoji (wajib inline SVG).
- Hardcoded System Lock: Menolak format/wipe pada disk root (`/`), boot EFI, dan swap.

---

### Task 1: Scaffolding Proyek & Offline Vendor Setup
 - [x] Buat struktur folder `/home/hizam/proyek/megaparted/` (src-tauri, ui, ui/vendor, ui/css, ui/js).
 - [x] Siapkan aset offline `alpine.min.js` dan ikon SVG Lucide di `ui/vendor/`.
 - [x] Konfigurasi `tailwind.config.js` dan generate `ui/css/app.css` via Tailwind Standalone CLI.

### Task 2: Root Helper Engine (`megaparted-helper`)
 - [x] Buat `src-tauri/src/protocol.rs` (Request/Response enum: ScanDisks, Format, Wipe, CreatePartition, DeletePartition, Shutdown).
 - [x] Buat `src-tauri/src/bin/megaparted-helper.rs` dengan validator nama device dan hardcoded system lock (`/`, `/boot`, `efi`, `swap`).
 - [x] Implementasikan handler `scan_disks` (parse `lsblk -J -b -o ...`), `format_partition`, dan `wipe_disk`.
 - [x] Uji kompilasi helper dan tes pipe JSON manual via terminal.

### Task 3: Tauri v2 Backend & IPC Bridge
 - [x] Inisialisasi `src-tauri/Cargo.toml` dan `src-tauri/tauri.conf.json` dengan window title "MegaParted - Partition Assistant" (1280x800).
 - [x] Buat `src-tauri/src/engine/executor.rs` untuk spawn `megaparted-helper` via `pkexec` dan kelola stdin/stdout channel.
 - [x] Registrasikan IPC commands di `src-tauri/src/lib.rs`: `scan_disks`, `execute_format`, `execute_wipe`, `execute_batch`.

### Task 4: UI Anti-Slop AOMEI Layout (Dual-View Dashboard)
 - [x] Buat `ui/index.html` dengan Ribbon Bar atas (Apply, Discard, Format, Wipe, Refresh).
 - [x] Buat Sidebar Kiri dinamis (Wizards, Disk/Partition Operations, Pending Operations Drawer).
 - [x] Buat Main Area Kanan: Tabel Volume atas + Graphical Disk Bar bawah dengan skema warna flat solid anti-slop (FAT32 hijau, NTFS biru, ext4 ungu, exFAT amber, unallocated abu-abu arsir).
 - [x] Buat `ui/js/app.js` (Alpine store untuk manajemen state disk, partisi terpilih, dan antrean pending operations).

### Task 5: Modal Wizards & Interactive Slider Drag
 - [x] Buat modal dialog *Format Partition* (Label, Filesystem, Cluster size).
 - [x] Buat modal dialog *Wipe Disk* (Quick wipe vs Zero-fill).
 - [x] Buat interaktif partition slider handle untuk simulasi resize partisi dan kalkulator unallocated space.
 - [x] Buat modal dialog *Apply Execution* dengan live progress bar dan log langkah.

### Task 6: Kompilasi, Verifikasi Runtime & Smoke Test Meja Servis
 - [x] Compile binary via `cargo build` di node `hizam`.
 - [x] Jalankan smoke test scanning disk di node `hizam` (verifikasi `/dev/sdd` SanDisk 32GB terdeteksi sempurna dengan badge USB).
 - [x] Lakukan uji eksekusi format pada flashdisk `/dev/sdd1` dari antrean *Pending Operations* dan buktikan via `lsblk`.
