# Admin Panel — Full-Stack Starter Pack

Template aplikasi web **Admin Panel** siap pakai dengan autentikasi JWT + httpOnly refresh cookie, manajemen user, manajemen menu & sub-menu dinamis dari PostgreSQL, hak akses per menu (**Read** / **Write**), tema terang & gelap, sidebar *collapsible*, dan pembaruan realtime via WebSocket.

> **Untuk AI atau developer yang melanjutkan proyek ini:** Wajib membaca `AGENTS.md` lebih dulu. File tersebut berisi aturan dan standar resmi proyek.

---

## Fitur Utama

- **Autentikasi & Keamanan**:
  - Login dengan hashing password `argon2id`, rate limiter anti brute-force, JWT access token berumur pendek di memori, serta refresh token rotasi otomatis di `httpOnly` cookie.
  - Ganti password pengguna dan reset password sementara acak oleh admin.
- **Users & Hak Akses Per Menu (`Read` / `Write`)**:
  - Pencarian, filter status (*Active* / *Inactive*), tambah, ubah, aktif/nonaktif, dan hapus user (dilengkapi proteksi agar tidak bisa menghapus/menonaktifkan diri sendiri atau admin aktif terakhir).
  - Pengecekan hak akses **Read** (hanya lihat) dan **Write** (lihat, tambah, ubah, hapus) ditegakkan di backend FastAPI dan otomatis menyesuaikan UI.
- **IT Tools → Domain (Active Directory Admin)**:
  - Mengelola user AD (**Directory**), group & anggota (**Groups**), dan konfigurasi koneksi DC (**Settings**, khusus *superadmin*).
  - Seluruh parameter konfigurasi AD (host DC, port, LDAPS/StartTLS, Managed OUs, username & password *service account* `AD_BIND_PASSWORD`, serta *user defaults*) disimpan eksklusif di `backend/.env` (tidak disimpan di PostgreSQL) dan dapat diisi/diubah langsung dari tab **Settings**.
- **Menus & Sub-Menu Dinamis**:
  - Seluruh menu dan sub-menu disimpan di tabel `menus` PostgreSQL dan dapat dikelola langsung dari halaman **Menus** (tambah, edit, ikon visual, grup sidebar, urutan tampil, aktif/nonaktif, hapus).
  - Sub-menu di sidebar mendukung mode akordeon otomatis (hanya terbuka sesuai halaman/menu aktif dan menutup kembali saat berpindah halaman).
- **Sinkronisasi Realtime (WebSocket)**:
  - Perubahan data user, perubahan permission menu, atau perubahan daftar menu langsung disiarkan lewat WebSocket (`/ws`) tanpa perlu refresh halaman; user yang dinonaktifkan/dihapus otomatis keluar dari sesi.
- **Activity** (menu induk dengan 2 sub-menu):
  - **Daily Activities**: input aktivitas harian (judul, kategori, tanggal, jam, prioritas, assignee, project opsional) dengan status **Started → In Progress → Solved** (perpindahan status bebas). Tersedia modal **Categories** di header halaman (antara **Export Excel** dan **+ Add Activity**) untuk menambah, mengubah, atau menghapus kategori sekaligus memilih warna default kategori (default seed: `Support User`, `Monthly`, `Troubleshooting`), yang otomatis diterapkan sebagai warna latar lembut & teks kontras tinggi pada kalender, badge kategori, dan legend. Tampil sebagai **List** atau **Calendar** (Month / Week); di layar kecil kalender menjadi daftar agenda.
  - **Projects**: project dengan kode otomatis (`PRJ-001`), timeline start–due, owner, dan status **Accepted → Started → In Progress → Completed / Cancelled**. Di kalender, project tampil sebagai bar horizontal menyambung per baris minggu. Klik project untuk membuka **Project Detail & Gantt Summary** berisi tahapan (*Planning*, *Execution*, *Monitoring*, *Closeout*, atau custom) dengan assignee per stage (mendukung **Sort by Date** dan pindah atas/bawah yang langsung memperbarui urutan Gantt timeline & daftar Stage Tasks), serta lampiran **Project Files** (upload banyak file sekaligus: Excel, Word, PDF, PowerPoint, gambar, ZIP; maks. 20 MB/file).
  - **Export Excel (`.xlsx`)**: tombol **Export Excel** tersedia di halaman Daily Activities, Projects, dan Project Detail untuk mengunduh laporan Excel (sheet data + sheet ringkasan).
  - Assignee, owner, dan member dipilih dari user aktif yang dibuat di **Users** (endpoint `/api/assignable-users`, cukup punya akses Read di salah satu menu activity).
  - Permission memakai menu `daily_activities` dan `projects` (`Read` / `Write`), ditegakkan di backend. User yang masih menjadi owner project yang belum ditutup tidak bisa dihapus.
  - Realtime: perubahan langsung muncul di semua layar; user yang baru di-assign mendapat notifikasi toast.
- **Asset Inventory** (menu induk dengan 4 sub-menu):
  - **Master Data**: kelola **Departments** (tanpa catatan; `Stock in IT` tersedia otomatis sebagai stok sistem), **Categories** (dilengkapi editor **Dynamic Fields** per kategori dengan tipe `Text`/`Number`/`Select`/`Date` dan **Default Value** opsional), **Models**, dan **VLAN** (dilengkapi tombol **Config Prefix** untuk mengatur 2 oktet awal default sehingga *Prefix* 3 oktet otomatis terisi read-only dari nomor VLAN + ringkasan pemakaian IP).
  - **Asset Baseline**: matriks saldo dengan urutan kolom `Model`, `Category`, `Total`, `Stock in IT`, tiap Departemen, dan `Total Delivered`; pencatatan transaksi (`Purchase` dengan input manual kolom *From* langsung masuk ke *Stock in IT*, `Transfer` dari *Stock in IT* atau langsung antar departemen tanpa perlu kembali ke IT, dan `Return` kembali ke *Stock in IT*), **lampiran multi-file bebas tipe**, serta **Export Excel (`.xlsx`)**.
  - **Asset List**: terisi otomatis dari transaksi **Transfer** di Asset Baseline dengan nilai awal dari *Default Value* kategori (tidak ditambah/dihapus manual; tersedia tombol **Clear Details** sebelum unit di-*Return*), kode otomatis (`AST-0001`), 1 kolom IP patokan (tanpa MAC dan tanpa IP VM VDS), **kolom dinamis sesuai kategori** yang dipilih, serta **Export Excel (`.xlsx`)** mengikuti filter aktif.
  - **IP Usage**: monitoring pemakaian subnet `/24` (`.1–.254`) gabungan dari Asset List dan entri IP manual (tanpa kolom MAC), deteksi IP duplikat, **Bulk Reserve IP** (range IP) lewat tombol `+ Reserve IP` di bagian atas, reserve per baris/edit/delete IP manual, serta **Export Excel (`.xlsx`)** (satu sheet per subnet + sheet *Summary*).
  - Permission memakai `inventory_master`, `inventory_baseline`, `inventory_assets`, dan `inventory_ip` (`Read` / `Write`), ditegakkan di backend + disinkronkan realtime lewat WebSocket.
- **UI Modern, Tema Terang/Gelap & Responsif**:
  - **Light Mode & Dark Mode** persisten dengan CSS variables, tombol toggle di Topbar kanan atas.
  - **Sidebar Collapsible** (`260px` *expanded* / `74px` *collapsed* ikon saja dengan flyout untuk sub-menu), plus menu akun di bagian bawah sidebar.
  - **Judul & Branding Dinamis** terpusat di `frontend/src/data/config.js`.
  - Responsif di desktop, tablet (`<=1024px` drawer), dan smartphone (`<=768px` tabel kartu & bottom sheet).

---

## Prasyarat Alat

1. **Node.js LTS** (v18 atau lebih baru) — https://nodejs.org
2. **Python 3.12** — `winget install -e --id Python.Python.3.12`
3. **PostgreSQL 16** *(otomatis dipasang oleh skrip `setup_database.py` di Windows jika belum ada)*

---

## Setup Pertama Kali

### 1. Backend & Database PostgreSQL (`backend/`)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts/setup_database.py   # buat rahasia .env, pasang PostgreSQL bila belum ada, buat role + database
.\.venv\Scripts\python.exe -m alembic upgrade head      # buat seluruh tabel database
.\.venv\Scripts\python.exe -m app.seed                  # isi menu default + akun admin awal
```

- **Rahasia & Kredensial**: Disimpan otomatis ke `backend/.env` (untuk aplikasi) dan `backend/.env.admin` (superuser PostgreSQL, hanya dipakai oleh `setup_database.py`). Keduanya berstatus hidden, dibatasi hak akses user Windows, dan masuk `.gitignore`. Contoh variabel tersedia di `backend/.env.example`.
- **Konfigurasi Active Directory (`Domain Management`)**: Seluruh parameter AD disimpan di `backend/.env` (`AD_DC_HOST`, `AD_DOMAIN`, `AD_MANAGED_OUS`, `AD_BIND_USER`, `AD_BIND_PASSWORD`, dll.). Anda cukup login sebagai `admin` lalu mengisi dan menyimpannya langsung dari tab **IT Tools → Domain Management → Settings**.
- **Database & Role**: Aplikasi memakai database `admin_panel` dengan role `admin_panel_app` (*least privilege*, bukan superuser).
- **Akun Admin Awal**: Username **`admin`** dengan password default yang dibuat otomatis di `backend/.env` (`ADMIN_DEFAULT_PASSWORD`).
- **Skema Tabel**: Lihat `backend/docs/ERD.md`. Setiap perubahan model wajib lewat `alembic revision --autogenerate` dan `alembic upgrade head`.

### 2. Frontend (`frontend/`)

```powershell
cd frontend
npm install
```

---

## Menjalankan Aplikasi

### Cara Cepat (Windows)
Klik dua kali file **`start.bat`** di folder utama proyek untuk menyalakan backend (port `8000`), frontend (port `5173`), dan membuka browser otomatis ke `http://localhost:5173`.

### Manual (2 Terminal)

**Terminal 1 — Backend FastAPI (port `8000`):**
```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

**Terminal 2 — Frontend Vite (port `5173`, proxy `/api` & `/ws` ke port `8000`):**
```powershell
cd frontend
npm run dev
```

- Buka `http://localhost:5173`, lalu login dengan username **`admin`** dan password `ADMIN_DEFAULT_PASSWORD` dari `backend/.env`.
- Dokumentasi API Swagger tersedia di `http://localhost:8000/docs` dan health check di `http://localhost:8000/api/health`.

---

## Pengujian & Build

**Automated Test Backend (`pytest`):**
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

**Build Produksi Frontend:**
```powershell
cd frontend
npm run build
```

| Perintah Frontend | Deskripsi |
|---|---|
| `npm run dev` | Menjalankan dev server di `localhost:5173` |
| `npm run dev:lan` | Menjalankan dev server agar bisa diakses perangkat lain di jaringan lokal |
| `npm run build` | Membuat bundle produksi di folder `dist/` |
| `npm run preview` | Menjalankan preview dari folder `dist/` |

### Update dari versi sebelumnya (Activity & Asset Inventory)

Jalankan migrasi dan seed agar tabel serta menu baru terbentuk:
```powershell
cd backend
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.seed
```
Lalu beri user non-admin permission **Read/Write** pada sub-menu yang dibutuhkan lewat halaman **Users**.

---

## Tahap Berikutnya

1. **Penyempurnaan**: Docker (`docker-compose`), pengecekan akhir responsivitas, dan hardening produksi.
