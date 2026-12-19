# Catatan hasil uji dan keterbatasan

Diperbarui 17 Des 2026. Semua data yang dipakai adalah **data simulasi** tim.

## 0. Hasil uji ulang 19 Des 2026 (dijalankan di laptop tim)

| Bagian | Perintah | Hasil |
|---|---|---|
| Frontend, logika | `npm test` | **41 tes lulus**, 0 gagal |
| Frontend, alur di browser (Chromium, data tiruan) | `node tests/e2e/kasir.e2e.mjs` dan `fitur.e2e.mjs` | Kasir **24/24**, fitur **35/35**, galat halaman 0 |
| Layanan AI (teks dan foto) | `pytest -q tests` (Python 3.12) | **21 tes lulus** |
| Backend | `pnpm test` | **Tidak dijalankan ulang** pada 19 Des (MySQL lokal belum terpasang di laptop ini). Hasil terakhir 17 Des: 23 tes lulus |

Bagian 1 sampai 5 di bawah adalah catatan 17 Des; angka tes di sana sudah digantikan tabel ini.

## 1. Uji otomatis (catatan 17 Des) (dijalankan 17 Des 2026)

| Bagian | Perintah | Hasil |
|---|---|---|
| Backend (database PostgreSQL lokal) | `pnpm test` | 12 tes lulus: login, wajib login, kategori/satuan baru, stok masuk + pemasok + EXP salah ditolak, FEFO, barang kedaluwarsa tidak dijual (409), koreksi stok tidak minus, kunci idempotensi, ubah EXP, pisah batch, penyesuaian stok, rekap |
| Layanan AI teks | `pytest -q tests` | 8 tes lulus (normalisasi, kesehatan, prediksi, nama kosong, kunci API, label sah, 55 nama uji terpisah ≥ 90%, kondisi tepi: huruf besar, salah ketik, 1.500 karakter, emoji, JSON tanpa nama) |
| Frontend, logika | `npm test` | 34 tes lulus |
| Frontend, alur di browser (Chromium, data tiruan) | `npm run test:e2e` | Kasir 24/24 dan fitur 18/18 lulus, tanpa galat halaman. Data tiruan kini memakai 40 produk asli katalog Toko Dede |
| Build produksi | `npm run build` | berhasil |
| Analisis DS | notebook `data-science/analisis` | dijalankan penuh; angka pandas = SQL (assert) |

## 2. Uji ke backend sungguhan (lokal, `VITE_USE_MOCK=false`)
Diulang 17 Des 2026 setelah desain ulang: database PostgreSQL lokal berisi 40 produk katalog + 5 SKU foto, 262 batch, 3.007 transaksi simulasi; login benar/salah/tanpa token (200/401/401), Kasir memuat produk dan menyimpan transaksi, Stok, produk baru dengan saran AI, Rekap, Riwayat, Dasbor: semua lulus, tanpa galat halaman. Sebelumnya:

Masuk (salah dan benar), Kasir (ketik cepat, bayar, struk), produk baru dengan saran AI, stok masuk dengan pemasok, isi EXP, cek stok fisik + sesuaikan, foto lewat backend (ke Space AI sungguhan), rekap dan dasbor dari 3.007 transaksi simulasi. Tampilan diperiksa di lebar 390 px (HP) dan 1366 px (laptop).

## 3. Model AI
Uji terpisah 55 nama baru berlabel tangan (tidak dipakai melatih): kategori dan satuan sama-sama benar **91% sebelum** dan **96% sesudah** model dilatih ulang dengan 350 nama warung tambahan (telor, kerupuk, rokok, gas, salah ketik, dst.). Skor `test.csv` lama (kategori 0,912 / satuan 0,900) tidak lagi bersih karena nama tambahan memakai kata merek yang sama; jangan dikutip sebagai kinerja. Rincian dan keterbatasan: `classifier-service/README.md`.

Selain itu diuji lewat backend sungguhan: nama dikenal mengembalikan saran dengan keyakinan tinggi, nama aneh ("xyz") mengembalikan `fallback: true` (formulir diisi manual), dan bila layanan AI dimatikan backend tetap membalas 200 dengan `fallback: true`, jadi alur menambah produk tidak terhalang.

## 4. Uji waktu dengan Pak Dede (BELUM dilakukan, wajib diisi manusia)
Masalah utamanya adalah input yang lambat, jadi ini angka yang paling penting. Catat dengan stopwatch, 5 pengulangan per tugas:

| Tugas | Cara lama (catatan/buku) | Cara baru (aplikasi) | Jumlah ketukan | Salah/bingung di mana |
|---|---|---|---|---|
| Jual 1 barang favorit | | | | |
| Jual 3 barang sekaligus | | | | |
| Catat stok masuk 1 barang + EXP | | | | |
| Tambah produk baru | | | | |
| Cek stok 5 barang | | | | |

Hasil asli diisi di sini; tidak boleh diganti angka perkiraan. Tidak ada klaim kenaikan omzet.

## 5. Keterbatasan yang diketahui
- Data simulasi bukan data riil. Metrik model dan insight hanya menunjukkan cara kerja metode.
- Model foto tim (DINOv2-small + galeri 203 foto Toko Dede, 47 produk), uji tinggalkan-satu: tebakan teratas benar 71,4% (192 foto); level "yakin" menjangkau 41,1% foto dengan ketepatan 94,9%; barang asing salah dibilang yakin 2,5%. Banyak produk hanya 1-3 foto. Foto katalog yang dipakai uji manual ternyata sudah ada di galeri, jadi bukan uji independen. Contoh nyata: foto Pepsodent oleh detektor 8 SKU dijawab "Mie Sedaap Goreng"; setelah digabung dengan model tim hasilnya Pepsodent bertanda "Periksa lagi" dengan catatan. Belum diuji dengan foto rak sungguhan di toko.
- Hitung jumlah oleh model tim: uji simulasi 5 foto (barang ditempel 1-5 kali di latar acak): tepat 4 dari 5, meleset paling banyak 1; belum diuji dengan foto rak asli. Foto jauh: dengan 10 potongan, tebakan benar naik dari 26% ke 58% (barang 50% foto) dan 6% ke 40% (barang 30% foto), tanpa menambah barang asing yang lolos "yakin".
- Detektor 8 SKU (milik Hafiz) tetap hanya mengenali 8 produk; layanan gratis bisa lambat 20 sampai 30 detik saat baru bangun.
- Metode bayar (tunai/QRIS/transfer) disimpan di server; uang diterima dan kembalian hanya di layar. QRIS/transfer tidak terhubung ke bank.
- Perkiraan stok habis di Dasbor = hitungan rata-rata penjualan 14 hari, bukan model AI.
- Ambang keyakinan model foto diturunkan ke 0,45 (variabel `AI_VISION_CONF` di backend); uji 12 foto katalog: 6 foto terdeteksi pada 0,60 menjadi 9 pada 0,45, dengan kemungkinan salah deteksi bertambah.
- Pengaturan (hari "hampir kedaluwarsa", batas stok) tersimpan di browser perangkat.
- Asisten "Catat cepat" dan "Tanya" berbasis aturan kata kunci, bukan AI.
- Belum diuji di HP fisik dan belum di-deploy publik; belum ada pengujian beban.
- Satu akun pemilik; tidak ada peran kasir terpisah.
