/**
 * Minimal RFC-4180 CSV helpers for the legacy data import: parse a pasted or uploaded file,
 * build a template and hand it to the browser as a download.
 */

/** Picks comma or semicolon, whichever appears more often outside quotes on the first line. */
function detectDelimiter(text: string): ',' | ';' {
  let commas = 0;
  let semis = 0;
  let quoted = false;
  for (const ch of text) {
    if (ch === '"') quoted = !quoted;
    else if (!quoted && (ch === '\n' || ch === '\r')) break;
    else if (!quoted && ch === ',') commas += 1;
    else if (!quoted && ch === ';') semis += 1;
  }
  return semis > commas ? ';' : ',';
}

/** Parses CSV text into rows of fields. Handles quotes, escaped quotes, CRLF, BOM and blank lines. */
export function parseCsv(text: string): string[][] {
  const src = text.replace(/^\uFEFF/, '');
  const delim = detectDelimiter(src);
  const rows: string[][] = [];
  let row: string[] = [];
  let field = '';
  let quoted = false;
  let i = 0;

  const endRow = () => {
    row.push(field);
    field = '';
    // Skip lines that are completely empty.
    if (!(row.length === 1 && (row[0] ?? '').trim() === '')) rows.push(row);
    row = [];
  };

  while (i < src.length) {
    const ch = src[i];
    if (quoted) {
      if (ch === '"') {
        if (src[i + 1] === '"') { field += '"'; i += 2; continue; }
        quoted = false;
      } else field += ch;
      i += 1;
      continue;
    }
    if (ch === '"') quoted = true;
    else if (ch === delim) { row.push(field); field = ''; }
    else if (ch === '\r') { if (src[i + 1] === '\n') i += 1; endRow(); }
    else if (ch === '\n') endRow();
    else field += ch;
    i += 1;
  }
  if (field !== '' || row.length) endRow();
  return rows;
}

function quote(value: string): string {
  return /[",;\r\n]/.test(value) ? `"${value.replace(/"/g, '""')}"` : value;
}

/** Builds a CSV text with a header line and example rows (CRLF line endings). */
export function templateCsv(headers: string[], example: string[][]): string {
  return [headers, ...example].map((r) => r.map(quote).join(',')).join('\r\n') + '\r\n';
}

/** Saves text as a UTF-8 file (with BOM so Excel reads Arabic correctly). */
export function downloadText(fileName: string, text: string): void {
  const blob = new Blob(['\uFEFF', text], { type: 'text/csv;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = fileName;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 0);
}
