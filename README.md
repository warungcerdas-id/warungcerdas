# WarungCerdas

Aplikasi web (HP dan laptop) untuk **Toko Dede**, warung sembako di Indramayu. Masalah utama yang dijawab: *mencatat jualan dan stok terlalu lambat*. Pemilik cukup ketuk atau ketik ("telur 2 kg, kopi 3"), stok dihitung per batch dengan tanggal kedaluwarsa, rekap tersedia otomatis, dan AI yang dilatih sendiri oleh tim membantu mengenali barang dari foto dan teks.

Capstone Asah 2026 (Dicoding x GoTo), tim **A26-CS184**. Seluruh data contoh adalah **data simulasi**, bukan data riil toko, dan tidak dipakai untuk klaim omzet.

- **Aplikasi yang berjalan:** https://asah.anthony.web.id
- **API:** https://api.asah.anthony.web.id/api/v1/health
- **Layanan AI:** https://ai.asah.anthony.web.id/health

## Isi repositori

| Folder | Isi | Teknologi |
|---|---|---|
| [`frontend/`](frontend) | Aplikasi web: kasir, stok, rekap, hitung dari foto, asisten, dasbor. Termasuk pembaca *Catat cepat* yang berjalan di browser | React 19, Vite 7, Tailwind 4 |
| [`backend/`](backend) | REST API: transaksi kasir tanpa dobel, stok FEFO per batch, rekap, ekspor, jembatan ke layanan AI | Express 5, TypeScript, MySQL/MariaDB |
| [`classifier-service/`](classifier-service) | Layanan AI tim: saran kategori dan satuan, pengenal foto produk, pembaca Catat cepat | FastAPI, scikit-learn, ONNX Runtime |
| [`ai-service/`](ai-service) | Detektor foto 8 produk (YOLO11s) sebagai layanan terpisah (Hugging Face Space) | FastAPI, ONNX Runtime, OpenCV |
| [`data-science/`](data-science) | Dataset simulasi, kamus data, notebook analisis | Python, pandas, Jupyter |

Tiap folder punya README sendiri (fitur, cara menjalankan, struktur, pengujian). Mulai dari sana sesuai kebutuhan.

## Cara bagian-bagian saling terhubung

```
Browser (frontend)
   |  REST + login (JWT)
   v
backend  -------------------------> classifier-service   (saran kategori/satuan, model foto tim)
   |
   v
MySQL / MariaDB
```

- Frontend hanya bicara dengan backend. Backend yang memanggil layanan AI, dengan batas waktu ketat.
- **Kasir, stok, dan rekap tetap berjalan bila layanan AI mati.** AI hanya menambah saran.
- Hitung dari foto memakai dua pengenal sekaligus (detektor dan model tim). Hasilnya digabung, diberi tingkat keyakinan, dan selalu dikonfirmasi pengguna. Koreksi pengguna dikumpulkan untuk melatih ulang model berkala.
- Fitur *Tanya* di Asisten memakai aturan kata kunci, bukan AI.

## Bagian AI yang dilatih tim sendiri
1. **Saran kategori dan satuan** dari nama produk (TF-IDF + model linear).
2. **Pengenal foto produk** (DINOv2-small ONNX dan galeri foto toko, sekitar 47 produk).
3. **Pembaca Catat cepat** (pelabelan kata: barang, jumlah, satuan), bobotnya berjalan langsung di browser.
4. **Detektor foto 8 produk** (YOLO11s) oleh anggota tim. Berjalan sebagai layanan terpisah (`ai-service/`, Hugging Face Space); backend memanggilnya lewat `AI_VISION_URL`.

Tidak ada API model bahasa pihak ketiga. Keterbatasan dan angka kinerja yang jujur ada di `classifier-service/README.md`.

## Model ML: tautan unduh dan cara memuat

Berkas model tidak disimpan di Git biasa karena besar. Salinan lengkap tersedia di Google Drive tim (akses: `capstone@student.devacademy.id` sebagai pemirsa):

**Tautan unduh model: `https://drive.google.com/file/d/1KIamAWIPoa4CKuo4jsxQZsO_uzxPyDsd/view?usp=sharing`**

| Berkas | Fungsi | Ukuran | Letakkan di | Dimuat oleh |
|---|---|---|---|---|
| `model.joblib` | Saran kategori dan satuan (TF-IDF + Logistic Regression) | 1,4 MB | `classifier-service/model/model.joblib` | `classifier-service/app/main.py` (`joblib.load`) |
| `photo/backbone.onnx`, `photo/gallery.npz`, `photo/meta.json` | Pengenal foto produk (DINOv2-small ONNX + galeri foto toko) | 88 MB + 2,3 MB | `classifier-service/model/photo/` | `classifier-service/app/photo.py` (ONNX Runtime) |
| `catatModel.json` | Pembaca *Catat cepat* (pelabelan kata), berjalan di browser | 1,2 MB | `frontend/src/features/kasir/lib/catatModel.json` | Frontend (`import`) |
| `warung_yolo11s_best.onnx` | Detektor foto 8 produk (YOLO11s) | 38 MB | `ai-service/models/warung_yolo11s_best.onnx` | `ai-service/service/inference.py` (ONNX Runtime) |

Salinan model yang sama sudah ikut di repositori ini, jadi **menjalankan dari ZIP repositori tidak perlu mengunduh apa pun**. Tautan Drive disediakan sebagai cadangan dan untuk melatih ulang. Kode pelatihan: `classifier-service/train.py` (teks), `classifier-service/photo/build_model.py` (foto), `classifier-service/catat/latih.py` (Catat cepat), dan untuk detektor YOLO hanya hasil ONNX yang disertakan (pelatihannya dilakukan anggota tim di luar repositori, skrip pelatihan belum disertakan; kode penjalannya `ai-service/service/inference.py`). Cara melatih ulang: `classifier-service/docs/LATIH_ULANG.md`.

## Petunjuk setup environment

**Prasyarat:** Node.js 20.19 atau lebih baru, pnpm (`npm i -g pnpm`), Python 3.12, MySQL 5.7+ atau MariaDB 10.3+, Git.

| Bagian | Berkas template | Variabel penting |
|---|---|---|
| `backend/` | `backend/.env.example` | `DATABASE_URL` (`mysql://user:sandi@host:3306/db`), `JWT_SECRET`, `CORS_ORIGIN`, `AI_SERVICE_URL` (layanan AI tim), `AI_API_KEY`, `AI_VISION_CONF` (opsional), `AI_VISION_URL` (opsional, bawaan Space detektor), `OWNER_PASSWORD` (hanya saat `pnpm seed`) |
| `frontend/` | `frontend/.env.example` | `VITE_USE_MOCK` (`true` = tampilan saja tanpa server), `VITE_API_BASE_URL` |
| `classifier-service/` | `classifier-service/.env.example` | `AI_API_KEY` (harus sama dengan backend) |
| `ai-service/` | tidak ada | tanpa kredensial (arsip layanan detektor terpisah) |

Langkah: buat database kosong di MySQL (`CREATE DATABASE warungcerdas CHARACTER SET utf8mb4;`), salin tiap `.env.example` menjadi `.env`, isi nilainya, lalu ikuti bagian di bawah. Jangan pernah meng-commit berkas `.env` (sudah ada di `.gitignore`).

## Cara menjalankan aplikasi (di laptop)

Butuh Node.js 20.19+, pnpm, Python 3.12, dan MySQL/MariaDB lokal.

```bash
# 1. backend (terminal 1)
cd backend && pnpm install
cp .env.example .env        # isi DATABASE_URL (mysql://...), JWT_SECRET;
                            # bila memakai AI lokal: AI_SERVICE_URL=http://127.0.0.1:8000 dan AI_API_KEY=rahasia
pnpm seed && pnpm dev       # http://localhost:5000

# 2. classifier-service (terminal 2, opsional)
cd classifier-service && python -m venv .venv && .venv/Scripts/activate
pip install -r requirements.txt
AI_API_KEY=rahasia uvicorn app.main:app --port 8000     # Windows PowerShell: $env:AI_API_KEY='rahasia'; uvicorn ...

# 3. frontend (terminal 3)
cd frontend && npm install
cp .env.example .env        # VITE_USE_MOCK=false dan VITE_API_BASE_URL=http://localhost:5000/api/v1
npm run dev                 # http://localhost:5173
```
Mau mencoba tampilan saja tanpa server? Di `frontend/.env` pakai `VITE_USE_MOCK=true`.

## Pemasangan di hosting
Panduan cPanel (tampilan, server Node.js, MySQL, layanan AI Python) ada di [`backend/docs/DEPLOY_CPANEL.md`](backend/docs/DEPLOY_CPANEL.md).

## Pengujian
| Bagian | Perintah | Cakupan |
|---|---|---|
| frontend | `npm test` dan `npm run test:e2e` | logika, pembaca Catat cepat, alur browser kasir dan semua layar |
| backend | `pnpm test` | API, checkout, FEFO, fusi hasil foto (butuh MySQL lokal) |
| classifier-service | `pytest` | endpoint teks dan foto |

## Panduan penggunaan
Cara memakai aplikasi untuk pengguna akhir: [`frontend/docs/PANDUAN_PENGGUNA.md`](frontend/docs/PANDUAN_PENGGUNA.md).

## Tim
Tim A26-CS184, Capstone Asah 2026. Tiap bagian dikerjakan anggota tim (frontend, backend, AI, data science); lihat README di tiap folder.
