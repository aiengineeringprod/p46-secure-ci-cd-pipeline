// Captures screenshots of the running UI with Playwright (run with node directly, not npx).
// Keys come from the environment and are never written to this file:
//   P46_OPERATOR_KEY (required), optional P46_BASE_URL and P46_API_URL.
// The script first loads the scenario runs so the pipeline has evidence to show.
import { chromium } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const outDir = resolve(here, "../../docs/screenshots");
const base = process.env.P46_BASE_URL || "http://127.0.0.1:5246";
const apiBase = process.env.P46_API_URL || "http://127.0.0.1:8246";
const operatorKey = process.env.P46_OPERATOR_KEY;
if (!operatorKey) {
  console.error("Set P46_OPERATOR_KEY in the environment.");
  process.exit(2);
}
mkdirSync(outDir, { recursive: true });

async function api(path, init = {}) {
  const response = await fetch(`${apiBase}${path}`, {
    ...init,
    headers: { "X-API-Key": operatorKey, "Content-Type": "application/json", ...(init.headers ?? {}) },
  });
  return { status: response.status, body: await response.json().catch(() => null) };
}

const seeded = await api("/api/v1/fixtures/seed", { method: "POST" });
console.log(`seed: status ${seeded.status}`);

const browser = await chromium.launch();
const context = await browser.newContext({ viewport: { width: 1440, height: 1100 }, reducedMotion: "reduce" });
const page = await context.newPage();
const captured = [];
async function shot(name) {
  await page.waitForTimeout(400);
  await page.screenshot({ path: resolve(outDir, `${name}.png`), fullPage: true });
  captured.push(name);
}
const nav = (label) => page.getByRole("button", { name: label, exact: true });

try {
  await page.goto(base);
  await page.getByText("Connect an API key").waitFor();
  await shot("00-connect-gate");

  await page.locator("#api-key").fill(operatorKey);
  await page.getByRole("button", { name: "Connect" }).click();
  await page.getByRole("list", { name: "Pipeline runs" }).waitFor();
  await page.getByRole("list", { name: "Pipeline stages" }).waitFor();
  await page.getByRole("table", { name: "Gate results" }).waitFor();
  // Pick rows by their decision pill: first an allowed run, then a blocked one.
  const rows = page.locator("ul[aria-label='Pipeline runs'] .run-row");
  const pickRunWith = async (pill) => {
    const total = await rows.count();
    for (let index = 0; index < total; index += 1) {
      await rows.nth(index).click();
      await page.waitForTimeout(250);
      if (await page.locator(`.decision-pill.${pill}`).count()) return;
    }
    throw new Error(`no run with decision ${pill}`);
  };
  await pickRunWith("allow");
  await shot("01-pipeline-all-gates-passed");
  await pickRunWith("block");
  await page.locator("[data-state='missing'], [data-state='failed']").first().waitFor();
  await shot("02-pipeline-blocked");

  await nav("Gate Policy").click();
  await page.getByRole("heading", { name: "Gate Policy" }).waitFor();
  await page.getByRole("table", { name: "Scenarios" }).waitFor();
  await shot("03-gate-policy");

  await nav("About this Project").click();
  await page.getByRole("heading", { name: "About this Project" }).waitFor();
  await shot("04-about");

  await nav("Code Explained").click();
  await page.getByRole("button", { name: "engine", exact: true }).click();
  await page.waitForFunction(() => document.querySelector("pre.source-code")?.textContent?.includes("def "));
  await shot("05-code-explained");

  await nav("Tools & Frameworks").click();
  await page.getByRole("heading", { name: "Tools & Frameworks" }).waitFor();
  await shot("06-tools");

  await nav("Term Glossary").click();
  await page.getByRole("heading", { name: "Term Glossary" }).waitFor();
  await shot("07-glossary");

  await nav("API Explorer").click();
  await page.getByRole("table", { name: "API operations" }).waitFor();
  await shot("08-api-explorer");

  await nav("Check My Understanding").click();
  await page.getByRole("heading", { name: "Check My Understanding" }).waitFor();
  await shot("09-check-my-understanding");

} finally {
  await browser.close();
}
// The phone check uses a fresh page at 390px, so the measurement is not skewed by the desktop layout.
const phoneBrowser = await chromium.launch();
const phone = await (await phoneBrowser.newContext({ viewport: { width: 390, height: 844 }, reducedMotion: "reduce" })).newPage();
await phone.goto(base);
await phone.locator("#api-key").fill(operatorKey);
await phone.getByRole("button", { name: "Connect" }).click();
await phone.getByRole("list", { name: "Pipeline stages" }).waitFor();
await phone.waitForTimeout(400);
await phone.screenshot({ path: resolve(outDir, "10-mobile-pipeline.png"), fullPage: true });
captured.push("10-mobile-pipeline");
const overflow = await phone.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
console.log(`mobile horizontal overflow: ${overflow}px`);
await phoneBrowser.close();
console.log(`captured ${captured.length} screenshots into ${outDir}`);
