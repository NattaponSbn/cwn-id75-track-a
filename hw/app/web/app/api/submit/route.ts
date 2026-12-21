// POST /api/submit — staff submits a batch of 1–30 photos (FR-03 · FR-04 · FR-19)
// G1 G2 G3 are checked before touching the database; G6 is checked inside the same
// transaction that inserts the batch (advisory lock 6), so a batch is all-or-nothing.
// All numeric limits live in lib/rules.ts — this file holds none of them.
import { NextResponse, type NextRequest } from 'next/server';
import { requireUser, canSubmit } from '@/lib/access';
import { withTx } from '@/lib/db';
import { admitNormalBatch, validateBatch } from '@/lib/rules';

export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';

const NO_STORE = { 'Cache-Control': 'no-store' };
const G6_LOCK_KEY = 6;

function json(body: unknown, status: number, headers: Record<string, string> = {}) {
  return NextResponse.json(body, { status, headers: { ...NO_STORE, ...headers } });
}

function isUrgent(v: FormDataEntryValue | null): boolean {
  if (typeof v !== 'string') return false;
  const s = v.trim().toLowerCase();
  return s === 'true' || s === 'on' || s === '1';
}

type Outcome = { kind: 'created'; batchId: string } | { kind: 'full'; retryAfter: number };

export async function POST(req: NextRequest) {
  const auth = await requireUser(req, canSubmit);
  if (auth.response) return auth.response;
  const user = auth.user;
  const unit = user.unit;
  if (unit !== 'U1' && unit !== 'U2') return json({ error: 'Forbidden' }, 403);

  let form: FormData;
  try {
    form = await req.formData();
  } catch {
    return json({ error: 'รูปแบบคำขอไม่ถูกต้อง (ต้องเป็น multipart/form-data)' }, 400);
  }

  // An empty <input type=file> posts one nameless 0-byte part — ignore it so G1 sees n = 0.
  const files = form
    .getAll('files')
    .filter((v): v is File => typeof v !== 'string')
    .filter((f) => !(f.name === '' && f.size === 0));
  const urgent = isUrgent(form.get('urgent'));

  // G1 · G2 · G3 (before any row is written)
  const check = validateBatch(
    files.map((f) => ({ name: f.name, size: f.size })),
    urgent,
  );
  if (!check.ok) return json({ error: check.message, code: check.code }, 422);

  const blobs = await Promise.all(files.map(async (f) => Buffer.from(await f.arrayBuffer())));
  const n = files.length;

  try {
    const out = await withTx<Outcome>(async (c) => {
      // G6 · normal batches only; urgent batches skip the count entirely.
      if (!urgent) {
        await c.query('SELECT pg_advisory_xact_lock($1)', [G6_LOCK_KEY]);
        const r = await c.query<{ p: number }>(
          `SELECT count(*)::int AS p FROM items
            WHERE urgent = false AND status IN ('QUEUED','PROCESSING')`,
        );
        const admit = admitNormalBatch(r.rows[0].p, n);
        if (!admit.ok) return { kind: 'full', retryAfter: admit.retryAfter };
      }

      const b = await c.query<{ id: string }>(
        `INSERT INTO batches (user_id, unit, urgent, size) VALUES ($1, $2, $3, $4) RETURNING id`,
        [user.id, unit, urgent, n],
      );
      const batchId = b.rows[0].id;

      // One row per photo, inserted in position order so enqueue_no follows the batch order.
      for (let i = 0; i < n; i++) {
        const it = await c.query<{ id: string }>(
          `INSERT INTO items (batch_id, position, unit, filename, size_bytes, urgent, status, submitted_date)
           VALUES ($1, $2, $3, $4, $5, $6, 'QUEUED', (now() AT TIME ZONE 'Asia/Bangkok')::date)
           RETURNING id`,
          [batchId, i + 1, unit, files[i].name, files[i].size, urgent],
        );
        await c.query(`INSERT INTO item_blobs (item_id, data) VALUES ($1, $2)`, [it.rows[0].id, blobs[i]]);
      }
      return { kind: 'created', batchId };
    });

    if (out.kind === 'full') {
      return json(
        { error: `คิวเต็ม กรุณาส่งใหม่ในอีก ${out.retryAfter} วินาที`, retryAfter: out.retryAfter },
        429,
        { 'Retry-After': String(out.retryAfter) },
      );
    }
    return json({ batchId: out.batchId, count: n, urgent }, 201);
  } catch (e) {
    console.error('[api/submit]', e);
    return json({ error: 'บันทึกไม่สำเร็จ กรุณาลองใหม่' }, 500);
  }
}
