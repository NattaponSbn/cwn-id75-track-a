import { describe, expect, it } from 'vitest';
import {
  admitNormalBatch, bangkokDate, computeStatus, formatOkRate, isRed, nextPickUrgent,
  okRateTenths, STATUS_RANK, validateBatch, validateReason, type Status,
} from '../lib/rules';

const f = (name: string, size = 1000) => ({ name, size });
const many = (n: number) => Array.from({ length: n }, (_, i) => f(`a${i}.jpg`));

describe('R1–R4 boundary table', () => {
  const rows: [number, number, number, Status][] = [
    [7, 6, 6, 'WARN'], [8, 6, 6, 'OK'], [9, 6, 6, 'OK'],
    [3, 3, 3, 'ALERT'], [4, 3, 3, 'WARN'], [5, 3, 3, 'WARN'],
    [12, 12, 0, 'ALERT'], [12, 12, 1, 'WARN'], [12, 12, 2, 'WARN'],
    [12, 12, 3, 'OK'], [12, 12, 4, 'OK'],
    [20, 18, 6, 'OK'], [20, 19, 6, 'OK'], [20, 20, 6, 'INVALID'],
    [0, 0, 0, 'INVALID'], [1, 0, 0, 'ALERT'], [1, 1, 0, 'ALERT'],
    [30, 15, 1, 'INVALID'], [8, 8, 8, 'OK'],
  ];
  it.each(rows)('a%i_f%i_s%i → %s', (a, fa, s, exp) => {
    expect(computeStatus({ cola: a, fanta: fa, sprite: s })).toBe(exp);
  });
  it('rank', () => {
    expect(STATUS_RANK.INVALID).toBeGreaterThan(STATUS_RANK.ALERT);
    expect(STATUS_RANK.ALERT).toBeGreaterThan(STATUS_RANK.WARN);
    expect(STATUS_RANK.WARN).toBeGreaterThan(STATUS_RANK.OK);
  });
});

describe('G1–G3', () => {
  it('G1', () => {
    expect(validateBatch([], false)).toMatchObject({ ok: false, code: 'G1' });
    expect(validateBatch(many(1), false).ok).toBe(true);
    expect(validateBatch(many(30), false).ok).toBe(true);
    expect(validateBatch(many(31), false)).toMatchObject({ ok: false, code: 'G1' });
  });
  it('G2', () => {
    expect(validateBatch([f('a.JPG', 5242880)], false).ok).toBe(true);
    expect(validateBatch([f('a.png', 5242881)], false)).toMatchObject({ ok: false, code: 'G2' });
    expect(validateBatch([f('a.gif')], false)).toMatchObject({ ok: false, code: 'G2' });
    expect(validateBatch([f('a.JpEg')], false).ok).toBe(true);
  });
  it('G3', () => {
    expect(validateBatch(many(5), true).ok).toBe(true);
    expect(validateBatch(many(6), true)).toMatchObject({ ok: false, code: 'G3' });
    expect(validateBatch(many(6), false).ok).toBe(true);
  });
});

describe('G6', () => {
  it('admit / reject', () => {
    expect(admitNormalBatch(180, 19)).toEqual({ ok: true });
    expect(admitNormalBatch(180, 20)).toEqual({ ok: true });
    expect(admitNormalBatch(180, 21)).toEqual({ ok: false, retryAfter: 60 });
    expect(admitNormalBatch(180, 29)).toEqual({ ok: false, retryAfter: 120 });
  });
});

describe('G4 nextPickUrgent', () => {
  it('table', () => {
    expect(nextPickUrgent({ urgentWaiting: true, normalWaiting: true, streak: 3 })).toBe(true);
    expect(nextPickUrgent({ urgentWaiting: true, normalWaiting: true, streak: 4 })).toBe(false);
    expect(nextPickUrgent({ urgentWaiting: true, normalWaiting: false, streak: 9 })).toBe(true);
    expect(nextPickUrgent({ urgentWaiting: false, normalWaiting: true, streak: 0 })).toBe(false);
    expect(nextPickUrgent({ urgentWaiting: false, normalWaiting: false, streak: 0 })).toBe(false);
  });
  it('sequence U1..U10 / N1..N10', () => {
    let u = 10, n = 10, streak = 0;
    const out: string[] = [];
    while (u + n > 0) {
      const pickU = nextPickUrgent({ urgentWaiting: u > 0, normalWaiting: n > 0, streak });
      if (pickU) { out.push(`U${11 - u--}`); streak++; } else { out.push(`N${11 - n--}`); streak = 0; }
    }
    expect(out.slice(0, 13).join(' ')).toBe('U1 U2 U3 U4 N1 U5 U6 U7 U8 N2 U9 U10 N3');
  });
});

describe('G8', () => {
  it('code points', () => {
    expect(validateReason('123456789')).toBe(false);
    expect(validateReason('1234567890')).toBe(true);
    expect(validateReason('12345678901')).toBe(true);
    expect(validateReason('😀'.repeat(9))).toBe(false);
    expect(validateReason('😀'.repeat(10))).toBe(true);
    expect(validateReason('   123456789   ')).toBe(false);
  });
});

describe('G9 / G10', () => {
  it('rate', () => {
    expect(formatOkRate(okRateTenths(2, 1, 0))).toBe('66.7');
    expect(formatOkRate(okRateTenths(1, 4, 3))).toBe('12.5');
    expect(okRateTenths(0, 0, 0)).toBeNull();
    expect(formatOkRate(null)).toBe('NA');
    expect(formatOkRate(okRateTenths(1, 0, 0))).toBe('100.0');
  });
  it('red', () => {
    expect(isRed(599)).toBe(true);
    expect(isRed(600)).toBe(false);
    expect(isRed(601)).toBe(false);
    expect(isRed(null)).toBe(false);
  });
});

describe('G7', () => {
  it('Bangkok date', () => {
    expect(bangkokDate(new Date('2026-12-20T16:59:59Z'))).toBe('2026-12-20');
    expect(bangkokDate(new Date('2026-12-20T17:00:00Z'))).toBe('2026-12-21');
  });
});
