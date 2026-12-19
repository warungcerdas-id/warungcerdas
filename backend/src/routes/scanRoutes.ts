import express, { Router } from 'express';
import { authenticate } from '../middlewares/auth.js';
import { boxesQuery, dedupeDetections, fuse, type FriendDetection, type OwnJudgement } from '../utils/scanFusion.js';

const router = Router();

// Detektor foto (YOLO11s, 8 produk) milik Hafiz, jalan di Hugging Face Space (AI_VISION_URL). Frontend tidak memanggilnya langsung:
// semua lewat backend supaya hanya pemilik yang sudah login yang bisa memakainya.
const OWN_URL = (process.env.AI_SERVICE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '');
const VISION_URL = (process.env.AI_VISION_URL || 'https://ali1618-warungcerdas-sku-detector.hf.space').replace(/\/$/, '');
// Kunci internal tidak dikirim ke layanan luar.
const visionHeaders = (extra: Record<string, string> = {}) => extra;
// Ambang keyakinan model (0-1). Bawaan layanan 0,60 melewatkan banyak foto yang sebenarnya benar; 0,50 dipakai bersama model tim sebagai pemeriksa kedua.
const VISION_CONF = Number(process.env.AI_VISION_CONF) || 0.5;
const VISION_TIMEOUT_MS = 40_000; // Space yang tidur bisa butuh 20-30 detik untuk bangun.

const unavailable = (res: express.Response) =>
  res.status(503).json({
    success: false,
    error_code: 'AI_UNAVAILABLE',
    message:
      'Layanan hitung foto sedang bersiap atau tidak bisa dihubungi. Coba lagi beberapa detik lagi, atau isi manual.',
  });

router.use(authenticate);

// Membangunkan Space yang tidur selagi pengguna memilih foto.
router.get('/health', async (_req, res) => {
  // Ikut membangunkan model foto tim (tidak ditunggu).
  fetch(`${OWN_URL}/photo/health`, { headers: ownHeaders(), signal: AbortSignal.timeout(VISION_TIMEOUT_MS) }).catch(() => {});
  try {
    const upstream = await fetch(`${VISION_URL}/health`, {
      headers: visionHeaders(),
      signal: AbortSignal.timeout(VISION_TIMEOUT_MS),
    });
    const body = (await upstream.json()) as { status?: string; model_loaded?: boolean };
    return res.status(200).json({
      success: true,
      message: 'Layanan hitung foto dicek',
      data: { ready: upstream.ok && body.model_loaded === true },
    });
  } catch {
    return unavailable(res);
  }
});

const OWN_TIMEOUT_MS = 30_000;
const ownHeaders = (extra: Record<string, string> = {}) => ({ ...extra, 'X-Internal-API-Key': process.env.AI_API_KEY || '' });

async function callDetector(contentType: string, body: Buffer) {
  try {
    const upstream = await fetch(`${VISION_URL}/predict?conf=${VISION_CONF}`, {
      method: 'POST',
      headers: visionHeaders({ 'content-type': contentType }),
      body: new Uint8Array(body),
      signal: AbortSignal.timeout(VISION_TIMEOUT_MS),
    });
    if (upstream.status === 400 || upstream.status === 413 || upstream.status === 422) {
      const detail = (await upstream.json().catch(() => ({}))) as { detail?: unknown };
      return { status: 'invalid' as const, message: typeof detail.detail === 'string' ? detail.detail : null };
    }
    if (!upstream.ok) return { status: 'down' as const };
    return { status: 'ok' as const, data: (await upstream.json()) as Record<string, unknown> };
  } catch {
    return { status: 'down' as const };
  }
}

interface OwnResult { whole?: OwnJudgement; boxes: OwnJudgement[] }

async function callOwn(contentType: string, body: Buffer, opts: { boxes?: string; whole?: boolean; count?: boolean }) {
  try {
    const query = new URLSearchParams({ boxes: opts.boxes ?? '', whole: String(opts.whole ?? true), count: String(opts.count ?? false) });
    const upstream = await fetch(`${OWN_URL}/photo/predict?${query}`, {
      method: 'POST',
      headers: ownHeaders({ 'content-type': contentType }),
      body: new Uint8Array(body),
      signal: AbortSignal.timeout(OWN_TIMEOUT_MS),
    });
    if (!upstream.ok) return null;
    return (await upstream.json()) as OwnResult;
  } catch {
    return null;
  }
}

// Foto diteruskan apa adanya (multipart, field "file") ke dua pengenal, lalu hasilnya digabung.
router.post('/', express.raw({ type: () => true, limit: '16mb' }), async (req, res) => {
  const contentType = req.headers['content-type'] ?? '';
  if (!contentType.startsWith('multipart/form-data') || !Buffer.isBuffer(req.body) || !req.body.length) {
    return res.status(400).json({
      success: false,
      error_code: 'VALIDATION_ERROR',
      message: 'Kirim foto sebagai multipart/form-data dengan field "file"',
    });
  }

  // Detektor (server jauh, ±3 dtk) dan model tim (foto utuh + hitung) berjalan bersamaan; kotak detektor dinilai sesudahnya.
  const t0 = Date.now();
  const timing: Record<string, number> = {};
  const timed = async <T,>(name: string, job: Promise<T>) => { const r = await job; timing[name] = Date.now() - t0; return r; };
  const [detector, ownWhole] = await Promise.all([
    timed('detektor_ms', callDetector(contentType, req.body)),
    timed('model_tim_ms', callOwn(contentType, req.body, { count: true })),
  ]);
  if (detector.status === 'invalid') {
    return res.status(400).json({
      success: false,
      error_code: 'VALIDATION_ERROR',
      message: detector.message ?? 'Foto tidak bisa diproses. Pakai foto JPG/PNG/WebP/HEIC maksimal 15 MB.',
    });
  }

  const detections = detector.status === 'ok' ? dedupeDetections((detector.data.detections as FriendDetection[] | undefined) ?? []) : null;
  const tBoxes = Date.now();
  const ownBoxes = ownWhole && detections?.length ? await callOwn(contentType, req.body, { boxes: boxesQuery(detections), whole: false }) : null;
  timing.kotak_ms = Date.now() - tBoxes;
  timing.total_ms = Date.now() - t0;
  const own = ownWhole?.whole ? { whole: ownWhole.whole, boxes: ownBoxes?.boxes ?? [] } : null;
  if (detections === null && own === null) return unavailable(res);

  const { items, notice } = fuse({ detections, own });
  const friend = detector.status === 'ok' ? detector.data : {};
  return res.status(200).json({
    success: true,
    message: 'Foto berhasil dibaca',
    data: {
      total_items: items.reduce((sum, item) => sum + item.amount, 0),
      items,
      annotated_image_base64: friend.annotated_image_base64 ?? null,
      sources: { detektor: detections ? 'ok' : 'down', model_tim: own ? 'ok' : 'down' },
      timing,
      notice,
    },
  });
});

// Koreksi pengguna: foto + nama produk yang benar, disimpan oleh layanan AI untuk pelatihan ulang berkala.
router.post('/feedback', express.raw({ type: () => true, limit: '16mb' }), async (req, res) => {
  const contentType = req.headers['content-type'] ?? '';
  if (!contentType.startsWith('multipart/form-data') || !Buffer.isBuffer(req.body) || !req.body.length) {
    return res.status(400).json({ success: false, error_code: 'VALIDATION_ERROR', message: 'Kirim foto dan label sebagai multipart/form-data' });
  }
  try {
    const upstream = await fetch(`${OWN_URL}/photo/feedback`, {
      method: 'POST',
      headers: ownHeaders({ 'content-type': contentType }),
      body: new Uint8Array(req.body),
      signal: AbortSignal.timeout(OWN_TIMEOUT_MS),
    });
    if (upstream.status === 400 || upstream.status === 422) {
      return res.status(400).json({ success: false, error_code: 'VALIDATION_ERROR', message: 'Foto atau nama produk koreksi tidak valid' });
    }
    if (!upstream.ok) return unavailable(res);
    return res.status(201).json({ success: true, message: 'Koreksi diterima', data: await upstream.json() });
  } catch {
    return unavailable(res);
  }
});

export default router;
