import { expect, test } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { join } from "node:path";

const operatorKey = process.env.P46_OPERATOR_KEY ?? "";

test("a refused key is not accepted and the workspace stays locked", async ({ page }) => {
  await page.goto("/");
  await page.locator("#api-key").fill("this-key-does-not-exist-0000000000");
  await page.getByRole("button", { name: "Connect" }).click();
  await expect(page.getByRole("alert")).toContainText("not accepted");
});

test("the knowledge base menu lists its items in order and the quiz sits at the bottom", async ({ page }) => {
  await page.goto("/");
  const labels = await page.locator("nav[aria-label='Main navigation'] .nav-item").allTextContents();
  const trimmed = labels.map((label) => label.trim());
  const knowledge = trimmed.indexOf("About this Project");
  expect(trimmed.slice(knowledge, knowledge + 6)).toEqual([
    "About this Project", "From the Book", "Code Explained", "Tools & Frameworks", "Term Glossary", "API Explorer",
  ]);
  await expect(page.locator(".sidebar-bottom .nav-item")).toHaveText("Check My Understanding");
});

test("connected operator sees the animated pipeline and a deploy gate", async ({ page }) => {
  expect(operatorKey, "P46_OPERATOR_KEY must be supplied for the running stack").not.toBe("");
  await page.goto("/");
  await page.locator("#api-key").fill(operatorKey);
  await page.getByRole("button", { name: "Connect" }).click();
  await page.getByRole("button", { name: "Load scenario runs" }).click();
  await expect(page.getByRole("list", { name: "Pipeline stages" })).toBeVisible();
  await expect(page.getByRole("table", { name: "Gate results" })).toBeVisible();
  const folder = process.env.P46_SCREENSHOT_DIR || "../docs/screenshots";
  mkdirSync(folder, { recursive: true });
  await page.screenshot({ path: join(folder, "container-pipeline.png"), fullPage: true });
});

test("the quiz grades a track once every question is answered", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Check My Understanding" }).click();
  const grade = page.getByRole("button", { name: "Check all 7 answers" });
  await expect(grade).toBeDisabled();
  const questions = page.locator("article.question");
  for (let index = 0; index < 7; index += 1) {
    await questions.nth(index).getByRole("button").first().click();
  }
  await expect(grade).toBeEnabled();
  await grade.click();
  await expect(page.getByRole("status")).toContainText("correct");
});
