// Smoke test in a real browser, Replay mode, no network and no model key.
//  1. The server says it is in Replay mode.
//  2. The War Room's WebSocket delivers messages and the debate feed shows them.
//  3. axe-core finds no accessibility violation (any impact) on any route, at 1366x768 and at 390x844.
// Needs the API on :8000 started with REPLAY=1 on the QA fixture database, and the UI on :5173
// (npm run dev, or `npx vite preview --port 5173 --strictPort` after a build). CI does this; see .github/workflows/tests.yml.
// Locally:  cd backend; uv run python ../scripts/seed_qa.py   then start both, then   cd frontend; npm run smoke
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const require = createRequire(path.join(root, "frontend", "package.json"));
const { chromium } = require("playwright");
const axeModule = require("@axe-core/playwright");
const AxeBuilder = axeModule.AxeBuilder ?? axeModule.default;

const BASE = process.env.BASE_URL ?? "http://localhost:5173";
const API = process.env.API_URL ?? "http://localhost:8000";
const RUN = process.env.RUN_ID ?? "qafixture01";
const VILLAGE_RUN = process.env.VILLAGE_RUN_ID ?? "qavillage01";
// Every route of the app (src/App.tsx), with and without a run, on a laptop and on a phone.
const PAGES = [
  "/",
  "/scout",
  "/roast",
  "/war-room",
  `/war-room/${RUN}`,
  `/war-room/${VILLAGE_RUN}`,
  "/blueprint",
  `/blueprint/${RUN}`,
  "/village",
  "/targets",
  "/rules",
];
const VIEWPORTS = [
  { name: "1366x768", width: 1366, height: 768 },
  { name: "390x844", width: 390, height: 844 },
];

let failed = false;
const check = (ok: boolean, what: string) => {
  if (!ok) failed = true;
  console.log(`${ok ? "PASS" : "FAIL"}  ${what}`);
};

const browser = await chromium.launch();
const page = await (
  await browser.newContext({ viewport: { width: 1366, height: 768 } })
).newPage();
const pageErrors: string[] = [];
const cspErrors: string[] = [];
page.on("pageerror", (e: Error) => pageErrors.push(e.message));
page.on("console", (m: { type(): string; text(): string }) => {
  if (m.type() === "error") pageErrors.push(`console: ${m.text()}`);
  if (/Content Security Policy/i.test(m.text())) cspErrors.push(m.text());
});

// 1. Replay mode, and the UI is served with its Content-Security-Policy (vite preview sends public/_headers)
const usage = await (await fetch(`${API}/usage`)).json();
check(usage.replay_mode === true, "server is in Replay mode (REPLAY=1)");
const home = await fetch(`${BASE}/`);
check(
  (home.headers.get("content-security-policy") ?? "").includes("script-src 'self'"),
  "the UI is served with its Content-Security-Policy",
);

// 2. WebSocket frames reach the debate feed
let frames = 0;
page.on(
  "websocket",
  (ws: { url(): string; on(e: string, f: () => void): void }) => {
    if (ws.url().includes(`/ws/runs/${RUN}`))
      ws.on("framereceived", () => (frames += 1));
  },
);
await page.goto(`${BASE}/war-room/${RUN}`, { waitUntil: "domcontentloaded" });
const feed = page.getByRole("list", { name: "Agent events" });
await feed.waitFor({ timeout: 15000 }).catch(() => {});
for (let i = 0; i < 30 && frames === 0; i++) await page.waitForTimeout(200);
const shown = await feed.locator("> li").count();
check(frames > 0, `WebSocket delivered ${frames} message(s)`);
check(shown > 0, `debate feed shows ${shown} event(s)`);
check(shown <= frames, "feed shows no more events than the socket delivered");

// 3. axe on every page at both sizes: any violation fails (whatever its impact)
for (const vp of VIEWPORTS) {
  await page.setViewportSize({ width: vp.width, height: vp.height });
  for (const url of PAGES) {
    await page.goto(BASE + url, { waitUntil: "networkidle" });
    await page.waitForTimeout(500);
    const { violations } = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
      .analyze();
    check(
      violations.length === 0,
      `axe ${vp.name} ${url}: ${violations.length} violation(s)`,
    );
    for (const v of violations) {
      console.log(
        `      ${v.impact} ${v.id}: ${v.help} (${v.nodes.length} element(s))`,
      );
      for (const n of v.nodes.slice(0, 3))
        console.log(`        ${String(n.target)}`);
    }
    if (vp === VIEWPORTS[0]) {
      const h1s = await page.locator("h1").count();
      check(h1s === 1, `${url}: exactly one h1 (found ${h1s})`);
    }
  }
}
await page.setViewportSize({ width: VIEWPORTS[0].width, height: VIEWPORTS[0].height });

// 4. Landmarks, skip link and keyboard use
await page.goto(`${BASE}/scout`, { waitUntil: "networkidle" });
for (const sel of ["header", "nav", "main", "footer"]) {
  check((await page.locator(sel).count()) >= 1, `landmark <${sel}> exists`);
}
await page.keyboard.press("Tab");
const firstStop = (
  await page.evaluate(() => document.activeElement?.textContent ?? "")
).trim();
check(
  firstStop === "Skip to content",
  `the skip link is the first Tab stop (got "${firstStop}")`,
);
await page.keyboard.press("Enter");
check(
  (await page.evaluate(() => document.activeElement?.id)) === "main",
  "activating the skip link moves focus to the main content",
);
await page.goto(`${BASE}/blueprint/${RUN}`, { waitUntil: "networkidle" });
const defenses = page.getByRole("button", { name: "Defenses" });
await defenses.focus();
const pressedBefore = await defenses.getAttribute("aria-pressed");
await page.keyboard.press("Space");
check(
  (await defenses.getAttribute("aria-pressed")) !== pressedBefore,
  "a map layer toggle changes with the Space key",
);
const map = page.locator("svg[aria-describedby]").first();
await map.focus();
const group = page.locator("[data-zoom-group]").first();
const zoomBefore = await group.getAttribute("transform");
await page.keyboard.press("+");
check(
  zoomBefore !== (await group.getAttribute("transform")),
  "the map zooms with the + key",
);
check(
  (await page.locator('[aria-label="The map as text"] li').count()) > 0,
  "the map has a text version listing its defenses",
);

// 5. The Welcome card and the Judge view say "Not measured yet" before any benchmark has run
const bench = await (await fetch(`${API}/benchmark`)).json();
if (bench.status === "not_measured") {
  await page.goto(BASE + "/", { waitUntil: "networkidle" });
  check(
    (await page.getByText("Not measured yet").count()) > 0,
    "Welcome card says 'Not measured yet'",
  );
  await page.getByRole("button", { name: /judge view/i }).click();
  await page.getByRole("dialog").getByText("Not measured yet").waitFor();
  check(true, "Judge view says 'Not measured yet'");
}

check(
  cspErrors.length === 0,
  `no Content-Security-Policy violations${cspErrors.length ? ": " + cspErrors[0] : ""}`,
);
check(
  pageErrors.length === 0,
  `no uncaught page errors or console errors${pageErrors.length ? ": " + pageErrors[0] : ""}`,
);
await browser.close();
process.exit(failed ? 1 : 0);
