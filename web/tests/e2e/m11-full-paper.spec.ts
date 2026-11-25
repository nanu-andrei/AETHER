import { expect, test } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

test("M11 UI triggers full 20-stage paper pipeline, pauses for approval, and exports verified bundle", async ({
  page,
}) => {
  const tokenPath = path.resolve(__dirname, "../../../projects/.runtime/bootstrap.token");
  const bootstrapToken = fs.readFileSync(tokenPath, "utf-8").trim();

  await page.goto("/", { waitUntil: "networkidle" });
  await page.getByRole("button", { name: /Unlock session/i }).click();
  await page.locator("#bootstrap-token-input").fill(bootstrapToken);
  await page.getByRole("button", { name: "Authenticate" }).click();
  await expect(page.getByText("Session unlocked")).toBeVisible();

  await page.getByRole("button", { name: "New project" }).click();
  const slug = `e2e-full20-${Date.now()}`;
  await page.locator("#project-slug").fill(slug);
  await page.locator("#project-name").fill(`Full 20-Stage Paper ${slug}`);
  await page.getByRole("button", { name: /Create & open workspace/i }).click();
  await page.waitForURL(/\/workspace\//);

  await page.getByRole("button", { name: /Prepare Sample Fixture/i }).click();
  await expect(page.getByText(/Prepare Sample Fixture/i)).toBeEnabled({ timeout: 15000 });

  await page.getByRole("button", { name: /Start full 20-stage paper/i }).click();

  await expect(page.getByText("waiting approval")).toBeVisible({ timeout: 45000 });
  await expect(page.getByText(/final manuscript/i)).toBeVisible();
  await expect(page.getByText(/STG-19: succeeded/i)).toBeVisible();
  await expect(page.getByText(/STG-20: pending/i)).toBeVisible();
  await expect(page.getByText(/Evidence-Linked Section \(6\)/i)).toBeVisible({ timeout: 15000 });

  await page.getByRole("button", { name: /Approve exact revision/i }).click();
  await expect(page.getByText("completed verified")).toBeVisible({ timeout: 30000 });
  await expect(page.getByText(/STG-20: succeeded/i)).toBeVisible();
});
