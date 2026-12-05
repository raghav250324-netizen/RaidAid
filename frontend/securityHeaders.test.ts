import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { deployedHeaders, parseHeadersFile } from "./securityHeaders.ts";

interface VercelConfig {
  headers: { source: string; headers: { key: string; value: string }[] }[];
}

const vercel = JSON.parse(
  readFileSync(path.resolve(import.meta.dirname, "vercel.json"), "utf8"),
) as VercelConfig;

describe("deployed security headers", () => {
  const headers = deployedHeaders();

  it("vercel.json sends exactly the headers in public/_headers, on every path", () => {
    expect(vercel.headers).toHaveLength(1);
    expect(vercel.headers[0].source).toBe("/(.*)");
    const fromVercel = Object.fromEntries(vercel.headers[0].headers.map((h) => [h.key, h.value]));
    expect(fromVercel).toEqual(headers);
  });

  it("the CSP only allows what the app loads", () => {
    const csp = Object.fromEntries(
      headers["Content-Security-Policy"].split(";").map((d) => {
        const [name, ...values] = d.trim().split(/\s+/);
        return [name, values];
      }),
    );
    expect(csp["default-src"]).toEqual(["'self'"]);
    expect(csp["script-src"]).toEqual(["'self'"]); // no inline scripts, no eval
    expect(csp["style-src"]).toEqual(["'self'", "'unsafe-inline'"]); // React style attributes
    expect(csp["img-src"]).toEqual(["'self'", "data:", "blob:"]); // pasted screenshots, PNG export
    expect(csp["connect-src"]).toEqual(["'self'", "https:", "wss:"]);
    expect(csp["object-src"]).toEqual(["'none'"]);
    expect(csp["frame-ancestors"]).toEqual(["'none'"]);
  });

  it("has the same basic headers as the API", () => {
    expect(headers["X-Content-Type-Options"]).toBe("nosniff");
    expect(headers["X-Frame-Options"]).toBe("DENY");
    expect(headers["Referrer-Policy"]).toBe("no-referrer");
    expect(headers["Strict-Transport-Security"]).toMatch(/^max-age=\d+/);
    expect(headers["Permissions-Policy"]).toContain("camera=()");
    expect(headers["Permissions-Policy"]).toContain("display-capture=(self)"); // Live Scout shares a screen
  });

  it("parses header lines and ignores the path line", () => {
    expect(parseHeadersFile("/*\n  A-B: c d\r\n  E: f\n")).toEqual({ "A-B": "c d", E: "f" });
  });
});
