import { expect, test } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

test("M7 Scriptorium: ICORE rank verification, StyleProfile approval, pattern cards, originality & rubric review", async ({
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
  const slug = `e2e-m7-${Date.now()}`;
  await page.locator("#project-slug").fill(slug);
  await page.locator("#project-name").fill(`Scriptorium M7 ${slug}`);
  await page.getByRole("button", { name: /Create & open workspace/i }).click();
  await expect(page).toHaveURL(/\/workspace\/\?project=/);

  const projectId = new URL(page.url()).searchParams.get("project");
  expect(projectId).toBeTruthy();

  // Register a workshop paper in Literature Vault and verify ICORE2026 rejects non-main-track workshops
  await page.goto(`/library/?project=${encodeURIComponent(projectId!)}`, { waitUntil: "networkidle" });
  await page.getByRole("button", { name: "Add offline paper" }).click();
  await page.locator("#manual-paper-title").fill("Workshop Demo Note");
  await page.getByRole("button", { name: "Register paper" }).click();
  await expect(page.getByTestId("paper-list")).toContainText("Workshop Demo Note");

  await page.getByLabel("Exemplar venue").fill("MobiCom Workshop");
  await page.getByRole("button", { name: /Verify Exemplar Rank/i }).click();
  await expect(page.getByTestId("exemplar-verifier")).toContainText("rejected");

  // Author original section + Build & Approve StyleProfile in Manuscript Studio
  await page.goto(`/manuscript/?project=${encodeURIComponent(projectId!)}`, { waitUntil: "networkidle" });
  await page.getByRole("button", { name: /Save Section AST/i }).click();
  await expect(page.getByRole("status")).toContainText("Saved section revision");

  await page.getByRole("button", { name: /Build Style Profile/i }).click();
  await expect(page.getByTestId("publication-craft-panel")).toContainText("calibration=uncalibrated");
  await page.getByRole("button", { name: /Approve Profile/i }).click();
  await expect(page.getByTestId("publication-craft-panel")).toContainText("status=active");

  // Run Originality Check & Publication Style Rubric inside Review Tribunal
  await page.goto(`/review/?project=${encodeURIComponent(projectId!)}`, { waitUntil: "networkidle" });
  await page.getByRole("button", { name: /Run Originality Check/i }).click();
  await expect(page.getByTestId("style-originality-panel")).toContainText("Originality: clear");
  await page.getByRole("button", { name: /Run Style Review/i }).click();
  await expect(page.getByTestId("style-originality-panel")).toContainText("/100");

  expect(pageErrors).toEqual([]);
  expect(consoleErrors).toEqual([]);
});
