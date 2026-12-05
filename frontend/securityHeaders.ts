// The deployed frontend's security headers live in public/_headers (the format Netlify and Cloudflare Pages read) and are
// copied into vercel.json for Vercel. `vite preview` sends the same headers, so the smoke test runs the built app under
// the real Content-Security-Policy. securityHeaders.test.ts fails if the two files drift apart.
import { readFileSync } from "node:fs";
import path from "node:path";

export const HEADERS_FILE = path.resolve(import.meta.dirname, "public", "_headers");

/** The indented "Name: value" lines of a _headers file, as { Name: value }. */
export function parseHeadersFile(text: string): Record<string, string> {
  const headers: Record<string, string> = {};
  for (const line of text.split(/\r?\n/)) {
    const match = /^\s+([A-Za-z-]+):\s*(.+)$/.exec(line);
    if (match) headers[match[1]] = match[2].trim();
  }
  return headers;
}

export const deployedHeaders = (): Record<string, string> =>
  parseHeadersFile(readFileSync(HEADERS_FILE, "utf8"));
