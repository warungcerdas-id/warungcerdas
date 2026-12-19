"""Layanan AI milik tim (dilatih sendiri, tanpa API pihak ketiga): saran kategori & satuan dari nama produk,
dan pengenal foto kemasan (/photo/*).

Kontrak dengan backend: POST /predict  {"product_name": "..."}  ->  {category, unit, confidence, is_confident}
Bila AI_API_KEY diisi, header X-Internal-API-Key wajib sama.
"""
import csv
import hmac
import json
import os
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

import joblib
from fastapi import FastAPI, File, Form, Header, HTTPException, Query, UploadFile
from pydantic import BaseModel

from app.text import normalize

MODEL_PATH = Path(os.environ.get("MODEL_PATH", Path(__file__).parent.parent / "model" / "model.joblib"))
bundle = joblib.load(MODEL_PATH)

app = FastAPI(title="WarungCerdas - Saran Kategori & Satuan", version="1.0.0")


class PredictIn(BaseModel):
    product_name: str


class PredictOut(BaseModel):
    category: str
    unit: str
    confidence: float
    is_confident: bool
    category_confidence: float
    unit_confidence: float


@app.get("/health")
def health():
    return {"status": "ok", "model": bundle["config"], "confidence_threshold": bundle["threshold"]}


@app.post("/predict", response_model=PredictOut)
def predict(body: PredictIn, x_internal_api_key: str | None = Header(default=None)):
    key = os.environ.get("AI_API_KEY", "")
    if key and not hmac.compare_digest(key, x_internal_api_key or ""):
        raise HTTPException(status_code=401, detail="API key salah")
    text = normalize(body.product_name)
    if len(text) < 2:
        raise HTTPException(status_code=400, detail="product_name tidak boleh kosong")
    out = {}
    for target in ("kategori", "satuan"):
        model = bundle[target]
        proba = model.predict_proba([text])[0]
        i = int(proba.argmax())
        out[target] = (str(model.classes_[i]), float(proba[i]))
    conf = min(out["kategori"][1], out["satuan"][1])
    return PredictOut(
        category=out["kategori"][0], unit=out["satuan"][0], confidence=round(conf, 4),
        is_confident=conf >= bundle["threshold"],
        category_confidence=round(out["kategori"][1], 4), unit_confidence=round(out["satuan"][1], 4),
    )


# ---- Pengenal foto kemasan ----
FEEDBACK_DIR = Path(os.environ.get("PHOTO_FEEDBACK_DIR", Path(__file__).parent.parent / "feedback"))
MAX_PHOTO_BYTES = 15 * 1024 * 1024
_photo = {"model": None, "error": None}


def check_key(x_internal_api_key: str | None):
    key = os.environ.get("AI_API_KEY", "")
    if key and not hmac.compare_digest(key, x_internal_api_key or ""):
        raise HTTPException(status_code=401, detail="API key salah")


def photo_model():
    if _photo["model"] is None and _photo["error"] is None:
        try:
            from app.photo import PhotoModel

            _photo["model"] = PhotoModel()
        except Exception as exc:  # model belum dilatih / onnxruntime belum terpasang
            _photo["error"] = str(exc)
    if _photo["model"] is None:
        raise HTTPException(status_code=503, detail=f"Model foto belum tersedia: {_photo['error']}")
    return _photo["model"]


async def read_photo(file: UploadFile):
    from app.photo import open_image

    data = await file.read()
    if not data or len(data) > MAX_PHOTO_BYTES:
        raise HTTPException(status_code=400, detail="Foto kosong atau lebih dari 15 MB")
    try:
        return data, open_image(data)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/photo/health")
def photo_health():
    model = photo_model()
    return {"status": "ok", **model.predict_meta()}


@app.post("/photo/predict")
async def photo_predict(
    file: UploadFile = File(...),
    boxes: str = Query("", description="Kotak dari detektor: x1,y1,x2,y2;x1,y1,x2,y2"),
    whole: bool = Query(True, description="false = hanya menilai kotak, lewati foto utuh"),
    count: bool = Query(False, description="true = sertakan perkiraan jumlah barang teratas"),
    x_internal_api_key: str | None = Header(default=None),
):
    check_key(x_internal_api_key)
    model = photo_model()
    _, image = await read_photo(file)
    try:
        parsed = [[float(v) for v in part.split(",")] for part in boxes.split(";") if part.strip()]
        if any(len(b) != 4 for b in parsed):
            raise ValueError
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Format boxes salah") from exc
    return model.predict(image, parsed, whole=whole, count=count)


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:80]


ACTIONS = {"benar", "ganti", "hapus"}
LOG_HEADER = ["waktu", "file", "aksi", "kelas_benar", "label_dikirim", "tebakan_model", "dipakai_latih"]


def upgrade_log(log: Path) -> None:
    """Log versi lama (tanpa kolom aksi) diubah ke format baru; barisnya dipertahankan sebagai koreksi 'ganti'."""
    with open(log, newline="", encoding="utf8") as f:
        rows = list(csv.reader(f))
    if rows and rows[0] == LOG_HEADER:
        return
    old = rows[1:] if rows and rows[0][:2] == ["waktu", "file"] else rows
    upgraded = [LOG_HEADER] + [[r[0], r[1], "ganti", *r[2:5], "ya"] for r in old if len(r) >= 5]
    tmp = log.with_suffix(".csv.tmp")
    with open(tmp, "w", newline="", encoding="utf8") as f:
        csv.writer(f).writerows(upgraded)
    tmp.replace(log)


def parse_boxes(text: str, size: tuple[int, int]) -> list[tuple[int, int, int, int]]:
    boxes = []
    for part in filter(None, text.split(";")):
        try:
            x1, y1, x2, y2 = (int(float(v)) for v in part.split(","))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Format boxes salah") from exc
        x1, x2 = max(0, min(x1, x2)), min(size[0], max(x1, x2))
        y1, y2 = max(0, min(y1, y2)), min(size[1], max(y1, y2))
        if x2 - x1 >= 16 and y2 - y1 >= 16:
            boxes.append((x1, y1, x2, y2))
    return boxes


@app.post("/photo/feedback")
async def photo_feedback(
    file: UploadFile = File(...),
    label: str = Form(""),
    predicted: str = Form(""),
    action: str = Form("ganti"),
    boxes: str = Form(""),
    single: str = Form(""),
    x_internal_api_key: str | None = Header(default=None),
):
    """Rekam setiap tombol yang ditekan pengguna di layar foto (benar / ganti produk / hapus) sebagai bahan latih ulang.

    - benar, ganti: contoh bernama `label`. Disimpan ke feedback/<kelas>/ (ikut galeri saat photo/build_model.py --feedback).
      Bila ada kotak, tiap kotak dipotong; bila tidak ada kotak, foto utuh hanya dipakai kalau berisi satu barang (single=1),
      selain itu disimpan di feedback/_gabungan/ untuk dipotong manual (tidak ikut latih otomatis).
    - hapus: contoh negatif (bukan barang / salah deteksi), disimpan di feedback/_bukan_produk/ (tidak ikut latih otomatis).
    Semua kejadian dicatat di feedback/log.csv.
    """
    check_key(x_internal_api_key)
    if action not in ACTIONS:
        raise HTTPException(status_code=400, detail="action harus benar, ganti, atau hapus")
    data, image = await read_photo(file)
    label = label.strip()[:120]
    if action != "hapus" and not label:
        raise HTTPException(status_code=400, detail="label wajib diisi")
    labels = json.loads((Path(__file__).parent.parent / "photo" / "labels.json").read_text(encoding="utf8"))
    cls = next((k for k, v in labels.items() if isinstance(v, dict) and label.lower() in (v["display"].lower(), (v.get("catalog") or "").lower())), None)
    cls = cls or (slug(label) if label else "")

    crops = parse_boxes(boxes, image.size)
    stamp = f"{datetime.now(timezone.utc):%Y%m%d%H%M%S}_{uuid.uuid4().hex[:6]}"
    if action == "hapus":
        folder = "_bukan_produk"
    elif crops or single == "1":
        folder = cls
    else:
        folder = "_gabungan"
    target = FEEDBACK_DIR / folder
    target.mkdir(parents=True, exist_ok=True)
    saved = []
    if crops:
        rgb = image.convert("RGB")
        for n, box in enumerate(crops):
            name = f"{stamp}_{n}.jpg"
            rgb.crop(box).save(target / name, "JPEG", quality=92)
            saved.append(f"{folder}/{name}")
    else:
        name = f"{stamp}.jpg"
        (target / name).write_bytes(data)
        saved.append(f"{folder}/{name}")

    log = FEEDBACK_DIR / "log.csv"
    if log.exists():
        upgrade_log(log)
    with open(log, "a", newline="", encoding="utf8") as f:
        writer = csv.writer(f)
        if f.tell() == 0:
            writer.writerow(LOG_HEADER)
        for path in saved:
            writer.writerow([datetime.now(timezone.utc).isoformat(timespec="seconds"), path, action, cls, label, predicted, "ya" if folder == cls else "tidak"])
    if action != "hapus" and cls not in labels:
        names_path = FEEDBACK_DIR / "names.json"
        names = json.loads(names_path.read_text(encoding="utf8")) if names_path.exists() else {}
        names[cls] = {"display": label, "catalog": label}
        names_path.write_text(json.dumps(names, ensure_ascii=False, indent=1), encoding="utf8")
    return {"saved": True, "class": cls or None, "files": len(saved), "used_for_training": folder == cls}


def _warm():
    """Muat kedua model foto dan jalankan satu tebakan percobaan saat layanan menyala, supaya foto pertama tidak menunggu pemuatan.
    Berjalan di latar belakang; gagal tidak masalah (model dimuat saat dipakai)."""
    try:
        import io

        from PIL import Image

        buf = io.BytesIO()
        Image.new("RGB", (320, 240), (128, 128, 128)).save(buf, "JPEG")
        photo_model()
    except Exception:
        pass


if os.environ.get("WARM_MODELS", "0") == "1":  # bawaan mati: di hosting bersama, memuat dua model sekaligus saat menyala bisa membuat layanan time out
    import threading

    threading.Thread(target=_warm, daemon=True).start()
