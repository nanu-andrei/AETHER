import { expect, test } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

test("M6 Mnemosyne Atlas: capture snapshot, recall & plan revision, evaluate & activate policy, rebuild graph & export Obsidian vault", async ({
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
  const slug = `e2e-m6-${Date.now()}`;
  await page.locator("#project-slug").fill(slug);
  await page.locator("#project-name").fill(`Mnemosyne M6 ${slug}`);
  await page.getByRole("button", { name: /Create & open workspace/i }).click();
  await expect(page).toHaveURL(/\/workspace\/\?project=/);

  const projectId = new URL(page.url()).searchParams.get("project");
  expect(projectId).toBeTruthy();

  // Save a manuscript section so Mnemosyne has real domain ancestry to snapshot & traverse
  await page.goto(`/manuscript/?project=${encodeURIComponent(projectId!)}`, { waitUntil: "networkidle" });
  await page.getByRole("button", { name: /Save Section AST/i }).click();
  await expect(page.getByRole("status")).toContainText("Saved section revision");

  // Open Mnemosyne Atlas (/memory/)
  await page.goto(`/memory/?project=${encodeURIComponent(projectId!)}`, { waitUntil: "networkidle" });
  await expect(page.getByTestId("mnemosyne-atlas")).toBeVisible();
  await expect(page.getByTestId("memory-reactflow")).toBeVisible();

  await page.getByRole("button", { name: /Capture Snapshot/i }).click();
  await expect(page.getByRole("status")).toContainText("Captured immutable main snapshot");

  await page.getByRole("button", { name: /Plan Revision/i }).click();
  await expect(page.getByRole("status")).toContainText("Created revision plan");

  await page.getByRole("button", { name: /Propose Lesson/i }).click();
  await expect(page.getByRole("status")).toContainText("Proposed scoped lesson");

  await page.getByRole("button", { name: /Evaluate Policy Candidate/i }).click();
  await expect(page.getByTestId("policies-list")).toContainText("eligible");

  await page.getByRole("button", { name: /Approve & Activate/i }).click();
  await expect(page.getByTestId("policies-list")).toContainText("active");

  await page.getByRole("button", { name: /Rebuild Graph/i }).click();
  await expect(page.getByRole("status")).toContainText("Rebuilt graph generation");

  await page.getByRole("button", { name: /Export Obsidian Vault/i }).click();
  await expect(page.getByRole("status")).toContainText("Obsidian Markdown notes");

  expect(pageErrors).toEqual([]);
  expect(consoleErrors).toEqual([]);
});
