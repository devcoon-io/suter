import { Download, Page } from '@playwright/test';
import { readFileSync } from 'fs';

/** 1710 -> "1'710.00", as the app's PDFs print amounts. */
export const chf = (n: number, digits = 2) =>
  n.toFixed(digits).replace(/\B(?=(\d{3})+(?!\d))/g, "'");

/** Text runs of a jsPDF file (its page streams are not compressed), in drawing order. */
export function pdfText(path: string): string[] {
  const raw = readFileSync(path, 'latin1');
  return [...raw.matchAll(/\(((?:\\.|[^\\)])*)\)\s*Tj/g)].map((m) =>
    Buffer.from(m[1].replace(/\\([()\\])/g, '$1'), 'latin1').toString('latin1').trim()
  );
}

/** Click something that makes the browser download a PDF; returns its file name and text runs. */
export async function downloadPdf(page: Page, click: () => Promise<unknown>) {
  const dl: Promise<Download> = page.waitForEvent('download');
  await click();
  const d = await dl;
  return { name: d.suggestedFilename(), text: pdfText((await d.path())!) };
}
