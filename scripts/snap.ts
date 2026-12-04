// Visual QA: opens each page and saves screenshots at 1366x768 and 1920x1080 to qa/.
// Needs the QA fixture and both servers:
//   cd backend; uv run python ../scripts/seed_qa.py
//   $env:WAR_COUNCIL_DB="..\qa\qa.db"; uv run uvicorn app.main:app --port 8000     (in backend/)
//   npm run dev                                                                     (in frontend/)
//   cd frontend; npm run snap
// The fixture is synthetic (a drawn base, a stubbed model, a player called "QA fixture"). It is for layout checks only.
import { createRequire } from "node:module";
import { mkdirSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const require = createRequire(path.join(root, "frontend", "package.json"));
const { chromium } = require("playwright");

const BASE = process.env.BASE_URL ?? "http://localhost:5173";
const RUN = process.env.RUN_ID ?? "qafixture01";
const SIZES = [{ w: 1366, h: 768 }, { w: 1920, h: 1080 }];
const out = path.join(root, "qa");
mkdirSync(out, { recursive: true });

type Shot = { name: string; url: string; act?: (page: any) => Promise<void> };
const SHOTS: Shot[] = [
  { name: "scout-upload", url: "/scout" },
  { name: "war-room", url: `/war-room/${RUN}` },
  { name: "blueprint", url: `/blueprint/${RUN}` },
  { name: "blueprint-all-layers", url: `/blueprint/${RUN}`, act: async (p) => { for (const l of ["Ranges", "Spell spots"]) await p.getByRole("button", { name: l }).click(); } },
  { name: "blueprint-replay", url: `/blueprint/${RUN}`, act: async (p) => { await p.locator('input[type="range"]').fill("9"); } },
  { name: "blueprint-council-open", url: `/blueprint/${RUN}`, act: async (p) => { await p.getByRole("button", { name: /How the council decided/ }).click(); } },
  { name: "village", url: "/village" },
  { name: "village-run", url: "/war-room/qavillage01", act: async (p) => { await p.getByRole("tab", { name: "Village" }).click(); await p.waitForTimeout(400); } },
  { name: "rules", url: "/rules" },
  { name: "war-room-home", url: "/war-room" },
  { name: "targets", url: "/targets" },
  { name: "roast", url: "/roast" },
  { name: "blueprint-empty", url: "/blueprint" },
  { name: "judge-view", url: "/scout", act: async (p) => { await p.getByRole("button", { name: /Judge view/ }).click(); await p.waitForTimeout(500); } },
];

const browser = await chromium.launch();
const problems: string[] = [];
for (const { w, h } of SIZES) {
  const ctx = await browser.newContext({ viewport: { width: w, height: h } });
  const page = await ctx.newPage();
  page.on("pageerror", (e: Error) => problems.push(`${w}x${h} page error: ${e.message}`));
  page.on("console", (m: any) => { if (m.type() === "error" && !/Failed to load resource/.test(m.text())) problems.push(`${w}x${h} console: ${m.text()}`); });
  for (const s of SHOTS) {
    await page.goto(BASE + s.url, { waitUntil: "networkidle" });
    await page.waitForTimeout(400);
    if (s.act) await s.act(page);
    await page.waitForTimeout(300);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
    if (overflow) problems.push(`${w}x${h} ${s.name}: horizontal overflow`);
    await page.screenshot({ path: path.join(out, `${s.name}-${w}x${h}.png`) });
  }
  await ctx.close();
}
await browser.close();
console.log(problems.length ? "Problems:\n" + problems.join("\n") : "No page errors or horizontal overflow.");
console.log(`Screenshots saved to ${out}`);
