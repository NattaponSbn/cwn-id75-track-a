/**
 * CoolerCheck Outbox Dispatcher (DESIGN §3 · §4 · §5.2–§5.4 · §6.3–§6.4).
 *
 * Runs inside the Next.js web process (started from instrumentation.ts) — there is no
 * separate dispatcher service. DISPATCH_CONCURRENCY workers (default 4) each loop:
 *   claim()   — one item, serialised by the dispatch_state row lock, order per G4 (rules.nextPickUrgent)
 *   process() — POST ${AI_BASE_URL}/v1/count, at most MAX_ATTEMPTS tries (G5), then final status via
 *               rules.computeStatus (or ERROR).
 * A reaper returns PROCESSING rows whose picked_at is older than 200 s back to QUEUED (seq kept).
 *
 * Every business threshold comes from lib/rules.ts; this file holds only transport timings.
 */
import { computeStatus, MAX_ATTEMPTS, nextPickUrgent } from './rules';
import { withTx } from './db';

const REQUEST_TIMEOUT_MS = 60_000;
const PAUSED_SLEEP_MS = 200;
const IDLE_SLEEP_MS = 150;
const ERROR_SLEEP_MS = 1_000;
const REAPER_EVERY_MS = 10_000;
const STUCK_AFTER_SECONDS = 200;
const ANSWER_MAX = 999; // DESIGN §5.3: answer counts are integers 0–999 (response schema, not a business rule)

export type ClaimedItem = {
  id: string;
  filename: string;
  urgent: boolean;
  seq: number;
  attempts: number;
};

export type Answer = { cola: number; fanta: number; sprite: number };

type DispatcherHandle = {
  started: true;
  stopped: boolean;
  workers: Promise<void>[];
  reaper: ReturnType<typeof setInterval>;
};

declare global {
  // eslint-disable-next-line no-var
  var __ccDispatcher: DispatcherHandle | undefined;
}

const sleep = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));

function envInt(name: string, fallback: number, min: number): number {
  const raw = process.env[name]?.trim();
  const v = raw ? Number(raw) : fallback;
  return Number.isInteger(v) && v >= min ? v : fallback;
}

function aiBaseUrl(): string {
  return (process.env.AI_BASE_URL?.trim() || 'http://nginx:8080').replace(/\/+$/, '');
}

function redact(msg: string): string {
  const key = process.env.AI_API_KEY;
  const s = msg.replace(/\bBearer\s+\S+/gi, 'Bearer [redacted]');
  return key ? s.split(key).join('[redacted]') : s;
}

function log(msg: string): void {
  console.error('[dispatcher]', redact(msg));
}

/** Postgres errors that mean "the item vanished underneath us" (e.g. /api/test/reset TRUNCATE). */
function isGoneError(e: unknown): boolean {
  const code = (e as { code?: string } | null)?.code;
  return code === '23503' /* foreign_key_violation */ || code === '40P01' /* deadlock with TRUNCATE */;
}

class ItemGone extends Error {
  constructor() {
    super('item no longer exists');
  }
}

class Paused extends Error {
  constructor() {
    super('dispatcher paused');
  }
}

// ---------------------------------------------------------------------------
// helpers exported for tests / other modules
// ---------------------------------------------------------------------------

/** NGINX $upstream_addr joins tries with ", " (and " : " across internal redirects) — keep the last one. */
export function lastUpstream(v: string | null): string | null {
  if (v == null) return null;
  const parts = v
    .split(/\s*,\s*|\s+:\s+/)
    .map((s) => s.trim())
    .filter(Boolean);
  return parts.length ? parts[parts.length - 1] : v.trim() || null;
}

function isCount(v: unknown): v is number {
  return typeof v === 'number' && Number.isInteger(v) && v >= 0 && v <= ANSWER_MAX;
}

/** Validates a 200 body: answer.cola/fanta/sprite are integers 0–999. Returns null when malformed. */
export function parseAnswer(body: unknown): Answer | null {
  if (!body || typeof body !== 'object') return null;
  const a = (body as { answer?: unknown }).answer;
  if (!a || typeof a !== 'object') return null;
  const { cola, fanta, sprite } = a as Record<string, unknown>;
  if (!isCount(cola) || !isCount(fanta) || !isCount(sprite)) return null;
  return { cola, fanta, sprite };
}

function mimeOf(filename: string): string {
  return /\.png$/i.test(filename) ? 'image/png' : 'image/jpeg';
}

// ---------------------------------------------------------------------------
// claim — DESIGN §6.3 (serialised by SELECT … FROM dispatch_state FOR UPDATE)
// ---------------------------------------------------------------------------

/** Returns the claimed item, null when nothing is queued, or 'paused'. */
export async function claim(): Promise<ClaimedItem | null | 'paused'> {
  try {
    return await withTx(async (c) => {
      const st = await c.query(
        'SELECT paused, seq_counter, urgent_streak FROM dispatch_state WHERE id = 1 FOR UPDATE',
      );
      const state = st.rows[0] as { paused: boolean; seq_counter: number; urgent_streak: number } | undefined;
      if (!state) return null;
      if (state.paused) throw new Paused(); // → ROLLBACK by withTx

      const w = await c.query(
        `SELECT EXISTS(SELECT 1 FROM items WHERE status = 'QUEUED' AND urgent = true)  AS urgent_waiting,
                EXISTS(SELECT 1 FROM items WHERE status = 'QUEUED' AND urgent = false) AS normal_waiting`,
      );
      const { urgent_waiting, normal_waiting } = w.rows[0] as { urgent_waiting: boolean; normal_waiting: boolean };
      if (!urgent_waiting && !normal_waiting) return null;

      const want = nextPickUrgent({
        urgentWaiting: urgent_waiting,
        normalWaiting: normal_waiting,
        streak: Number(state.urgent_streak),
      });

      const pick = await c.query(
        `SELECT id, filename, urgent, seq, attempts FROM items
          WHERE status = 'QUEUED' AND urgent = $1
          ORDER BY enqueue_no
          LIMIT 1 FOR UPDATE SKIP LOCKED`,
        [want],
      );
      const row = pick.rows[0] as
        | { id: string; filename: string; urgent: boolean; seq: number | null; attempts: number }
        | undefined;
      if (!row) return null;

      const upd = await c.query(
        `UPDATE items
            SET status = 'PROCESSING', seq = COALESCE(seq, $2::int + 1), picked_at = now()
          WHERE id = $1
        RETURNING seq`,
        [row.id, Number(state.seq_counter)],
      );
      // A reaped item keeps its seq, so the global counter only advances for a first pick (no gaps).
      const firstPick = row.seq == null;
      await c.query(
        `UPDATE dispatch_state
            SET seq_counter = seq_counter + $1::int,
                urgent_streak = CASE WHEN $2::boolean THEN urgent_streak + 1 ELSE 0 END
          WHERE id = 1`,
        [firstPick ? 1 : 0, want],
      );
      return {
        id: row.id,
        filename: row.filename,
        urgent: row.urgent,
        seq: Number((upd.rows[0] as { seq: number }).seq),
        attempts: Number(row.attempts),
      };
    });
  } catch (e) {
    if (e instanceof Paused) return 'paused';
    throw e;
  }
}

// ---------------------------------------------------------------------------
// process — DESIGN §6.4 (G5: at most MAX_ATTEMPTS sends, no 4th)
// ---------------------------------------------------------------------------

type SendResult = {
  ok: boolean;
  httpStatus: number; // 0 = timeout / connection failure
  requestId: string | null;
  upstream: string | null; // as received (may contain commas after failover)
  error: string | null;
  answer: Answer | null;
  raw: unknown;
  tSend: Date;
  tRecv: Date;
};

async function send(item: ClaimedItem, data: Buffer, attempt: number): Promise<SendResult> {
  const form = new FormData();
  form.set('file', new Blob([new Uint8Array(data)], { type: mimeOf(item.filename) }), item.filename);
  const tSend = new Date();
  try {
    const res = await fetch(`${aiBaseUrl()}/v1/count`, {
      method: 'POST',
      headers: {
        Authorization: `Bearer ${process.env.AI_API_KEY ?? ''}`,
        'X-Attempt': String(attempt),
        'X-Item-Id': item.id,
      },
      body: form,
      signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
    });
    const requestId = res.headers.get('x-request-id');
    const upstream = res.headers.get('x-upstream');
    const text = await res.text();
    const tRecv = new Date();
    const base = { httpStatus: res.status, requestId, upstream, tSend, tRecv };
    if (res.status !== 200) {
      return { ...base, ok: false, error: `HTTP ${res.status}`, answer: null, raw: null };
    }
    let body: unknown;
    try {
      body = JSON.parse(text);
    } catch {
      return { ...base, ok: false, error: 'invalid JSON body', answer: null, raw: null };
    }
    const answer = parseAnswer(body);
    if (!answer) return { ...base, ok: false, error: 'invalid answer schema', answer: null, raw: null };
    const raw = (body as { raw?: unknown }).raw ?? null;
    return { ...base, ok: true, error: null, answer, raw };
  } catch (e) {
    const name = (e as { name?: string } | null)?.name;
    const timedOut = name === 'TimeoutError' || name === 'AbortError';
    const msg = timedOut
      ? `timeout ${REQUEST_TIMEOUT_MS / 1000}s`
      : `network error: ${String((e as { cause?: { code?: string } })?.cause?.code ?? (e as Error)?.message ?? e)}`;
    return {
      ok: false,
      httpStatus: 0,
      requestId: null,
      upstream: null,
      error: msg,
      answer: null,
      raw: null,
      tSend,
      tRecv: new Date(),
    };
  }
}

async function loadBlob(id: string): Promise<Buffer | null> {
  return withTx(async (c) => {
    const r = await c.query('SELECT data FROM item_blobs WHERE item_id = $1', [id]);
    const row = r.rows[0] as { data: Buffer } | undefined;
    return row ? row.data : null;
  });
}

async function markAttempt(id: string, attempt: number): Promise<void> {
  await withTx(async (c) => {
    const r = await c.query(
      `UPDATE items SET attempts = $2 WHERE id = $1 AND status = 'PROCESSING'`,
      [id, attempt],
    );
    if (!r.rowCount) throw new ItemGone();
  });
}

async function recordAttempt(id: string, attempt: number, r: SendResult): Promise<void> {
  await withTx(async (c) => {
    await c.query(
      `INSERT INTO attempts (item_id, attempt_no, upstream, request_id, http_status, ok, t_send, t_recv, error)
       VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)`,
      [id, attempt, r.upstream, r.requestId, r.httpStatus, r.ok, r.tSend, r.tRecv, r.error],
    );
  });
}

async function finishOk(id: string, r: SendResult): Promise<void> {
  const a = r.answer!;
  const status = computeStatus(a);
  await withTx(async (c) => {
    await c.query(
      `UPDATE items
          SET status = $2,
              original_status = COALESCE(original_status, $2),
              cola = $3, fanta = $4, sprite = $5,
              raw = $6::jsonb,
              request_id = $7,
              upstream = $8,
              error = NULL,
              finished_at = now()
        WHERE id = $1 AND status = 'PROCESSING'`,
      [id, status, a.cola, a.fanta, a.sprite, JSON.stringify(r.raw), r.requestId, lastUpstream(r.upstream)],
    );
  });
}

async function finishError(id: string, error: string, r: SendResult | null): Promise<void> {
  await withTx(async (c) => {
    await c.query(
      `UPDATE items
          SET status = 'ERROR',
              error = $2,
              request_id = COALESCE($3, request_id),
              upstream = COALESCE($4, upstream),
              finished_at = now()
        WHERE id = $1 AND status = 'PROCESSING'`,
      [id, error, r?.requestId ?? null, lastUpstream(r?.upstream ?? null)],
    );
  });
}

/** Sends one claimed item until success or MAX_ATTEMPTS failures. Items deleted meanwhile are skipped quietly. */
export async function processItem(item: ClaimedItem): Promise<void> {
  try {
    const data = await loadBlob(item.id);
    if (!data) {
      // Blob gone: either the item was reset away (UPDATE hits 0 rows) or the row is broken.
      await finishError(item.id, 'image data missing', null);
      return;
    }
    // A reaped item continues its attempt count so there is never a 4th send.
    let last: SendResult | null = null;
    for (let attempt = item.attempts + 1; attempt <= MAX_ATTEMPTS; attempt++) {
      await markAttempt(item.id, attempt);
      const r = await send(item, data, attempt);
      last = r;
      await recordAttempt(item.id, attempt, r);
      if (r.ok) {
        await finishOk(item.id, r);
        return;
      }
    }
    await finishError(item.id, last?.error ?? `failed ${MAX_ATTEMPTS} attempts`, last);
  } catch (e) {
    if (e instanceof ItemGone || isGoneError(e)) return; // removed by /api/test/reset — skip silently
    throw e;
  }
}

// ---------------------------------------------------------------------------
// reaper + workers
// ---------------------------------------------------------------------------

export async function reap(): Promise<number> {
  return withTx(async (c) => {
    const r = await c.query(
      `UPDATE items SET status = 'QUEUED', picked_at = NULL
        WHERE status = 'PROCESSING' AND picked_at < now() - make_interval(secs => $1)`,
      [STUCK_AFTER_SECONDS],
    );
    return r.rowCount ?? 0;
  });
}

async function workerLoop(n: number, h: DispatcherHandle): Promise<void> {
  while (!h.stopped) {
    try {
      const item = await claim();
      if (item === 'paused') {
        await sleep(PAUSED_SLEEP_MS);
      } else if (!item) {
        await sleep(IDLE_SLEEP_MS);
      } else {
        await processItem(item);
      }
    } catch (e) {
      log(`worker ${n}: ${(e as Error)?.message ?? String(e)}`);
      await sleep(ERROR_SLEEP_MS);
    }
  }
}

/** Idempotent: a second call (hot reload, multiple route bundles) reuses the running dispatcher. */
export function start(): void {
  if (globalThis.__ccDispatcher) return;
  const concurrency = envInt('DISPATCH_CONCURRENCY', 4, 1);
  const handle: DispatcherHandle = {
    started: true,
    stopped: false,
    workers: [],
    reaper: setInterval(() => {
      reap()
        .then((k) => {
          if (k > 0) log(`reaper returned ${k} stuck item(s) to QUEUED`);
        })
        .catch((e) => log(`reaper: ${(e as Error)?.message ?? String(e)}`));
    }, REAPER_EVERY_MS),
  };
  handle.reaper.unref?.();
  globalThis.__ccDispatcher = handle;
  for (let i = 0; i < concurrency; i++) handle.workers.push(workerLoop(i + 1, handle));
  console.log(`[dispatcher] started ${concurrency} worker(s) → ${aiBaseUrl()}/v1/count`);
}

/** Stops the loops (used by tests / graceful shutdown). In-flight items finish their current attempt. */
export async function stop(): Promise<void> {
  const h = globalThis.__ccDispatcher;
  if (!h) return;
  h.stopped = true;
  clearInterval(h.reaper);
  await Promise.allSettled(h.workers);
  globalThis.__ccDispatcher = undefined;
}
