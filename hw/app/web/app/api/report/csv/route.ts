import { NextResponse, type NextRequest } from 'next/server';
import { canReport, requireUser } from '@/lib/access';
import { bangkokDate } from '@/lib/rules';
import { isValidDate, loadReport, toCsv } from '@/lib/report';

export const dynamic = 'force-dynamic';

/** GET /api/report/csv?date=YYYY-MM-DD — reviewer-only daily report export. */
export async function GET(req: NextRequest) {
  const auth = await requireUser(req, canReport);
  if (auth.response) return auth.response;

  const requestedDate = req.nextUrl.searchParams.get('date');
  const date = requestedDate ?? bangkokDate(new Date());
  if (!isValidDate(date)) {
    return NextResponse.json(
      { error: 'วันที่ไม่ถูกต้อง' },
      { status: 400, headers: { 'Cache-Control': 'no-store' } },
    );
  }

  const rows = await loadReport(date);
  return new NextResponse(toCsv(date, rows), {
    status: 200,
    headers: {
      'Cache-Control': 'no-store',
      'Content-Type': 'text/csv; charset=utf-8',
      'Content-Disposition': `attachment; filename="coolercheck-report-${date}.csv"`,
    },
  });
}
