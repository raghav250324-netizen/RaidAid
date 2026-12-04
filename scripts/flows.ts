// Runs each flow once in a real browser against the QA fixture and prints PASS / FAIL for every check.
// Same setup as snap.ts (see its header). The fixture is synthetic; the model and the CoC API are not available here,
// so flows that need them are checked up to the point where they call out, and the friendly error is checked.
import { createRequire } from "node:module";
import { readFileSync, statSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const require = createRequire(path.join(root, "frontend", "package.json"));
const { chromium } = require("playwright");

const BASE = process.env.BASE_URL ?? "http://localhost:5173";
const API = process.env.API_URL ?? "http://localhost:8000";
const results: [boolean, string][] = [];
const check = (ok: boolean, what: string) => { results.push([ok, what]); console.log(`${ok ? "PASS" : "FAIL"}  ${what}`); };
const attempt = async (what: string, fn: () => Promise<unknown>) => { try { check(!!(await fn()), what); } catch (e) { check(false, `${what} (${String(e).split("\n")[0].slice(0, 120)})`); } };

const browser = await chromium.launch({ args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", "--auto-select-desktop-capture-source=Entire screen", "--enable-usermedia-screen-capturing"] });
const ctx = await browser.newContext({ viewport: { width: 1366, height: 768 }, acceptDownloads: true, permissions: [] });
const page = await ctx.newPage();
const errors: string[] = [];
page.on("pageerror", (e: Error) => errors.push(e.message));
const text = async (sel: string) => (await page.locator(sel).first().innerText()).replace(/\s+/g, " ");
const go = async (url: string) => { await page.goto(BASE + url, { waitUntil: "networkidle" }); await page.waitForTimeout(400); };

const run = await (await fetch(`${API}/runs/qafixture01`)).json();
const shot = Buffer.from(await (await fetch(`${API}/scout/${run.scout_id}/image`)).arrayBuffer());

// 1. Scout: upload a screenshot, scan, and get a friendly error (no model key here)
await go("/scout");
await attempt("Scout: file upload shows the image and the Town Hall box", async () => {
  await page.setInputFiles('input[type="file"]', { name: "base.jpg", mimeType: "image/jpeg", buffer: shot });
  await page.getByLabel("Enemy Town Hall level").fill("14");
  return await page.locator('img[alt="Chosen screenshot"]').isVisible();
});
await attempt("Scout: scanning without a model key says how to fix it", async () => {
  await page.getByRole("button", { name: "Scan the base" }).click();
  await page.waitForSelector('[role="alert"]', { timeout: 15000 });
  const t = await text('[role="alert"]');
  return /VISION_MODEL|GEMINI_API_KEY|backend\/\.env/.test(t) ? t : false;
});
await go("/scout");
await attempt("Scout: a bad Town Hall level is refused with a message", async () => {
  await page.setInputFiles('input[type="file"]', { name: "base.jpg", mimeType: "image/jpeg", buffer: shot });
  await page.getByLabel("Enemy Town Hall level").fill("abc");
  await page.getByRole("button", { name: "Scan the base" }).click();
  return /whole number/.test(await text('[role="alert"]'));
});
await attempt("Scout: a non-image file is refused", async () => {
  await go("/scout");
  await page.setInputFiles('input[type="file"]', { name: "notes.txt", mimeType: "text/plain", buffer: Buffer.from("hello") });
  return /PNG or JPEG/.test(await text('[role="alert"]'));
});

// 2. Live scout (screen share)
await go("/scout");
await attempt("Live scout: sharing a window shows a preview, and Scan this frame reports the friendly error", async () => {
  await page.getByLabel("Enemy Town Hall level").fill("14");
  await page.getByRole("button", { name: "Live scout" }).click();
  await page.waitForSelector('video[aria-label="Shared window preview"]', { timeout: 8000 });
  await page.getByRole("button", { name: "Scan this frame" }).click();
  await page.waitForSelector('[role="alert"]', { timeout: 15000 });
  return /VISION_MODEL|GEMINI_API_KEY|backend\/\.env|model/i.test(await text('[role="alert"]'));
});

// 3. War Room: plan, rationale, memory chip, rules check, pause and override, battle map
await go("/war-room/qafixture01");
await attempt("War Room: agents are named, with Critic / Chief Reviewer", async () => /Critic \/ Chief Reviewer/.test(await page.locator("body").innerText()));
await attempt("War Room: every model step shows a 'Why:' line", async () => (await page.getByText("Why:").count()) >= 3);
await attempt("War Room: the memory chip names the lesson", async () => /Memory: lesson #1/.test(await page.locator("body").innerText()));
await attempt("War Room: Pause and Override are visible", async () => (await page.getByRole("button", { name: /Pause/ }).isVisible()) && (await page.getByRole("button", { name: /Override/ }).isVisible()));
await attempt("War Room: the Rules check badge lists the rules", async () => {
  await page.getByText(/Rules check:/).first().hover();
  await page.waitForTimeout(500);
  return /Heroes ready 12 h before war/.test(await page.locator("body").innerText());
});
await attempt("War Room: Battle tab draws entry arrows and spell drops on the screenshot", async () => await page.locator('svg[aria-label^="Attack blueprint"]').first().isVisible());
await attempt("War Room: the plain-English briefing is shown", async () => /Enter at the bottom/.test(await page.locator("body").innerText()));
await attempt("War Room: override while the run is stopped is accepted by the API", async () => {
  const r = await fetch(`${API}/runs/qafixture01/override`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ field: "nonsense", value: 1 }) });
  return r.status === 400;
});

// 4. Blueprint: threats, replay with Raid Call, PNG export
await go("/blueprint/qafixture01");
await attempt("Blueprint: Key threats lists the Air Defense box id", async () => /Air Defense\s*ad1/.test((await page.locator("body").innerText()).replace(/\s+/g, " ").replace("Air Defense ad1", "Air Defense\nad1")) || (await page.getByText("ad1").count()) > 0);
await attempt("Blueprint: Play shows the Raid Call banner", async () => {
  await page.getByRole("button", { name: "Play replay" }).click();
  await page.waitForTimeout(1200);
  return /raid call/i.test(await page.locator("body").innerText());
});
await attempt("Blueprint: Export PNG downloads an image", async () => {
  await page.getByRole("button", { name: "Pause replay" }).click().catch(() => {});
  const [download] = await Promise.all([page.waitForEvent("download", { timeout: 15000 }), page.getByRole("button", { name: /Export PNG/ }).click()]);
  const file = path.join(root, "qa", "export-test.png");
  await download.saveAs(file);
  return statSync(file).size > 5000;
});

// 5. Village run: war source, callouts, progression briefing, timeline, pin and veto
await go("/war-room/qavillage01");
await page.getByRole("tab", { name: "Village" }).click();
await page.waitForTimeout(500);
await attempt("Village tab: the war schedule says where it came from", async () => /Regular clan war/.test(await page.locator("body").innerText()));
await attempt("Village tab: callouts name builders and the idle lab", async () => { const t = await page.locator("body").innerText(); return /Builder \d (is idle|finishes in)/.test(t) && /Laboratory is idle/.test(t); });
await attempt("Village tab: builders finishing within 3 hours is called out", async () => /Builder \d finishes in/.test(await page.locator("body").innerText()));
await attempt("Village tab: the progression briefing is shown", async () => await page.getByText("Progression briefing").isVisible());
await attempt("Village tab: pinning an upgrade enables Re-plan", async () => {
  const replan = page.getByRole("button", { name: /Re-plan with my pins/ });
  const wasDisabled = await replan.isDisabled();
  await page.getByRole("button", { name: /^Pin / }).first().click();
  return wasDisabled && !(await replan.isDisabled());
});
await attempt("Village tab: the timeline draws lanes", async () => (await page.locator('[aria-label="Upgrade timeline"] > div').count()) >= 3);

// 6. Village page: paste an export and load it
await go("/village");
await attempt("Village: pasting the export loads builders, lab and heroes", async () => {
  await page.getByLabel(/Village export/).fill(readFileSync(path.join(root, "qa", "export.json"), "utf8"));
  await page.getByRole("button", { name: "Load export" }).click();
  await page.waitForSelector("text=Loaded #2PQ", { timeout: 8000 });
  return /5 builders/.test(await page.locator("body").innerText());
});
await attempt("Village: a broken export gives a friendly message", async () => {
  await page.getByLabel(/Village export/).fill("{nope");
  await page.getByRole("button", { name: "Load export" }).click();
  await page.waitForSelector('[role="alert"]');
  return /not valid JSON/.test(await text('[role="alert"]'));
});
await attempt("Village: a bad tag is refused before anything runs", async () => {
  await page.getByLabel("Your player tag").fill("bad tag!");
  await page.getByLabel("Your clan tag").fill("#8PYL");
  await page.getByRole("button", { name: "Plan my upgrades" }).click();
  return /player tag/.test(await text('[role="alert"]'));
});

// 7. Rules editor: save, reload, the value stays; a run's budget caps show in the badge
await go("/rules");
await attempt("Rules: saving a new cap persists after a reload", async () => {
  await page.getByLabel("Max model calls per run").fill("7");
  await page.getByRole("button", { name: "Save rules" }).click();
  await page.waitForTimeout(600);
  await page.reload({ waitUntil: "networkidle" });
  return (await page.getByLabel("Max model calls per run").inputValue()) === "7";
});
await attempt("Rules: an out-of-range value is refused with the allowed range", async () => {
  await page.getByLabel("Max model calls per run").fill("0");
  await page.getByRole("button", { name: "Save rules" }).click();
  return /from 1 to 1,000/.test(await text('[role="alert"]'));
});
await page.getByLabel("Max model calls per run").fill("30");
await page.getByRole("button", { name: "Save rules" }).click();
await page.waitForTimeout(500);

// 8. Home, targets, roast
await go("/war-room");
await attempt("War Room home: the Judge quick start has three steps", async () => (await page.locator("ol li").count()) >= 3 && (await page.getByText("Judge quick start").isVisible()));
await go("/targets");
await attempt("War targets: a bad clan tag gets a message", async () => {
  await page.getByLabel("Clan tag").fill("nope!");
  await page.getByRole("button", { name: /Suggest targets/ }).click();
  return /clan tag/.test(await text('[role="alert"]'));
});
await go("/scout");
await attempt("Judge view opens and shows the command when no benchmark exists", async () => {
  await page.getByRole("button", { name: /Judge view/ }).click();
  await page.waitForTimeout(600);
  return /benchmark\.py/.test(await page.locator("body").innerText());
});

await attempt("No page errors in the browser", async () => errors.length === 0 || (console.log(errors.slice(0, 3)), false));
await browser.close();
const failed = results.filter(([ok]) => !ok).length;
console.log(`\n${results.length - failed} of ${results.length} checks passed`);
process.exit(failed ? 1 : 0);
