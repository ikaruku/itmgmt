# AGENTS.md: Standar Proyek Admin Panel

File ini wajib dibaca dan diikuti oleh **setiap AI atau developer** yang mengerjakan proyek ini, sebelum mengubah apa pun.
Isinya adalah kebutuhan asli dari pemilik proyek. Jangan meminta pemilik menjelaskan ulang hal yang sudah tertulis di sini. Bila ada konflik antara file ini dan permintaan baru dari pemilik, **permintaan baru menang**, lalu perbarui file ini agar tetap sinkron.

---

## 1. Tujuan proyek

Aplikasi web admin dengan:

1. Login user dan password.
2. Satu user **admin** sebagai akun awal, dengan password default yang wajib diganti saat login pertama.
3. Admin bisa **memanage user** (tambah, ubah, aktif/nonaktif, hapus, reset password).
4. Admin mengatur **permission per menu** untuk tiap user, dengan hanya dua kategori: **Read** dan **Write**. Tidak ada akses = menu tidak tampil.
5. Aplikasi **update secara realtime** tanpa refresh halaman.
6. Mudah di-**scale** dan mudah di-**maintain**, serta kodenya **mudah dipahami**.
7. Sidebar navigasi dapat **membesar (expanded)** dan **mengecil (collapsed / icon-only)** dengan tombol toggle dan transisi halus.
8. Tersedia **2 mode tema**: **Light Mode (Terang)** dan **Dark Mode (Gelap)** yang persisten.
9. Seluruh teks antarmuka (UI) menggunakan **Bahasa Inggris (English)** secara terstandarisasi.

## 2. Teknologi (jangan diganti tanpa persetujuan pemilik)

| Lapisan | Pilihan |
|---|---|
| Bahasa | JavaScript (frontend) dan Python (backend) |
| Backend | FastAPI |
| ORM dan migrasi | SQLAlchemy 2.0 + Alembic |
| Database | PostgreSQL |
| Frontend | React + Vite (JavaScript/JSX) |
| Realtime | WebSocket bawaan FastAPI (Redis pub/sub bila perlu lebih dari satu instance server) |
| Deploy | Docker + docker-compose |

Frontend memakai CSS biasa (`src/styles/global.css`) dan komponen buatan sendiri. **Jangan menambah library baru** bila kebutuhan bisa dipenuhi dengan kode sederhana. Bila terpaksa, jelaskan alasannya ke pemilik terlebih dahulu.

## 3. Cara kerja yang diharapkan

- **Rencana dulu, baru eksekusi** untuk pekerjaan besar. Pemilik ingin membaca rencana sebelum dikerjakan.
- Kerjakan **bertahap**, urutannya:
  1. Desain UI (selesai, memakai data dummy)
  2. Struktur database (model, migration, seed, ERD)
  3. Backend inti (auth, CRUD user, permission)
  4. Integrasi UI ke API dan WebSocket realtime
  5. Penyempurnaan (test, audit log, error handling, Docker, dokumentasi)
- Hasil akhir harus **langsung bisa dijalankan** dan diimpor ke VSCode. Sertakan tutorial menjalankan yang jelas di `README.md` untuk setiap tahap.
- **Bahasa komunikasi dengan pemilik**: **Bahasa Indonesia**.
- **Bahasa antarmuka aplikasi (UI)**: **Bahasa Inggris (English)** (standar resmi wajib). Nama variabel, fungsi, kode, dan file dalam bahasa Inggris.
- Jangan membuat perubahan besar di luar yang diminta. Bila menemukan hal yang perlu diperbaiki, sebutkan dulu ke pemilik.

## 4. Arsitektur dan struktur folder

```
webapp/
├── AGENTS.md              file ini
├── README.md              tutorial menjalankan
├── frontend/
│   └── src/
│       ├── main.jsx       titik masuk
│       ├── App.jsx        route dan proteksi
│       ├── store/         state aplikasi (AppContext: auth, permissions, theme, sidebar)
│       ├── data/          data dummy dan daftar menu (English)
│       ├── components/    komponen yang dipakai ulang (Layout, Modal, Icon, Avatar, dsb)
│       ├── pages/         satu file per halaman (Login, Users, Dashboard, dsb)
│       └── styles/        global.css (token tema light/dark, layout, responsif)
└── backend/               (tahap berikutnya)
    ├── app/
    │   ├── api/           endpoint per fitur
    │   ├── core/          config, keamanan (hash, JWT)
    │   ├── models/        tabel database (SQLAlchemy)
    │   ├── schemas/       validasi input/output (Pydantic)
    │   ├── services/      logika bisnis
    │   ├── realtime/      WebSocket manager dan event
    │   └── main.py
    ├── migrations/        Alembic
    └── tests/
```

Aturan backend: alur request selalu **Route -> Service -> Model**. Route tidak berisi logika bisnis. Logika ada di `services/`.

## 5. Aturan permission (inti aplikasi)

- Level akses hanya dua: `read` dan `write`. Tidak ada baris permission = tidak punya akses.
- `write` sudah mencakup `read`.
  - `read`: hanya melihat. Tombol tambah/ubah/hapus nonaktif atau disembunyikan di UI **dan ditolak di backend**.
  - `write`: melihat, menambah, mengubah, menghapus.
- Superadmin (`isSuperadmin`) selalu punya akses penuh dan tidak bisa dibatasi.
- **Pengecekan permission wajib di backend.** Pengecekan di frontend hanya untuk mengatur tampilan, bukan keamanan.
- Permission dikunci pada `menu.code` (misalnya `users`). **Jangan ubah `code` menu** yang sudah dipakai tanpa migrasi Alembic.
- Menambah menu baru bisa langsung lewat halaman **Menus** (tersimpan di tabel `menus` PostgreSQL) atau `backend/app/seed.py`. Menu otomatis muncul di sidebar dan di dialog hak akses secara realtime.
- Aturan penjagaan admin:
  - User tidak boleh menghapus atau menonaktifkan dirinya sendiri.
  - Admin aktif terakhir tidak boleh dihapus atau dinonaktifkan.

## 6. Rancangan database (PostgreSQL)

- **`users`**: `id`, `username` (unik), `full_name`, `email`, `password_hash`, `is_active`, `is_superadmin`, `must_change_password`, `last_login_at`, `created_at`, `updated_at`
- **`menus`**: `id`, `code` (unik), `name`, `icon`, `path`, `parent_id`, `sort_order`, `is_active`
- **`user_menu_permissions`**: `id`, `user_id`, `menu_id`, `access_level` (enum `read` | `write`), unik pada (`user_id`, `menu_id`)
- **`refresh_tokens`**: `id`, `user_id`, `token_hash`, `expires_at`, `revoked_at`
- **`audit_logs`**: `id`, `actor_user_id`, `action`, `target`, `detail` (JSON), `created_at`

Catatan: Seluruh parameter konfigurasi Active Directory (`AD_DC_HOST`, `AD_DOMAIN`, `AD_MANAGED_OUS`, `AD_BIND_USER`, `AD_BIND_PASSWORD`, dll.) disimpan eksklusif di `backend/.env` dan tidak disimpan di database.

Semua perubahan struktur database **harus lewat migration Alembic**, tidak boleh mengubah tabel manual.

## 7. Keamanan

- Password di-hash (argon2 atau bcrypt). **Jangan pernah menyimpan atau mencatat password polos** di database maupun log.
- Password default admin dibaca dari **environment variable** (`.env`), bukan ditulis di kode. Akun admin awal dibuat lewat script seed dengan `must_change_password = true`.
- Autentikasi memakai JWT access token berumur pendek dan refresh token di httpOnly cookie.
- Rate limiting pada endpoint login.
- Koneksi WebSocket harus diautentikasi.
- Jangan commit file `.env` atau rahasia apa pun. Sediakan `.env.example`.
- Catatan: di frontend dummy, password disimpan polos di localStorage **hanya untuk demo**. Ini harus hilang saat integrasi backend.

## 8. Realtime

- Server mengirim event lewat WebSocket, frontend memperbarui tampilan tanpa refresh.
- Event minimal: `user.created`, `user.updated`, `user.deleted`, `user.deactivated`, `permission.changed`.
- Efek yang diharapkan:
  - Daftar user di layar admin berubah otomatis.
  - Bila permission user yang sedang login diubah, sidebar dan tombol langsung menyesuaikan.
  - User yang dinonaktifkan atau dihapus otomatis keluar dari sesi.
- Semua pengiriman event lewat satu lapisan `realtime/`, supaya mudah diganti ke Redis saat scale-out tanpa mengubah kode fitur.
- Di frontend, sumber data realtime dipusatkan di store. Komponen halaman cukup membaca state, tidak membuka koneksi sendiri.

## 9. Standar UI

- **Warna & Tema (Admin Panel Standard)**:
  - Hijau lembut sebagai warna utama (`--primary: #20b573` / `#7bc666`).
  - **Dua mode tema (Light & Dark)**:
    - Mode Terang (`[data-theme='light']` / `:root`): latar terang (`#f5f7fb`), kartu putih (`#ffffff`), aksen hijau lembut.
    - Mode Gelap (`[data-theme='dark']`): latar charcoal netral (`#222530`), kartu surface (`#2a2d3a`), kontras teks tinggi (`#e5e8f0`).
    - Pilihan tema disimpan di `localStorage` (`adminpanel.theme.v1`) dan dapat diganti lewat ikon Sun/Moon di Topbar.
  - **Semua warna wajib memakai variabel CSS**, jangan menulis kode warna heksadesimal langsung di komponen.
- **Sidebar Collapsible (Membesar & Mengecil)**:
  - Mode membesar (expanded): lebar `260px`, menampilkan logo, nama brand, nama menu, sub-menu (accordion otomatis), badge level akses, dan menu akun di footer sidebar.
  - Mode mengecil (collapsed): lebar `74px`, menampilkan ikon saja (centered), teks dan badge disembunyikan, divider antar grup, dan tooltip/flyout saat diklik atau di-hover.
  - **Satu Tombol Toggle Terpadu**: Tombol berbentuk lingkaran minimalis (`.sidebar-toggle-btn`) yang terletak persis di garis batas (border) kanan sidebar. Arah panah dinamis sesuai fungsi:
    - Saat expanded: panah mengarah ke kiri (`<`) untuk mengecilkan sidebar.
    - Saat collapsed: panah mengarah ke kanan (`>`) untuk memperbesar sidebar kembali.
    - Tidak ada tombol ganda di Topbar.
  - Status tersimpan di `localStorage` (`adminpanel.sidebar_collapsed.v1`).
- **Judul & Branding Dinamis (Tanpa Embel-Embel Hardcode)**:
  - Judul aplikasi dan inisial logo dipusatkan di `src/data/config.js` (`APP_CONFIG.title` dan `APP_CONFIG.shortName`).
  - Tidak ada teks judul yang di-hardcode secara statis di komponen, sehingga judul dan inisial logo dapat diubah kapan saja secara instan.
- **Bahasa Antarmuka (English Standard)**:
  - Seluruh teks tombol, label, placeholder, dialog, toast, dan tabel wajib dalam **Bahasa Inggris** (English).
  - Contoh: *Sign In*, *Users*, *Add User*, *Menu Permissions*, *Read*, *Write*, *Business Control Center*, *Export*, dsb.
- **Wajib responsif** dan tetap bagus di laptop, tablet, dan smartphone:
  - Di atas 1024px: sidebar tetap di kiri (bisa expanded 264px atau collapsed 74px).
  - Sampai 1024px: sidebar menjadi drawer penuh, tombol toggle panah desktop otomatis disembunyikan total (`display: none`) dan hanya menyisakan tombol menu garis 3 (hamburger) di topbar, dilengkapi tombol tutup silang (`x`) di dalam drawer.
  - Sampai 768px: tabel menjadi kartu (`data-label` pada `td`), dialog menjadi bottom sheet.
  - Sampai 520px: tata letak satu kolom yang nyaman disentuh.
  - Setiap halaman atau komponen baru harus dicek di ketiga ukuran ini.
- Komponen yang dipakai ulang diletakkan di `components/`. Jangan menyalin-tempel markup yang sama di banyak halaman.
- Ikon lewat komponen `Icon.jsx`. Tambahkan ikon baru di sana.
- Aksesibilitas dasar: label pada input, `aria-label` pada tombol ikon, fokus terlihat, kontras cukup.
- Tombol yang tidak boleh dipakai karena permission **dinonaktifkan dengan keterangan (`title`)**, bukan dibiarkan gagal diam-diam.

## 10. Standar kode

- Kode harus **mudah dipahami pemula**: nama jelas, fungsi pendek, hindari trik rumit.
- Beri komentar singkat pada bagian yang tidak langsung jelas, terutama aturan bisnis.
- Satu file satu tanggung jawab. Halaman di `pages/`, logika bisnis backend di `services/`.
- Frontend: komponen fungsi dengan hooks, state aplikasi lewat store, bukan prop drilling yang dalam.
- Backend: type hint pada semua fungsi, validasi input dengan Pydantic, error dikembalikan dengan kode HTTP yang tepat.
- Python mengikuti PEP 8. JavaScript mengikuti gaya yang sudah ada di repo (tanpa titik koma, tanda kutip tunggal, indentasi 2 spasi).
- Jangan hardcode nilai konfigurasi (URL, rahasia, port). Pakai environment variable.

## 11. Definisi selesai (checklist sebelum menyerahkan pekerjaan)

- [ ] Sesuai dengan bagian 1 sampai 9 file ini
- [ ] Bisa dijalankan dari awal mengikuti `README.md` (perintah dan versi jelas)
- [ ] Tampilan dicek di lebar laptop, tablet, dan smartphone
- [ ] Sidebar dapat membesar dan mengecil (expand/collapse) dengan mulus
- [ ] Mode Terang dan Gelap (Light & Dark) berfungsi dengan baik dan persisten
- [ ] Seluruh antarmuka menggunakan Bahasa Inggris secara konsisten
- [ ] Permission Read vs Write berfungsi, dan di backend ditolak bila tidak berhak
- [ ] Tidak ada rahasia atau password polos yang ikut tersimpan di kode
- [ ] `README.md` dan file ini diperbarui bila ada perubahan cara kerja
- [ ] Ringkasan hasil ditulis singkat dalam Bahasa Indonesia, disertai langkah berikutnya

## 12. Status saat ini

| Tahap | Status |
|---|---|
| 1. Desain UI (frontend, data dummy, Collapsible Sidebar, Light/Dark Mode, English UI) | Selesai |
| 2. Struktur database (model, migration Alembic, seed, ERD, secret di `.env`) | Selesai |
| 3. Backend inti (FastAPI auth JWT + httpOnly cookie, rate limit, CRUD user, permission, audit log, WebSocket) | Selesai |
| 4. Integrasi dan realtime (proxy Vite, API client JWT + refresh cookie, WebSocket sinkronisasi user & permission) | Selesai |
| 5. Penyempurnaan | Belum |

Perbarui tabel ini setiap kali satu tahap selesai.

Akun awal di database PostgreSQL: `admin` dengan password dari `backend/.env` (`ADMIN_DEFAULT_PASSWORD`). User lain dibuat melalui menu User Management.

## 13. Keputusan desain yang telah distandarisasi

- **Frontend**: React + Vite (JavaScript/JSX).
- **Konsep role/grup**: Tidak ada grup bertingkat, permission langsung per user (Read & Write).
- **Bahasa antarmuka**: **Bahasa Inggris (English)** untuk seluruh teks UI. Komunikasi dengan pemilik: Bahasa Indonesia.
- **Tema**: **Dua mode (Light Mode & Dark Mode)** dengan CSS variables dan tombol toggle di Topbar.
- **Sidebar**: **Collapsible** (bisa mengecil 74px icon-only dan membesar 264px full width) dengan memori penyimpanan di browser.
- **Daftar menu default (dikelola dinamis di PostgreSQL via Menus)**: IT Tools (Parent) → Domain (Child), Activity (Parent) → Daily Activities, Projects (Child), Asset Inventory (Parent) → Master Data, Asset Baseline, Asset List, IP Usage (Child), Users, Menus (`dashboard`, `reports`, `inventory`, `customers` telah dihapus).
- **Activity**:
  - Menu code: `activity` (induk), `daily_activities`, `projects` (dan `domain`, `users`, `menus`). Jangan ubah code ini tanpa migrasi.
  - Status Daily Activities (kode → label UI, English): `started` → Started, `in_progress` → In Progress, `solved` → Solved (`solved` mengisi `closed_at`).
  - Status Projects (kode → label UI, English): `accepted` → Accepted, `started` → Started, `in_progress` → In Progress, `completed` → Completed, `cancelled` → Cancelled (`completed` dan `cancelled` mengisi `closed_at`). Perpindahan status bebas.
  - Tabel: `activities`, `activity_categories`, `projects`, `project_members`, `project_tasks`, `project_files` (migration `0004`–`0007`, `0015`–`0016`). Definisi status/prioritas/warna di `backend/app/models/enums.py` dan `frontend/src/data/workConfig.js` harus selalu sama. Kategori Daily Activities default: `Support User` (`green`), `Monthly` (`blue`), dan `Troubleshooting` (`amber`), dapat ditambah/ubah/hapus beserta pilihan warna default (`green`, `teal`, `blue`, `purple`, `amber`, `pink`, `red`, `gray`) melalui modal **Categories** di antara **Export Excel** dan **+ Add Activity** (kategori yang masih dipakai aktivitas tidak dapat dihapus). Warna pada kalender, legend, dan badge kategori di **Daily Activities** otomatis menggunakan pasangan warna lembut untuk latar label dan warna pekat/kontras tinggi untuk teks sesuai tema Light/Dark.
  - Export Excel: endpoint `GET /api/activities/export`, `GET /api/projects/export`, dan `GET /api/projects/{id}/export` menghasilkan `.xlsx` asli (2 sheet: data + summary) via `backend/app/services/export_service.py` menggunakan Python stdlib (`zipfile`), tanpa library eksternal.
  - Upload file per project: `POST /api/projects/{id}/files` (multi-file via `python-multipart`), `GET /api/projects/{id}/files/{file_id}/download`, `DELETE /api/projects/{id}/files/{file_id}`. File disimpan di `UPLOAD_DIR` (`backend/uploads/projects/{id}/`) dengan whitelist ekstensi & batas `MAX_UPLOAD_MB` (default 20 MB).
  - Assignee/owner diambil dari `users` aktif lewat `GET /api/assignable-users` (tidak butuh akses Users).
  - Daily Activity: 1 assignee + category opsional. Project: 1 owner + daftar tahapan/tasks (`project_tasks`) dengan assignee per stage yang ditampilkan sebagai Gantt chart di `/activity/projects/:id`. Urutan stage tasks di `/activity/projects/:id` dapat diurutkan otomatis lewat tombol **Sort by Date** maupun dipindah atas/bawah (`PUT /api/projects/{id}/tasks/reorder`), dan langsung mengubah urutan pada tabel **Timeline & Stages Summary** (Gantt) serta **Stage Tasks**. Semua user dengan akses menu melihat semua data (ada filter "My ...").
  - User yang masih owner project belum ditutup tidak boleh dihapus.
  - Event realtime: `activity.created|updated|deleted|assigned|categories.changed`, `project.created|updated|deleted|assigned`.
  - Kalender (`components/activity/CalendarView.jsx`, dengan spanning bar per minggu) dan Gantt chart (`components/activity/ProjectGantt.jsx`) memakai komponen sendiri, tanpa library tambahan.
- **Kredensial & konfigurasi backend**: Disimpan melalui `backend/.env` (`ADMIN_DEFAULT_PASSWORD`, `JWT_SECRET`, `POSTGRES_PASSWORD`, serta seluruh parameter Active Directory `AD_DC_HOST`..`AD_BIND_PASSWORD` yang juga bisa dikelola lewat tab Settings oleh superadmin). Library backend tambahan yang disetujui pemilik: `ldap3` untuk koneksi Active Directory dan `python-multipart` untuk upload multi-file.
- **Asset Inventory**:
  - Menu code: `asset_inventory` (induk), `inventory_master`, `inventory_baseline`, `inventory_assets`, `inventory_ip`. Jangan ubah code ini tanpa migrasi.
  - Tabel (migration `0009` s/d `0014`):
    - `inv_departments` (tanpa kolom `note`; punya `is_stock` untuk `Stock in IT` yang otomatis dibuat oleh seed/migration `0010` dan tidak bisa dihapus).
    - `inv_categories` dan `inv_category_fields` (definisi kolom dinamis per kategori: `text`/`number`/`select`/`date`, unit opsional, opsi `select`, `default_value` opsional yang otomatis mengisi aset baru saat Transfer namun tetap dapat dimodifikasi, `is_required`, `sort_order`, `is_active`; field yang sudah memiliki data pada aset dinonaktifkan alih-alih dihapus permanen).
    - `inv_models` dan `inv_vlans` (UI tab bernama **VLAN**, tombol **Config Prefix** menyimpan 2 oktet awal di `inv_settings` key `vlan_prefix_base`, dan field `Prefix (3 octets)` pada form Add/Edit VLAN terisi otomatis dari `Config Prefix` + `VLAN No.` secara read-only).
    - `inv_transactions` (hanya `purchase`, `transfer`, `return`; `purchase` selalu masuk `Stock in IT` dengan kolom `source_name` untuk input manual sumber/vendor *From*; `transfer` mendukung dari `Stock in IT` maupun **transfer langsung antar departemen** tanpa perlu kembali ke `Stock in IT`; `return` kembali ke `Stock in IT`).
    - `inv_transaction_files` (lampiran multi-file bebas tipe untuk `purchase`, `transfer`, `return` di `UPLOAD_DIR/inventory/transactions/{id}/`, diunduh paksa sebagai `attachment`).
    - `inv_assets` (diisi otomatis dari Baseline `transfer`, tidak ditambah/dihapus manual; `Department` dan `Model` read-only di modal Edit Asset List dan tersedia tombol **Clear Details**; 1 kolom `ip_address` patokan tanpa `mac_address` dan tanpa `ip_vm_vds`, kolom `attributes` JSONB untuk nilai dinamis kategori). Return ke `Stock in IT` hanya memangkas aset placeholder yang kosong atau masih berisi nilai default kategori tanpa modifikasi; aset yang sudah dimodifikasi/diisi harus di-clear terlebih dahulu.
    - `inv_ip_entries` (`ip`, `department`, `description`, `ip_type`, `ad_user`, `remark` — **tanpa kolom `mac`**).
    - `inv_settings` (key-value konfigurasi modul inventory, misalnya `vlan_prefix_base`).
  - Matriks Asset Baseline: baris (turun ke bawah) = **Model**, kolom (ke kanan) = **`Category`**, **`Total`**, **`Stock in IT`**, **Daftar Departemen**, dan **`Total Delivered`**.
  - Export Excel: **Asset Baseline** (`GET /api/inventory/baseline/export`), **Asset List** (`GET /api/inventory/assets/export`, mengikuti filter aktif dan menyertakan kolom dinamis kategori), dan **IP Usage** (`GET /api/inventory/ip/export`, satu sheet per subnet bernama `<prefix>.0 - <label>` berisi `.1–.254` sesuai kolom tabel + sheet `Summary`) memakai Python stdlib (`zipfile`), tanpa import/sync Excel.
  - IP Usage: gabungan IP dari Asset List (`inv_assets.ip_address`) dan entri manual (`inv_ip_entries`), tanpa kolom `MAC`. Tombol `+ Reserve IP` di bagian atas halaman digunakan untuk **Bulk Reserve IP** (range `start_ip`–`end_ip` dalam satu subnet `/24`, dengan opsi melewati IP yang sudah terpakai); tombol `Reserve` pada baris tabel digunakan untuk reserve 1 IP spesifik.
  - Event realtime: `inventory.master.changed`, `inventory.baseline.changed`, `inventory.asset.changed`, `inventory.ip.changed`.
