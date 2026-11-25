import { expect, test } from "@playwright/test";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

test("M3 Evidence Atlas: upload PDF, rebuild hybrid index, inspect RRF+rerank provenance, context & negative gate", async ({
  page,
}, testInfo) => {
  const tokenPath = path.resolve(__dirname, "../../../projects/.runtime/bootstrap.token");
  const bootstrapToken = fs.readFileSync(tokenPath, "utf-8").trim();
  const venvPython = path.resolve(__dirname, "../../../.venv/Scripts/python.exe");
  const samplePdfPath = testInfo.outputPath("m3-rag-study.pdf");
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
  const slug = `e2e-ev-${Date.now()}`;
  await page.locator("#project-slug").fill(slug);
  await page.locator("#project-name").fill(`Evidence Atlas ${slug}`);
  await page.getByRole("button", { name: /Create & open workspace/i }).click();
  await expect(page).toHaveURL(/\/workspace\/\?project=/);

  const projectId = new URL(page.url()).searchParams.get("project");
  expect(projectId).toBeTruthy();

  // Register paper + upload real PDF via Literature Vault
  await page.goto(`/library/?project=${encodeURIComponent(projectId!)}`, { waitUntil: "networkidle" });
  await page.getByRole("button", { name: "Add offline paper" }).click();
  await page.locator("#manual-paper-title").fill("Wi-Fi CSI Subcarrier Variance Study");
  await page.getByRole("button", { name: "Register paper" }).click();
  await expect(page.getByTestId("paper-list")).toContainText("Wi-Fi CSI Subcarrier Variance Study");
  await page.locator('input[type="file"][accept=".pdf,application/pdf"]').setInputFiles(samplePdfPath);
  await expect(page.getByText("Verified immutable PDF")).toBeVisible({ timeout: 15_000 });

  // Open Evidence Atlas (/evidence/?project=...), rebuild index, and query hybrid+rerank
  await page.goto(`/evidence/?project=${encodeURIComponent(projectId!)}`, { waitUntil: "networkidle" });
  await expect(page.getByTestId("evidence-atlas")).toBeVisible();

  await page.getByRole("button", { name: /Parse & Rebuild Index/i }).click();
  await expect(page.getByTestId("retrieval-status-banner")).toContainText("Promoted staged index generation", {
    timeout: 15_000,
  });

  await page.locator("#evidence-query-input").fill("normalized subcarrier variance 5.2 GHz");
  await page.getByRole("button", { name: /Search Evidence/i }).click();
  await expect(page.getByTestId("retrieval-hit-list")).toContainText("normalized subcarrier variance");
  await expect(page.getByTestId("evidence-context-inspector")).toContainText("Exact Locator Provenance");
  await expect(page.getByTestId("evidence-context-inspector")).toContainText("Adjacent & Parent Section Context");

  // Negative unanswerable query triggers explicit Insufficient Evidence notice
  await page.locator("#evidence-query-input").fill("quantum chromodynamics quark gluon plasma confinement");
  await page.getByRole("button", { name: /Search Evidence/i }).click();
  await expect(page.getByTestId("insufficient-evidence-banner")).toBeVisible();

  expect(pageErrors).toEqual([]);
  expect(consoleErrors).toEqual([]);
});
