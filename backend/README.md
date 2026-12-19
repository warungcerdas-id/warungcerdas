# WarungCerdas - Backend REST API

Layanan backend REST API untuk aplikasi kasir (*Point of Sale*) dan manajemen stok berbasis *batch* kedaluwarsa **WarungCerdas**. Dirancang untuk menangani pencatatan transaksi harian warung kelontong dengan toleransi jaringan tidak stabil, pelacakan stok *First-Expired, First-Out* (FEFO), serta integrasi saran kategori berbasis AI.

## Live Deployment & Dokumentasi

- **Production Base URL:** `https://warungcerdas-backend.onrender.com`
- **Interactive API Playground (Scalar):** [warungcerdas-backend.onrender.com/docs](https://warungcerdas-backend.onrender.com/docs)
- **Health Check Endpoint:** [warungcerdas-backend.onrender.com/api/v1/health](https://warungcerdas-backend.onrender.com/api/v1/health)
- **Spesifikasi Kontrak API:** [`docs/api-contract.md`](docs/api-contract.md) | [`docs/openapi.json`](docs/openapi.json)

## Arsitektur & Fitur Utama

- **Idempotent POS Checkout:** Setiap transaksi kasir mewajibkan `idempotency_key` dan *row-level locking* (`FOR UPDATE`, InnoDB) di MySQL untuk mencegah pencatatan transaksi ganda akibat koneksi terputus atau klik berulang.
- **FEFO Batch & Expiration Tracking:** Pengurangan stok saat penjualan otomatis memprioritaskan *batch* barang aktif dengan tanggal kedaluwarsa terdekat (zona waktu `Asia/Jakarta`), dilengkapi alur konfirmasi `409 Conflict` saat stok tercatat minus.
- **Graceful AI Fallback:** Integrasi prediksi kategori dan satuan produk (`POST /api/v1/products/suggest-meta`) dibatasi *timeout* ketat 5 detik (`AbortSignal`). Jika layanan ML belum siap atau lambat, API otomatis beralih ke mode manual (`HTTP 200` dengan `fallback: true`) tanpa memblokir alur kasir.
- **Cold-Start Guard & Connection Pooling:** Menggunakan MySQL *connection pooling* (`mysql2`, 5 koneksi) serta *timeout middleware* terpusat (`14s`) agar respons kegagalan tetap terstruktur sebelum batas waktu *client* habis.
- **Audit Trail & Data Export:** Pencatatan otomatis seluruh riwayat mutasi stok (`IN`, `SALE`, `CORRECTION`, `SEPARATE`, `RETURN`) serta ekspor langsung dataset ke format `JSON` dan `CSV` untuk kebutuhan analisis data.

## Tech Stack

- **Language & Runtime:** TypeScript, Node.js
- **Framework:** Express.js
- **Database:** MySQL 5.7+ / MariaDB 10.3+ (`mysql2`), cocok untuk cPanel. Waktu disimpan UTC, tanggal harian dihitung WIB (UTC+7)
- **Validation & Security:** Joi, JSON Web Token (`jsonwebtoken`), `bcryptjs`, CORS
- **API Documentation:** OpenAPI 3.1, Scalar API Reference
- **Deployment:** cPanel (Setup Node.js App), lihat `../docs/DEPLOY_CPANEL.md`

## Struktur Direktori

```text
backend/
├── db/
│   ├── schema.sql          # Skema tabel relasional MySQL dan index
│   └── seed.js             # Migrasi skema & data awal
├── docs/
│   ├── api-contract.md     # Kontrak API v1.0 dan aturan penanganan error
│   └── openapi.json        # Spesifikasi OpenAPI 3.1 untuk Scalar UI
├── src/
│   ├── config/
│   │   ├── constants.ts    # Enum 14 kategori, 13 satuan, dan tipe mutasi stok
│   │   └── db.ts           # Koneksi MySQL (pool, UTC, penanda $1 -> ?)
│   ├── controllers/        # Handler bisnis (auth, products, batches, transactions, recap)
│   ├── middlewares/        # Autentikasi JWT, validasi skema Joi, dan timeout/error handler
│   ├── routes/             # Definisi rute API /api/v1
│   ├── types/              # Deklarasi tipe TypeScript & augmentasi Express Request
│   ├── utils/              # Kalkulasi selisih hari dan status kedaluwarsa (EXP)
│   └── index.ts            # Entry point server Express & dokumentasi Scalar
├── .env.example
├── .gitignore
├── package.json
├── tsconfig.json
└── README.md
```

## Menjalankan Secara Lokal

1. **Instal dependensi:**
   ```bash
   pnpm install
   ```

2. **Konfigurasi environment:**
   Salin `.env.example` menjadi `.env` dan sesuaikan kredensial database MySQL (sandi dengan karakter khusus di-URL-encode, mis. `@` menjadi `%40`):
   ```env
   PORT=5000
   NODE_ENV=development
   DATABASE_URL="mysql://user:password@localhost:3306/warungcerdas"
   JWT_SECRET="ganti_dengan_secret_key"
   AI_SERVICE_URL="http://localhost:8000"
   AI_API_KEY="ganti_dengan_api_key_ai"
   ```

3. **Inisialisasi database & data awal:**
   ```bash
   OWNER_PASSWORD="kata-sandi-baru" pnpm seed
   ```

4. **Jalankan server:**
   ```bash
   # Mode pengembangan (watch mode)
   pnpm dev

   # Pengecekan tipe & build produksi
   pnpm typecheck
   pnpm build
   pnpm start
   ```
   Dokumentasi interaktif lokal dapat diakses di `http://localhost:5000/docs`.

## Akun pemilik

Username `pakdede`. Kata sandi diambil dari variabel `OWNER_PASSWORD` saat `pnpm seed` dijalankan (wajib di produksi; di mesin lokal ada nilai bawaan yang tidak boleh dipakai di server). Kata sandi tidak ditulis di dokumentasi publik.

## Data simulasi untuk Rekap dan Dasbor

```bash
pnpm import:simulasi -- --reset
```
Mengosongkan produk, batch, transaksi, dan mutasi lalu mengisi 40 produk, 262 batch, 3.007 transaksi, dan 7.394 mutasi (**data simulasi**, bukan data riil). Tanggal digeser otomatis supaya data berakhir kemarin. Tambahkan `--shift=0` untuk tanggal asli.

## Tes

```bash
pnpm test
```
Menyalakan server di port 5099 dan memakai `DATABASE_URL` dari `.env`. Tes menolak berjalan bila database bukan `localhost`, supaya data server live tidak tersentuh.

## Variabel environment tambahan

| Variabel | Fungsi |
|---|---|
| `OWNER_PASSWORD` | Kata sandi akun `pakdede` saat seed |
| `CORS_ORIGIN` | Alamat frontend yang boleh memanggil API (pisahkan dengan koma). Kosong = semua boleh (hanya untuk lokal) |
| `AI_SERVICE_URL`, `AI_API_KEY` | Layanan saran kategori & satuan (`classifier-service`) |
| `AI_VISION_URL` | Opsional. Kosong = Space detektor milik Hafiz (`https://ali1618-warungcerdas-sku-detector.hf.space`) |
| `AI_VISION_CONF` | Ambang keyakinan model foto (0,05–0,95). Bawaan 0,50; makin kecil makin banyak barang terdeteksi tetapi makin sering keliru |
