# WarungCerdas · Detektor Foto (ai-service)

Layanan REST API yang **mendeteksi dan menghitung produk dari foto** rak warung memakai model YOLO11s (format ONNX). Dipakai fitur *Hitung dari foto* sebagai salah satu dari dua pengenal; pengenal kedua adalah model buatan tim di folder `classifier-service`.

- Dipanggil oleh backend lewat `AI_VISION_URL` (Hugging Face Space).
- **Layanan terpisah lama (Hugging Face Space):** https://ali1618-warungcerdas-sku-detector.hf.space
- **Bagian dari proyek:** Capstone Asah 2026, tim A26-CS184 (folder lain di repositori ini: `frontend`, `backend`, `classifier-service`, `data-science`; lihat [README utama](../README.md)).

## Produk yang dikenali (8 SKU)
Aqua Botol 600ml, Bear Brand Susu Steril 189ml, Indomie Mi Goreng 85g, Indomie Rasa Soto Mie 70g, Le Minerale Botol 600ml, Mie Sedaap Goreng 90g, Teh Pucuk Harum 350ml, Ultra Milk UHT Cokelat 200ml.

## Endpoint
| Metode | Alamat | Fungsi |
|---|---|---|
| GET | `/health` | Cek siap, daftar kelas |
| POST | `/predict?conf=0.5` | Kirim gambar (`multipart`, field `file`). Balasan JSON: `total_items`, daftar `items` (SKU, nama, jumlah, kotak, skor), gambar bertanda (base64) |
| POST | `/predict/image` | Sama, tetapi balasan berupa gambar JPEG bertanda; jumlah ada di header |
| GET | `/` | Antarmuka Gradio untuk mencoba lewat browser |

`conf` = ambang keyakinan (0,05 sampai 0,95). Makin kecil, makin banyak barang terdeteksi tetapi makin sering keliru. CORS terbuka agar bisa diuji dari browser.

## Menjalankan di laptop
Butuh Python 3.10 atau lebih baru.
```bash
python -m venv .venv
.venv/Scripts/activate          # Windows; Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
python app.py                   # antarmuka di http://localhost:7860
```
Contoh panggilan:
```bash
curl -F "file=@foto_rak.jpg" "http://localhost:7860/predict?conf=0.5"
```

## Struktur
```
app.py                       Gradio + FastAPI (cocok untuk Hugging Face Space)
service/api.py               rute /health, /predict, /predict/image
service/inference.py         pemuatan model ONNX, pra-pemrosesan, NMS, penghitungan per SKU
models/warung_yolo11s_best.onnx   bobot model terlatih
requirements.txt
.github/workflows/           sinkronisasi otomatis ke Hugging Face Space
```

## Cara kerja singkat
Gambar diubah ke ukuran model (letterbox), dijalankan lewat ONNX Runtime, hasil kotak disaring dengan NMS lintas kelas supaya satu barang tidak terhitung dua SKU, lalu dihitung per SKU.

## Keterbatasan
Hanya 8 SKU. Barang di luar daftar tidak dikenali oleh detektor ini; karena itu aplikasi menggabungkannya dengan model tim (`classifier-service`, sekitar 47 produk). Hasil jumlah adalah perkiraan dan selalu dikonfirmasi pengguna.

## Pemilik
Hafiz (tim A26-CS184).
