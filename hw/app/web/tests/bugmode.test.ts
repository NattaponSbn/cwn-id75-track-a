import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest';

let r: typeof import('../lib/rules');
const saved = process.env.BUG_MODE;

beforeAll(async () => {
  process.env.BUG_MODE = '1';
  vi.resetModules();
  r = await import('../lib/rules');
});
afterAll(() => {
  if (saved === undefined) delete process.env.BUG_MODE; else process.env.BUG_MODE = saved;
  vi.resetModules();
});

const st = (a: number, f: number, s: number) => r.computeStatus({ cola: a, fanta: f, sprite: s });

describe('altered mode: three changed boundaries', () => {
  it('T=20 → WARN', () => expect(st(8, 6, 6)).toBe('WARN'));
  it('T=45 → INVALID', () => expect(st(20, 19, 6)).toBe('INVALID'));
  it('P+n=200 → 429', () => expect(r.admitNormalBatch(180, 20)).toEqual({ ok: false, retryAfter: 60 }));
});

describe('altered mode: everything else unchanged', () => {
  it('neighbours', () => {
    expect(r.admitNormalBatch(180, 19)).toEqual({ ok: true });
    expect(r.admitNormalBatch(180, 21)).toEqual({ ok: false, retryAfter: 60 });
    expect(r.admitNormalBatch(180, 29)).toEqual({ ok: false, retryAfter: 120 });
    expect(st(7, 6, 6)).toBe('WARN'); // T19
    expect(st(9, 6, 6)).toBe('OK'); // T21
    expect(st(20, 18, 6)).toBe('OK'); // T44
    expect(st(20, 20, 6)).toBe('INVALID'); // T46
  });
  it('rest of the table', () => {
    expect(st(3, 3, 3)).toBe('ALERT');
    expect(st(4, 3, 3)).toBe('WARN');
    expect(st(5, 3, 3)).toBe('WARN');
    expect(st(12, 12, 0)).toBe('ALERT');
    expect(st(12, 12, 1)).toBe('WARN');
    expect(st(12, 12, 2)).toBe('WARN');
    expect(st(12, 12, 3)).toBe('OK');
    expect(st(12, 12, 4)).toBe('OK');
    expect(st(0, 0, 0)).toBe('INVALID');
    expect(st(1, 0, 0)).toBe('ALERT');
    expect(st(1, 1, 0)).toBe('ALERT');
    expect(st(8, 8, 8)).toBe('OK');
    expect(st(30, 15, 1)).toBe('INVALID');
  });
  it('urgent 5/6 and G4', () => {
    const mk = (n: number) => Array.from({ length: n }, (_, i) => ({ name: `a${i}.jpg`, size: 1 }));
    expect(r.validateBatch(mk(5), true).ok).toBe(true);
    expect(r.validateBatch(mk(6), true)).toMatchObject({ ok: false, code: 'G3' });
    expect(r.nextPickUrgent({ urgentWaiting: true, normalWaiting: true, streak: 3 })).toBe(true);
    expect(r.nextPickUrgent({ urgentWaiting: true, normalWaiting: true, streak: 4 })).toBe(false);
    expect(r.validateReason('123456789')).toBe(false);
    expect(r.validateReason('1234567890')).toBe(true);
    expect(r.isRed(600)).toBe(false);
    expect(r.isRed(599)).toBe(true);
  });
});
