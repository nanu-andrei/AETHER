import { expect, test } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

test("M4 Experiment Lab: seed dataset, run deterministic recipe, verify claim qualifier & approve exact contribution", async ({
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
  const slug = `e2e-exp-${Date.now()}`;
  await page.locator("#project-slug").fill(slug);
  await page.locator("#project-name").fill(`Experiment Lab ${slug}`);
  await page.getByRole("button", { name: /Create & open workspace/i }).click();
  await expect(page).toHaveURL(/\/workspace\/\?project=/);

  const projectId = new URL(page.url()).searchParams.get("project");
  expect(projectId).toBeTruthy();

  await page.goto(`/experiments/?project=${encodeURIComponent(projectId!)}`, { waitUntil: "networkidle" });
  await expect(page.getByTestId("experiment-laboratory")).toBeVisible();

  await page.getByRole("button", { name: /Seed synthetic sample CSV/i }).click();
  await expect(page.getByTestId("dataset-inventory")).toContainText("12 rows");

  await page.getByRole("button", { name: /Execute deterministic recipe/i }).click();
  await expect(page.getByTestId("experiment-results-list")).toContainText("descriptive_stats_v1");

  await page.locator("#stage-claim-input").fill("Synthetic fixture csi variance mean is 0.50.");
  await page.getByRole("button", { name: /Verify & Stage Claim/i }).click();
  await expect(page.getByTestId("staged-claims-list")).toContainText("verified");

  await page
    .locator("#contrib-statement-input")
    .fill("Empirical descriptive baseline over registered synthetic variance scores.");
  await page.getByRole("button", { name: /Propose Contribution/i }).click();
  await expect(page.getByTestId("contributions-list")).toContainText("proposed");

  await page.getByRole("button", { name: /Approve exact contribution/i }).click();
  await expect(page.getByTestId("contributions-list")).toContainText("approved");

  expect(pageErrors).toEqual([]);
  expect(consoleErrors).toEqual([]);
});
