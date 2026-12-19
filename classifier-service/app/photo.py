"""Pengenal foto kemasan milik tim (bukan API pihak ketiga).

Cara kerja: foto diubah jadi vektor oleh model dasar (ONNX), lalu dibandingkan dengan galeri foto produk Toko Dede.
Kelas dengan kemiripan tertinggi menang. Bila kemiripannya rendah atau hampir seri dengan kelas lain, hasilnya
ditandai "tidak yakin" dan pengguna diminta memeriksa, bukan ditebak.
"""
import io
import json
import os
from pathlib import Path

import numpy as np
from PIL import Image

from app.photo_prep import to_array

PHOTO_DIR = Path(os.environ.get("PHOTO_MODEL_DIR", Path(__file__).parent.parent / "model" / "photo"))
LABELS_PATH = Path(__file__).parent.parent / "photo" / "labels.json"


def view_boxes(size: tuple[int, int]) -> list[tuple[int, int, int, int]]:
    """Foto utuh + 4 sudut dan tengah (60%) + 4 kuadran (50%)."""
    w, h = size
    boxes = [(0, 0, w, h)]
    for f in (0.6,):
        bw, bh = int(w * f), int(h * f)
        boxes += [(x, y, x + bw, y + bh) for x in (0, w - bw) for y in (0, h - bh)]
        boxes.append(((w - bw) // 2, (h - bh) // 2, (w + bw) // 2, (h + bh) // 2))
    bw, bh = w // 2, h // 2
    boxes += [(x, y, x + bw, y + bh) for x in (0, w - bw) for y in (0, h - bh)]
    return boxes


def overlap(a: tuple, b: tuple) -> float:
    """Luas irisan dibagi luas kotak yang lebih kecil."""
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    return w * h / min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))


# Jumlah jendela maksimal per foto. Makin kecil makin cepat (hosting lemah), tetapi hitungan jumlah makin kasar.
MAX_WINDOWS = int(os.environ.get("PHOTO_MAX_WINDOWS", "48"))


def count_windows(size: tuple[int, int]) -> list[tuple[int, int, int, int]]:
    """Jendela geser dua ukuran (tinggi 40% dan 28% sisi pendek foto, rasio 0,8) untuk menghitung barang sejenis.
    shortcut: hanya cocok untuk barang yang tingginya sekitar 25-40% foto; barang lebih kecil/besar terhitung kurang tepat."""
    w, h = size
    base = min(w, h)
    out: list[tuple[int, int, int, int]] = []
    for stride in (0.7, 0.9, 1.1):
        out = []
        for hs in (0.4, 0.28):
            win_h = int(hs * base)
            win_w = int(win_h * 0.8)
            if win_h < 32 or win_w >= w or win_h > h:
                continue
            for y in range(0, h - win_h + 1, max(1, int(win_h * stride))):
                for x in range(0, w - win_w + 1, max(1, int(win_w * stride))):
                    out.append((x, y, x + win_w, y + win_h))
        if len(out) <= MAX_WINDOWS:
            return out
    return out[:MAX_WINDOWS]


class PhotoModel:
    def __init__(self, folder: Path = PHOTO_DIR):
        import onnxruntime as ort

        self.meta = json.loads((folder / "meta.json").read_text(encoding="utf8"))
        gallery = np.load(folder / "gallery.npz")
        self.emb = gallery["emb"].astype(np.float32)
        self.lab = gallery["lab"]
        self.classes = self.meta["classes"]
        self.labels = json.loads(LABELS_PATH.read_text(encoding="utf8"))
        names = Path(os.environ.get("PHOTO_FEEDBACK_DIR", Path(__file__).parent.parent / "feedback")) / "names.json"
        if names.exists():
            self.labels.update(json.loads(names.read_text(encoding="utf8")))
        self.family = self.meta["family"]
        self.t = self.meta["thresholds"]
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = int(os.environ.get("PHOTO_THREADS", min(4, os.cpu_count() or 2)))
        self.session = ort.InferenceSession(str(folder / "backbone.onnx"), opts, providers=["CPUExecutionProvider"])

    def predict_meta(self) -> dict:
        return {"model": {"backbone": self.meta["backbone"], "gallery_size": int(len(self.lab)), "classes": len(self.classes), "eval": self.meta.get("eval")}}

    def embed(self, images: list[Image.Image]) -> np.ndarray:
        batch = np.stack([to_array(i, self.family) for i in images])
        return self.session.run(None, {"image": batch})[0]

    def info(self, cls: str) -> dict:
        label = self.labels.get(cls) or {}
        return {"class": cls, "display_name": label.get("display", cls), "catalog_name": label.get("catalog")}

    def rank(self, vec: np.ndarray) -> list[tuple[str, float]]:
        sims = self.emb @ vec
        best = {}
        for c in np.unique(self.lab):
            best[c] = float(sims[self.lab == c].max())
        return sorted(((self.classes[c], s) for c, s in best.items()), key=lambda x: -x[1])

    def rank_views(self, vecs: np.ndarray) -> tuple[list[tuple[str, float]], int]:
        """Peringkat kelas dari beberapa potongan foto: tiap kelas memakai potongan yang paling mirip.
        Mengembalikan juga indeks potongan pemenang untuk kelas teratas."""
        sims = vecs @ self.emb.T  # (potongan, galeri)
        best = {c: sims[:, self.lab == c].max(axis=1) for c in np.unique(self.lab)}
        ranked = sorted(((self.classes[c], float(v.max())) for c, v in best.items()), key=lambda x: -x[1])
        top = self.classes.index(ranked[0][0])
        return ranked, int(best[top].argmax())

    def judge(self, ranked: list[tuple[str, float]]) -> dict:
        (top, s1), (_, s2) = ranked[0], ranked[1]
        margin = s1 - s2
        if s1 >= self.t["sure_sim"] and margin >= self.t["sure_margin"]:
            level = "yakin"
        elif s1 >= self.t["maybe_sim"]:
            level = "periksa"
        else:
            level = "tidak_dikenal"
        return {
            **self.info(top),
            "similarity": round(s1, 4),
            "margin": round(margin, 4),
            "level": level,
            "candidates": [{**self.info(c), "similarity": round(s, 4)} for c, s in ranked[:3]],
        }

    def count(self, image: Image.Image, cls: str) -> dict:
        """Perkiraan jumlah barang kelas `cls` di foto: jendela yang paling mirip, tumpang-tindih digabung.
        shortcut: perkiraan kasar (uji simulasi: tepat 4 dari 5 foto, meleset paling banyak 1), pengguna selalu diminta memastikan."""
        wins = count_windows(image.size)
        if not wins:
            return {"n": 1, "boxes": []}
        vecs = self.embed([image.crop(w) for w in wins])
        gallery = self.emb[self.lab == self.classes.index(cls)]
        sims = (vecs @ gallery.T).max(axis=1)
        floor = max(0.6, 0.95 * float(sims.max()))
        kept: list[int] = []
        for j in np.argsort(-sims):
            if sims[j] < floor:
                break
            if all(overlap(wins[j], wins[k]) < 0.35 for k in kept):
                kept.append(int(j))
        return {"n": max(1, len(kept)), "boxes": [list(wins[j]) for j in kept]}

    def predict(self, image: Image.Image, boxes: list[list[float]] | None = None, whole: bool = True, count: bool = False) -> dict:
        """Satu foto utuh, ditambah satu hasil untuk tiap kotak (hasil potongan dari detektor).
        whole=False: lewati foto utuh (hanya kotak). count=True: sertakan perkiraan jumlah barang teratas."""
        crops = []
        for x1, y1, x2, y2 in boxes or []:
            w, h = image.size
            pad = 0.04
            box = (max(0, x1 - pad * w), max(0, y1 - pad * h), min(w, x2 + pad * w), min(h, y2 + pad * h))
            crops.append(image.crop(tuple(int(v) for v in box)))
        views = view_boxes(image.size) if whole else []
        pieces = [image.crop(v) for v in views] + crops
        vecs = self.embed(pieces) if pieces else []
        result: dict = {"boxes": [self.judge(self.rank(v)) for v in vecs[len(views):]]}
        if whole:
            # Foto utuh dinilai dari beberapa potongan, supaya barang yang kecil (foto agak jauh) tetap terbaca.
            ranked, win = self.rank_views(vecs[: len(views)])
            top = self.judge(ranked)
            if views[win] != (0, 0, *image.size):
                top["box"] = list(views[win])
            if count and top["level"] != "tidak_dikenal":
                top["count"] = self.count(image, ranked[0][0])
            result["whole"] = top
        return {
            **result,
            **self.predict_meta(),
        }


def open_image(data: bytes) -> Image.Image:
    try:
        return Image.open(io.BytesIO(data))
    except Exception as exc:
        raise ValueError("Berkas bukan gambar yang valid") from exc
