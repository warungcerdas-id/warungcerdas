# Layanan Saran Kategori & Satuan (README AI)

Model teks buatan tim sendiri (tanpa API model pihak ketiga) yang menyarankan **kategori** dan **satuan** saat Pak Dede menambah produk baru. Saran hanya usulan: Pak Dede bisa mengubahnya, dan bila layanan mati atau tidak yakin, formulir tetap bisa diisi manual.

## 1. Masalah yang diselesaikan
Menambah produk baru lambat karena harus memilih kategori (11 pilihan) dan satuan (10 pilihan) dari daftar panjang. Contoh: mengetik "Teh Botol Sosro" langsung menyarankan **Minuman** dan **botol**. Ini bagian dari masalah utama proyek: *input terlalu lambat*.

## 2. Sumber data
| Berkas | Isi | Sumber |
|---|---|---|
| `data/train.csv` (1.736), `val.csv` (383), `test.csv` (387) | nama produk + kategori + satuan | **Data simulasi** tim Data Science (`generate_data_simulasi.py`, seed 2026), dari template nama produk umum warung |
| `data/tambahan_warung.csv` (350) | 40 produk katalog Toko Dede + nama warung umum yang ditulis tim (telor, kerupuk, rokok, gas, dll.), termasuk salah ketik dan singkatan | Ditulis tim, label tangan. **Hanya masuk data latih** |
| `data/uji_nama_baru.csv` (55) | nama baru dengan label tangan | Ditulis tim. **Tidak pernah dipakai melatih**; uji akhir yang terpisah |
| `data/demo_katalog_toko.csv` | 40 SKU katalog demo | Sama dengan yang ada di `tambahan_warung.csv` |

Pembagian train/val/test dibuat per *grup produk* (semua varian "biskuit oreo" ada di satu bagian saja). **Catatan jujur:** sejak `tambahan_warung.csv` ikut melatih, kata-kata merek di sana juga muncul di `test.csv`, jadi skor `test.csv` (kategori 0,987) **tidak lagi bersih** dan tidak boleh dikutip sebagai kinerja. Skor sebelum penambahan (kategori 0,912, satuan 0,900) tetap tercatat di bawah sebagai pembanding. Ukuran yang adil untuk nama yang belum pernah dilihat model adalah `uji_nama_baru.csv`.

## 3. Pra-pemrosesan (`app/text.py`)
Huruf kecil, tanda baca dibuang, angka dan huruf dipisah ("600ml" menjadi "600 ml"), spasi dirapikan. Fungsi yang sama dipakai saat melatih dan melayani. Teks diubah menjadi angka dengan **TF-IDF**; model belajar kata dan potongan huruf (mis. "ml", "sachet", "kg") yang khas untuk tiap kategori dan satuan.

## 4. Keseimbangan kelas
| | Terbanyak | Tersedikit | Rasio |
|---|---|---|---|
| Kategori (train) | Makanan Ringan & Roti: 240 | Minyak Goreng: 73 | 3,3× |
| Satuan (train) | pcs: 392 | liter: 33 | 11,9× |

Kategori cukup seimbang. Satuan cukup timpang, jadi diuji **dengan dan tanpa pembobotan kelas** (`class_weight="balanced"`), dan skor yang dipakai adalah **macro-F1** (rata-rata F1 semua kelas, sehingga kelas kecil sama pentingnya). Pembobotan memberi hasil terbaik dan dipakai.

## 5. Perbandingan model (data validasi, metrik macro-F1)
Tiga representasi teks (huruf berurutan 2-4, kata 1-2, dan gabungan keduanya) × empat model (Logistic Regression, Logistic Regression berbobot, Linear SVM, Complement Naive Bayes), parameter diatur di `val.csv`. Satu baris per kombinasi, parameter terbaik masing-masing:

| Vektor teks | Model | Parameter | F1 kategori (val) | F1 satuan (val) |
|---|---|---|---|---|
| char+word | LogReg | 100 | 0.989 | 0.915 |
| char+word | LinearSVC | 3 | 0.983 | 0.913 |
| char 2-4 | LogReg | 10 | 0.976 | 0.918 |
| char+word | LogReg (seimbang) | 10 | 0.991 | 0.903 |
| char 2-4 | LinearSVC | 1 | 0.967 | 0.912 |
| char 2-4 | LogReg (seimbang) | 10 | 0.969 | 0.905 |
| word 1-2 | LogReg | 100 | 0.973 | 0.897 |
| word 1-2 | LinearSVC | 1 | 0.978 | 0.887 |
| word 1-2 | LogReg (seimbang) | 10 | 0.978 | 0.875 |
| char+word | ComplementNB | 0.3 | 0.953 | 0.852 |
| word 1-2 | ComplementNB | 0.03 | 0.949 | 0.779 |
| char 2-4 | ComplementNB | 0.3 | 0.894 | 0.803 |

**Pilihan:** *char+word + Logistic Regression (C=100)*: skor rata-rata tertinggi di validasi dan langsung menghasilkan probabilitas yang dipakai sebagai tingkat keyakinan. Naive Bayes paling lemah; representasi kata saja kalah karena tidak menangkap salah ketik dan singkatan.

## 6. Hasil
Model dipasang di train+val+tambahan, lalu diukur.

| Ukuran | Sebelum penambahan nama warung | Sesudah |
|---|---|---|
| `test.csv` kategori / satuan (macro-F1) | 0,912 / 0,900 | 0,987 / 0,919 (tidak bersih, lihat bagian 2) |
| **`uji_nama_baru.csv` (55 nama): kategori dan satuan sama-sama benar** | **91%** (50 dari 55) | **96%** (53 dari 55) |
| Nama dianggap "yakin" (ambang 0,47) | 98% | 98%; di antaranya 96% benar |

Dua kesalahan yang tersisa pada uji nama baru: *Minyak Goreng Tropical 1L* (disarankan liter, seharusnya pcs) dan *Permen Kopiko* (pcs, seharusnya bungkus). Keduanya soal satuan; kategori 100% benar.

Uji kondisi tepi (`tests/test_api.py`): huruf besar semua, spasi berlebih, salah ketik ("indomi"), nama sangat panjang (1.500 karakter), emoji, JSON tanpa nama (422), nama kosong (400), kunci API salah (401). Nama yang tak dikenal ("xyz", "12345") ditandai **tidak yakin**, sehingga backend tidak menampilkan saran dan formulir diisi manual.

**Ambang "yakin"** = keyakinan terendah di validasi di mana saran benar ≥ 90%. Layanan mengembalikan `is_confident`; backend hanya menampilkan saran bila yakin. Saran tetap **harus bisa diubah** pengguna (dan memang bisa).

## 7. Cara pakai

```bash
pip install -r requirements.txt -r requirements-dev.txt
python train.py                       # melatih ulang, menulis model/model.joblib dan metrics.json
pytest -q tests                       # 8 tes
AI_API_KEY=rahasia uvicorn app.main:app --port 8000
```
Docs interaktif: `http://localhost:8000/docs`.

`POST /predict` dengan header `X-Internal-API-Key` (wajib bila `AI_API_KEY` diisi):
```json
{"product_name": "Teh Botol Sosro"}
```
```json
{"category": "Minuman", "unit": "botol", "confidence": 0.8552, "is_confident": true,
  "category_confidence": 0.93, "unit_confidence": 0.8552}
```
Nama kosong = `400`; kunci salah = `401`. `GET /health` menampilkan konfigurasi model. Backend memanggil layanan ini lewat `AI_SERVICE_URL` (batas waktu 5 detik); bila gagal, pengguna mengisi manual.

Deploy: `Dockerfile` siap pakai (Hugging Face Space bertipe Docker, atau Render). Versi library dikunci di `requirements.txt` (model tersimpan dengan scikit-learn 1.10.0; versi lain bisa gagal memuat model).

## 8. Keterbatasan
- Dilatih pada data simulasi dan daftar nama yang ditulis tim; belum diuji pada nama produk yang benar-benar diketik Pak Dede. 55 nama uji kecil dan ditulis oleh tim yang sama, jadi angka 96% bukan jaminan di toko.
- Satuan paling sulit: barang yang sama bisa dijual per pcs, bungkus, atau liter tergantung kemasan.
- Hanya 11 kategori dan 10 satuan. Produk di luar daftar (mis. rokok, gas) masuk *Lain-lain*.
- Tidak membedakan ukuran kemasan yang mengubah satuan (mis. "minyak 2 liter" vs "minyak 1L pcs"). Satuan tetap bisa diubah manual.
- Tidak belajar dari koreksi pengguna secara otomatis. Riwayat saran dan koreksi tersimpan di tabel `ai_logs` backend sebagai bahan pelatihan ulang.

---

# Pengenal Foto Produk (model tim, bagian kedua layanan ini)

Melengkapi detektor foto milik Hafiz (YOLO11s, hanya 8 SKU; berjalan terpisah di Hugging Face Space). Detektor itu **tidak mengenal produk di luar 8 SKU** dan akan menebak produk terdekat (contoh nyata: foto Pepsodent dijawab "Mie Goreng"). Model tim ini dilatih dari foto produk Toko Dede dan dipakai sebagai pendamping; backend menggabungkan keduanya (`backend/src/utils/scanFusion.ts`).

## Cara kerja
1. Foto dibuat persegi (diberi bingkai abu-abu, tidak dipotong) dan diubah ke 224×224.
2. **DINOv2-small** (model gambar terlatih umum, berjalan di CPU lewat ONNX) mengubah foto menjadi 768 angka (embedding).
3. Embedding dibandingkan dengan **galeri** foto Toko Dede (1.624 vektor: tiap foto + 7 variasi acak potong/putar/cahaya). Kelas dengan kemiripan tertinggi menang. Foto utuh diperiksa dari 10 potongan (utuh, 4 sudut, tengah, 4 kuadran) dan tiap kelas memakai potongan terbaiknya, supaya barang kecil di foto yang agak jauh tetap terbaca. Uji simulasi (produk ditempel kecil di latar acak, 65 foto): barang berukuran 50% foto, tebakan benar 26% menjadi 58%; 30% foto, 6% menjadi 40%; barang asing yang lolos "yakin" tetap 0%.
4. Hasil diberi tingkat: **yakin** (kemiripan ≥ 0,69 dan selisih dengan kelas kedua ≥ 0,10), **periksa** (mirip tapi kurang pasti), **tidak dikenal** (tidak ada yang mirip). Ambang dihitung otomatis di `photo/build_model.py`, bukan ditebak.

Tidak ada pelatihan ulang jaringan (data hanya 203 foto, terlalu kecil: fine-tuning justru menghafal). "Melatih" di sini = menambah foto ke galeri, sehingga produk baru atau koreksi langsung berlaku.

## Menghitung jumlah
Untuk barang teratas di foto, `count=true` menggeser jendela dua ukuran (tinggi 40% dan 28% sisi pendek foto) dan menghitung jendela yang kemiripannya mendekati yang terbaik, tumpang-tindih digabung. Uji simulasi kecil (5 foto, barang ditempel 1-5 kali): tepat 4 dari 5, meleset paling banyak 1. Hanya cocok untuk barang setinggi ±25-40% foto, memakan ±2-3 detik CPU, dan tetap perkiraan: aplikasi selalu meminta pengguna mengonfirmasi jumlahnya.

## Data
`DATASET FOTO TOKO DEDE/` (di luar repo): 47 kelas dipakai, 203 foto sisi depan kemasan (foto Open Food Facts berlisensi CC BY-SA, daftar di `atribusi.csv`, ditambah foto tim). Banyak kelas hanya 1–3 foto. Foto label gizi/belakang kemasan (`teks_label/`) **tidak dipakai** sebagai kelas.

## Kinerja (jujur)
Diuji *leave-one-out* (tiap foto dicabut dari galeri lalu ditebak; 192 foto dari kelas ≥2 foto):
| Ukuran | Hasil |
|---|---|
| Tebakan teratas benar | 71,4% (3 teratas ±86%) |
| Level "yakin" | menjangkau 41,1% foto, **benar 94,9%** |
| Barang asing (bukan 47 kelas) yang salah dibilang "yakin" | 2,5% (uji tinggalkan-satu-kelas) |

Sisa foto sengaja diberi peringatan "periksa" agar kasir mengecek. Kesalahan terbanyak antar-varian mirip (ABC sambal/kecap, Tango cokelat/vanilla, Pop Mie ayam/soto) dan foto sisi belakang. Mengganti model dasar (DINOv2-base, CLIP, gabungan) tidak membantu; batasnya ada di jumlah foto. **Foto katalog di `xl/` sudah ada di galeri, jadi bukan uji independen dan tidak dikutip.** Ini bukti konsep, bukan jaminan akurasi di toko nyata.

## Endpoint
| | |
|---|---|
| `GET /photo/health` | status dan ringkasan kinerja |
| `POST /photo/predict` (multipart `file`, opsional `?boxes=x1,y1,x2,y2;…`) | tebakan foto utuh + tiap kotak dari detektor |
| `POST /photo/feedback` (multipart `file`, `action` = benar/ganti/hapus, `label`, `predicted`, `boxes`, `single`) | rekam tiap tombol di layar foto. benar/ganti: contoh bernama `label` disimpan di `feedback/<kelas>/` (dipotong per kotak bila ada `boxes`; foto utuh hanya bila `single=1`, selain itu ke `feedback/_gabungan/`). hapus: contoh negatif di `feedback/_bukan_produk/`. Semua dicatat di `feedback/log.csv` (kolom aksi dan dipakai_latih) |

Memakai header `X-Internal-API-Key` yang sama dengan `/predict`.

## Melatih ulang berkala dari koreksi
Setiap tombol di layar foto (**Ini benar, pakai**, **Ganti produk**, **Hapus**, **Tambah ke katalog**) mencatat foto dan pilihan pengguna. Contoh benar/ganti dikumpulkan di `feedback/` (di server layanan ini; di hosting harus folder persisten, atau atur `PHOTO_FEEDBACK_DIR`). Berkala (mis. mingguan):
```
# 1. salin folder feedback/ dari server ke laptop (periksa dulu foto-foto ini)
# 2. dari folder classifier-service/photo, dengan Python 3.12 + torch, transformers, onnx, onnxruntime, scikit-learn, pillow:
python build_model.py "../../DATASET FOTO TOKO DEDE" ../model/photo dinov2-small --feedback ../feedback
# 3. unggah ulang model/photo/ ke server dan restart layanan
```
Skrip menggalerikan foto koreksi, mengkalibrasi ulang ambang, dan menulis ulang `model/photo/meta.json` (periksa angka kinerja barunya). Nama kelas baru dari koreksi ada di `feedback/names.json`. **Periksa foto koreksi sebelum melatih**: pengguna bisa salah memilih nama, dan satu foto salah ikut menyesatkan.

## Pembaca "Catat cepat" (`catat/`)
Model kecil (regresi logistik per kata, dilatih dengan scikit-learn) yang memberi label tiap kata di kalimat kasir: `ITEM`, `QTY` (jumlah, juga "dua", "setengah", "1/2"), `UNIT` (satuan), atau `O` (kata sisipan seperti "tolong", "sama"). Bobotnya diekspor ke `frontend/src/features/kasir/lib/catatModel.json` dan dijalankan di browser (`catatCepat.js`), jadi tidak butuh server dan tetap jalan bila layanan AI mati.
- Data latih **simulasi**: `catat/buat_data.py` membangkitkan 30.000 kalimat dari nama produk warung tim (`data/*.csv`, tanpa test.csv dan uji_nama_baru.csv) + daftar sebutan sehari-hari + pola penulisan (urutan, pemisah, kata sisipan, salah ketik, angka dalam kata).
- Kinerja jujur: akurasi per kata 99,7% pada kalimat simulasi berisi nama produk yang belum pernah dilihat (ini optimistis, polanya sama dengan data latih); pada 56 kalimat tulisan tangan di `frontend/tests/catat-uji.json`, 55 terbaca tepat penuh (nama + jumlah + satuan). Kata sisipan yang belum pernah dilihat (mis. "coba") bisa terbaca sebagai nama barang.
- Melatih ulang: `cd catat && python latih.py` (lihat `docs/LATIH_ULANG.md`). Pemecah kata di `catat/bahasa.py` harus sama dengan `catatCepat.js`.

