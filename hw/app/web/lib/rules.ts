/**
 * CoolerCheck business rules (R1–R4, G1–G4, G6, G8–G10) — single source of truth.
 * Pure module: no database, no I/O.
 */

export type Status = 'OK' | 'WARN' | 'ALERT' | 'INVALID';

/** Higher = worse. INVALID > ALERT > WARN > OK. */
export const STATUS_RANK: Readonly<Record<Status, number>> = {
  OK: 0,
  WARN: 1,
  ALERT: 2,
  INVALID: 3,
};

const MODE: 0 | 1 = process.env.BUG_MODE?.trim() === '1' ? 1 : 0;

// ---- R1–R4 ----
export const STOCK_OK_MIN = 20;
export const STOCK_WARN_MIN = 10;
export const MAX_TOTAL_VALID = 45;

const effectiveStockOkMin = STOCK_OK_MIN + MODE;
const effectiveMaxTotalValid = MAX_TOTAL_VALID - MODE;

export interface Counts {
  cola: number;
  fanta: number;
  sprite: number;
}

function worse(a: Status, b: Status): Status {
  return STATUS_RANK[a] >= STATUS_RANK[b] ? a : b;
}

export function computeStatus({ cola, fanta, sprite }: Counts): Status {
  const t = cola + fanta + sprite;
  const n = Math.min(cola, fanta, sprite);
  if (t === 0 || t > effectiveMaxTotalValid) return 'INVALID';
  let s: Status = t >= effectiveStockOkMin ? 'OK' : t >= STOCK_WARN_MIN ? 'WARN' : 'ALERT';
  if (n === 0) s = worse(s, 'ALERT');
  else if (n <= 2) s = worse(s, 'WARN');
  return s;
}

// ---- G1–G3 ----
export const MAX_BATCH = 30;
export const MAX_URGENT_BATCH = 5;
export const MAX_FILE_BYTES = 5 * 1024 * 1024;

export type BatchResult =
  | { ok: true }
  | { ok: false; code: 'G1' | 'G2' | 'G3'; message: string };

export function validateBatch(files: { name: string; size: number }[], urgent: boolean): BatchResult {
  const n = files.length;
  if (n < 1 || n > MAX_BATCH) {
    return { ok: false, code: 'G1', message: `จำนวนไฟล์ต้องอยู่ระหว่าง 1–${MAX_BATCH}` };
  }
  for (const f of files) {
    if (!/\.(jpe?g|png)$/i.test(f.name)) {
      return { ok: false, code: 'G2', message: `ไฟล์ ${f.name} ต้องเป็น .jpg .jpeg หรือ .png` };
    }
    if (f.size > MAX_FILE_BYTES) {
      return { ok: false, code: 'G2', message: `ไฟล์ ${f.name} ใหญ่เกิน ${MAX_FILE_BYTES} ไบต์` };
    }
  }
  if (urgent && n > MAX_URGENT_BATCH) {
    return { ok: false, code: 'G3', message: `ชุดด่วนมีได้ไม่เกิน ${MAX_URGENT_BATCH} รูป` };
  }
  return { ok: true };
}

// ---- G6 ----
export const MAX_NORMAL_QUEUE = 200;
const effectiveMaxNormalQueue = MAX_NORMAL_QUEUE - MODE;

export type AdmitResult = { ok: true } | { ok: false; retryAfter: number };

export function admitNormalBatch(P: number, n: number): AdmitResult {
  if (P + n <= effectiveMaxNormalQueue) return { ok: true };
  const over = Math.max(0, P + n - MAX_NORMAL_QUEUE);
  return { ok: false, retryAfter: Math.max(60, Math.ceil(over / 8) * 60) };
}

// ---- G4 ----
export function nextPickUrgent(s: {
  urgentWaiting: boolean;
  normalWaiting: boolean;
  streak: number;
}): boolean {
  return s.urgentWaiting && (s.streak < 4 || !s.normalWaiting);
}

// ---- G5 attempts limit ----
export const MAX_ATTEMPTS = 3;

// ---- G8 ----
export function validateReason(s: string): boolean {
  return [...s.trim()].length >= 10;
}

// ---- G9 / G10 ----
/** OK rate in tenths of a percent, half-up, integer arithmetic. null when no denominator. */
export function okRateTenths(ok: number, warn: number, alert: number): number | null {
  const d = ok + warn + alert;
  if (d === 0) return null;
  return Math.floor((2 * ok * 1000 + d) / (2 * d));
}

export function formatOkRate(t: number | null): string {
  return t === null ? 'NA' : (t / 10).toFixed(1);
}

export const RED_BELOW_TENTHS = 600;
export function isRed(t: number | null): boolean {
  return t !== null && t < RED_BELOW_TENTHS;
}

// ---- G7 ----
export function bangkokDate(d: Date): string {
  return new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Bangkok',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(d);
}
