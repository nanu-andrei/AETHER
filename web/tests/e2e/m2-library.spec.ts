import { expect, test } from "@playwright/test";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

test("M2 Literature Vault: register offline paper, attach verified PDF, render PDF.js canvas, persist across reload", async ({
  page,
}, testInfo) => {
  const tokenPath = path.resolve(__dirname, "../../../projects/.runtime/bootstrap.token");
  const bootstrapToken = fs.readFileSync(tokenPath, "utf-8").trim();
  const venvPython = path.resolve(__dirname, "../../../.venv/Scripts/python.exe");
  const samplePdfPath = testInfo.outputPath("m2-local-study.pdf");
  execFileSync(venvPython, [
    "-c",
    `from pathlib import Path; from aether.services.sample_fixture import build_synthetic_pdf_bytes; Path(r'''${samplePdfPath}''').write_bytes(build_synthetic_pdf_bytes())`,
  ]);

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
  const slug = `e2e-vault-${Date.now()}`;
  await page.locator("#project-slug").fill(slug);
  await page.locator("#project-name").fill(`Vault Project ${slug}`);
  await page.getByRole("button", { name: /Create & open workspace/i }).click();
  await expect(page).toHaveURL(/\/workspace\/\?project=/, { timeout: 15_000 });

  const projectId = new URL(page.url()).searchParams.get("project");
  expect(projectId).toBeTruthy();

  await page.goto(`/library/?project=${encodeURIComponent(projectId!)}`, { waitUntil: "networkidle" });
  await expect(page.getByTestId("literature-vault")).toBeVisible();

  // Register offline paper with canonical DOI -> retraction status explicitly Unknown
  await page.getByRole("button", { name: "Add offline paper" }).click();
  await page.locator("#manual-paper-title").fill("Offline CSI Presence Evaluation");
  await page.locator("#manual-paper-doi").fill("10.1000/offline-csi-2024");
  await page.getByRole("button", { name: "Register paper" }).click();

  await expect(page.getByTestId("paper-list")).toContainText("Offline CSI Presence Evaluation");
  await expect(page.getByTestId("paper-list")).toContainText("Retraction: Unknown");

  // Attach verified local PDF -> renders PDF.js canvas under strict CSP
  const fileInput = page.locator('input[type="file"][accept=".pdf,application/pdf"]');
  await fileInput.setInputFiles(samplePdfPath);

  await expect(page.getByTestId("pdf-preview-panel")).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText("Verified immutable PDF")).toBeVisible();
  await expect(page.getByText("1 / 2")).toBeVisible({ timeout: 15_000 });
  await expect(page.getByTestId("pdf-preview-canvas")).toBeVisible();

  // Navigate to page 2 in PDF.js viewer
  await page.getByRole("button", { name: "Next PDF page" }).click();
  await expect(page.getByText("2 / 2")).toBeVisible({ timeout: 10_000 });

  // Reload confirms persistence across SQLite + blob store
  await page.reload({ waitUntil: "networkidle" });
  await expect(page.getByTestId("paper-list")).toContainText("Offline CSI Presence Evaluation");
  await expect(page.getByTestId("pdf-preview-panel")).toBeVisible({ timeout: 15_000 });

  expect(pageErrors).toEqual([]);
  expect(consoleErrors).toEqual([]);
});
