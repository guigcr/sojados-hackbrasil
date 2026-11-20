export const brl = (n: number) =>
  n.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL', minimumFractionDigits: 2 });

export const num = (n: number, d = 2) =>
  n.toLocaleString('pt-BR', { minimumFractionDigits: d, maximumFractionDigits: d });

export const pct = (n: number, d = 1) => `${n > 0 ? '+' : ''}${num(n, d)}%`;

export function downloadCsv(filename: string, rows: Record<string, string | number>[]) {
  if (!rows.length) return;
  const headers = Object.keys(rows[0]);
  const csv = [headers.join(';'), ...rows.map((r) => headers.map((h) => r[h]).join(';'))].join('\n');
  const blob = new Blob(['\ufeff' + csv], { type: 'text/csv;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export const familyTone = (f: string) => (f === 'Econométrico' ? 'olive' : f === 'Híbrido' ? 'dark' : 'green') as 'green' | 'olive' | 'dark';

export const tooltipStyle = {
  background: '#ffffff',
  border: '1px solid #E2DBBA',
  borderRadius: 12,
  fontSize: 12,
  color: '#11241b',
};
