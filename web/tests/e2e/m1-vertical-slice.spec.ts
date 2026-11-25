import { expect, test } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

test("M1 vertical slice: unlock session, create sample project, run worker, inspect SSE & approve", async ({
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
  await expect(page.getByText(/online/i)).toBeVisible();

  // 1. Unlock local loopback session via UI bootstrap form
  await page.getByRole("button", { name: /Unlock session/i }).click();
  await page.locator("#bootstrap-token-input").fill(bootstrapToken);
  await page.getByRole("button", { name: "Authenticate" }).click();
  await expect(page.getByText("Session unlocked")).toBeVisible();

  // 2. Create isolated sample workspace via Launchpad wizard
  await page.getByRole("button", { name: "New project" }).click();
  const uniqueSlug = `e2e-csi-${Date.now()}`;
  await page.locator("#project-slug").fill(uniqueSlug);
  await page.locator("#project-name").fill(`E2E Sample ${uniqueSlug}`);
  await page.getByRole("button", { name: /Create & open workspace/i }).click();

  // 3. Arrives on Mission Control (/workspace/?project=...) and starts vertical slice
  await expect(page).toHaveURL(/\/workspace\/\?project=/);
  await expect(page.getByTestId("mission-control")).toBeVisible();
  await page.getByRole("button", { name: /Start vertical slice/i }).click();

  // 4. Live worker runs all stages, SSE updates UI, pauses at human approval gate
  await expect(page.getByTestId("pending-approval-gate")).toBeVisible({ timeout: 25_000 });
  await expect(page.getByText(/Verified Evidence Spans \(/)).toBeVisible();
  await expect(page.getByText(/Deterministic Experiment Metrics \(5\)/)).toBeVisible();
  await expect(page.getByText(/83\.3%/)).toBeVisible();
  await expect(page.getByText(/Sample workspace · synthetic research/)).toBeVisible();

  // 5. Approve exact revision hash -> worker resumes LangGraph interrupt -> completed verified
  await page.getByRole("button", { name: /Approve exact revision/i }).click();
  await expect(page.getByText(/completed verified/i)).toBeVisible({ timeout: 20_000 });

  // 6. Browser refresh retains authenticated session (via /auth/session) and completed state
  await page.reload({ waitUntil: "networkidle" });
  await expect(page.getByText("Session unlocked")).toBeVisible();
  await expect(page.getByText(/completed verified/i)).toBeVisible();

  expect(pageErrors).toEqual([]);
  expect(consoleErrors).toEqual([]);
});
