import { expect, test } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

test("M5 Manuscript Studio & Review Tribunal: TipTap AST edit, Matplotlib figure, 6-perspective review & verified export", async ({
  page,
}) => {
  const tokenPath = path.resolve(__dirname, "../../../projects/.runtime/bootstrap.token");
  const bootstrapToken = fs.readFileSync(tokenPath, "utf-8").trim();

  const consoleErrors: string[] = [];
  const pageErrors: string[] = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") consoleErrors.push(msg.text());
  });
  page.on("pageerror", (err) => pageErrors.push(String(err)));

  await page.goto("/", { waitUntil: "networkidle" });
  await page.getByRole("button", { name: /Unlock session/i }).click();
  await page.locator("#bootstrap-token-input").fill(bootstrapToken);
  await page.getByRole("button", { name: "Authenticate" }).click();
  await expect(page.getByText("Session unlocked")).toBeVisible();

  await page.getByRole("button", { name: "New project" }).click();
  const slug = `e2e-m5-${Date.now()}`;
  await page.locator("#project-slug").fill(slug);
  await page.locator("#project-name").fill(`Manuscript M5 ${slug}`);
  await page.getByRole("button", { name: /Create & open workspace/i }).click();
  await expect(page).toHaveURL(/\/workspace\/\?project=/);

  const projectId = new URL(page.url()).searchParams.get("project");
  expect(projectId).toBeTruthy();

  // Seed synthetic workspace CSV & run recipe in Experiment Lab so numeric results exist
  await page.goto(`/experiments/?project=${encodeURIComponent(projectId!)}`, { waitUntil: "networkidle" });
  await page.getByRole("button", { name: /Seed synthetic sample CSV/i }).click();
  await expect(page.getByTestId("dataset-inventory")).toContainText("12 rows");
  await page.getByRole("button", { name: /Execute deterministic recipe/i }).click();
  await expect(page.getByTestId("experiment-results-list")).toContainText("descriptive_stats_v1");

  // Open Manuscript Studio -> select numeric result -> generate Matplotlib figure -> save section AST
  await page.goto(`/manuscript/?project=${encodeURIComponent(projectId!)}`, { waitUntil: "networkidle" });
  await expect(page.getByTestId("manuscript-studio")).toBeVisible();
  await expect(page.getByTestId("tiptap-editor-shell")).toBeVisible();

  const firstResultCheckbox = page.getByTestId("grounding-results-list").locator('input[type="checkbox"]').first();
  await firstResultCheckbox.check();

  await page.getByRole("button", { name: /Generate Metrics Figure/i }).click();
  await expect(page.getByTestId("generated-figures-list")).toContainText("PNG ");

  await page.getByRole("button", { name: /Save Section AST/i }).click();
  await expect(page.getByTestId("rendered-markdown-preview")).toContainText("Reported metric value:");

  // Save a minimal Methodology section too so 6-perspective review passes without blocking issues
  await page.getByRole("button", { name: /^Methodology/ }).click();
  await page.getByRole("button", { name: /Save Section AST/i }).click();
  await expect(page.getByRole("status")).toContainText("Saved section revision");

  // Navigate to Review Tribunal -> run 6-perspective review -> approve exact hash -> export verified bundle
  await page.getByRole("link", { name: /Open Review Tribunal/i }).click();
  await expect(page.getByTestId("review-tribunal")).toBeVisible();

  await page.getByRole("button", { name: /Run 6-Perspective Review/i }).click();
  await expect(page.getByRole("status")).toContainText("0 blocking");

  await page.getByRole("button", { name: /Approve Exact Manuscript/i }).click();
  await expect(page.getByTestId("final-approval-panel")).toContainText("approved");

  await page.getByRole("button", { name: /Export Verified Bundle/i }).click();
  await expect(page.getByTestId("export-bundle-result")).toContainText("VERIFIED");
  await expect(page.getByTestId("export-bundle-result")).toContainText("paper.tex");
  await expect(page.getByRole("link", { name: /Download Sanitized ZIP/i })).toBeVisible();

  expect(pageErrors).toEqual([]);
  expect(consoleErrors).toEqual([]);
});
