import { expect, test } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import fs from "node:fs";
import path from "node:path";

const SCREENSHOT_DIR = path.resolve(__dirname, "../../../artifacts/screenshots/m8");

const PROJECT_ROUTES = [
  { name: "01-launchpad", path: "/", withProject: false },
  { name: "02-workspace", path: "/workspace/", withProject: true },
  { name: "03-library", path: "/library/", withProject: true },
  { name: "04-evidence", path: "/evidence/", withProject: true },
  { name: "05-experiments", path: "/experiments/", withProject: true },
  { name: "06-manuscript", path: "/manuscript/", withProject: true },
  { name: "07-review", path: "/review/", withProject: true },
  { name: "08-memory", path: "/memory/", withProject: true },
  { name: "09-settings", path: "/settings/", withProject: false },
] as const;

test("M8 Observatory visual, responsive, accessibility, low-effects, and isolation audit", async ({
  page,
}) => {
  test.setTimeout(120_000);
  fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });

  const tokenPath = path.resolve(__dirname, "../../../projects/.runtime/bootstrap.token");
  const bootstrapToken = fs.readFileSync(tokenPath, "utf-8").trim();

  const consoleErrors: string[] = [];
  const pageErrors: string[] = [];
  const externalRequests: string[] = [];

  page.on("console", (msg) => {
    if (msg.type() === "error") consoleErrors.push(msg.text());
  });
  page.on("pageerror", (err) => pageErrors.push(String(err)));
  page.on("request", (req) => {
    const url = new URL(req.url());
    if (
      (url.protocol === "http:" || url.protocol === "https:") &&
      url.hostname !== "127.0.0.1" &&
      url.hostname !== "localhost"
    ) {
      externalRequests.push(req.url());
    }
  });

  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/", { waitUntil: "networkidle" });

  // Above-the-fold editorial hero verification at 1440x900
  await expect(page.getByTestId("observatory-hero-field")).toHaveAttribute(
    "data-effects-mode",
    "full",
  );
  const heroBox = await page.getByRole("heading", { level: 1 }).boundingBox();
  expect(heroBox).toBeTruthy();
  expect(heroBox!.y).toBeLessThan(350);
  const newProjectBtnBox = await page.getByRole("button", { name: "New project" }).boundingBox();
  expect(newProjectBtnBox).toBeTruthy();
  expect(newProjectBtnBox!.y + newProjectBtnBox!.height).toBeLessThan(900);

  // Unlock session & create a populated vertical-slice project for real screenshots
  await page.getByRole("button", { name: /Unlock session/i }).click();
  await page.locator("#bootstrap-token-input").fill(bootstrapToken);
  await page.getByRole("button", { name: "Authenticate" }).click();
  await expect(page.getByText("Session unlocked")).toBeVisible();

  await page.getByRole("button", { name: "New project" }).click();
  const slug = `e2e-m8-${Date.now()}`;
  await page.locator("#project-slug").fill(slug);
  await page.locator("#project-name").fill(`Observatory Audit ${slug}`);
  await page.getByRole("button", { name: /Create & open workspace/i }).click();
  await expect(page).toHaveURL(/\/workspace\/\?project=/);
  const projectId = new URL(page.url()).searchParams.get("project")!;
  expect(projectId).toBeTruthy();

  await page.getByRole("button", { name: /Start vertical slice/i }).click();
  await expect(page.getByTestId("pending-approval-gate")).toBeVisible({ timeout: 25_000 });
  await page.getByRole("button", { name: /Approve exact revision/i }).click();
  await expect(page.getByText(/completed verified/i)).toBeVisible({ timeout: 20_000 });

  const perfMetrics: Array<{ route: string; loadMs: number; overflow: boolean; axeViolations: number }> = [];

  // Desktop 1440x900 dark audit + screenshots across all 9 Observatory screens
  for (const route of PROJECT_ROUTES) {
    const targetUrl = route.withProject
      ? `${route.path}?project=${encodeURIComponent(projectId)}`
      : route.path;
    const t0 = Date.now();
    const res = await page.goto(targetUrl, { waitUntil: "load" });
    await expect(page.locator("main h1")).toBeVisible();
    const loadMs = Date.now() - t0;
    expect(res?.status()).toBe(200);
    expect(loadMs).toBeLessThan(5000);
    await page.waitForTimeout(450);

    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth + 1,
    );
    expect(overflow, `Horizontal overflow on ${route.name} at 1440x900`).toBe(false);

    const axe = await new AxeBuilder({ page }).analyze();
    expect(axe.violations, `Axe violations on ${route.name} (dark)`).toEqual([]);

    perfMetrics.push({
      route: route.name,
      loadMs,
      overflow,
      axeViolations: axe.violations.length,
    });

    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, `${route.name}-desktop-1440.png`),
      fullPage: false,
    });
  }

  // Light theme + contrast check on Launchpad & Manuscript Studio
  await page.goto("/", { waitUntil: "networkidle" });
  await page.getByRole("button", { name: /Light theme/i }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  const lightLaunchpadAxe = await new AxeBuilder({ page }).analyze();
  expect(lightLaunchpadAxe.violations, "Axe violations on Launchpad (light)").toEqual([]);
  await page.screenshot({
    path: path.join(SCREENSHOT_DIR, "01-launchpad-light-1440.png"),
    fullPage: false,
  });

  await page.goto(`/manuscript/?project=${encodeURIComponent(projectId)}`, {
    waitUntil: "networkidle",
  });
  const lightManuscriptAxe = await new AxeBuilder({ page }).analyze();
  expect(lightManuscriptAxe.violations, "Axe violations on Manuscript (light)").toEqual([]);
  await page.screenshot({
    path: path.join(SCREENSHOT_DIR, "06-manuscript-light-1440.png"),
    fullPage: false,
  });

  // Restore Obsidian dark and test Low-Effects toggle
  await page.getByRole("button", { name: /Obsidian theme/i }).click();
  await page.goto("/", { waitUntil: "load" });
  await expect(page.locator("main h1")).toBeVisible();
  await page.getByRole("button", { name: /Full effects — switch to low effects/i }).click();
  await expect(page.locator("html")).toHaveAttribute("data-effects", "low");
  await expect(page.getByTestId("observatory-hero-field")).toHaveAttribute(
    "data-effects-mode",
    "static",
  );
  await page.screenshot({
    path: path.join(SCREENSHOT_DIR, "01-launchpad-low-effects-1440.png"),
    fullPage: false,
  });
  await page.getByRole("button", { name: /Low effects — switch to full effects/i }).click();

  // Keyboard Tab traversal sanity check
  await page.keyboard.press("Tab");
  const activeTag = await page.evaluate(() => document.activeElement?.tagName ?? "");
  expect(["A", "BUTTON", "INPUT"]).toContain(activeTag);

  // Desktop 1920x1080 & Tablet 1024x768 Launchpad checks
  await page.setViewportSize({ width: 1920, height: 1080 });
  await page.goto("/", { waitUntil: "load" });
  await expect(page.locator("main h1")).toBeVisible();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1),
  ).toBe(false);
  await page.screenshot({
    path: path.join(SCREENSHOT_DIR, "01-launchpad-desktop-1920.png"),
    fullPage: false,
  });

  await page.setViewportSize({ width: 1024, height: 768 });
  await page.goto(`/workspace/?project=${encodeURIComponent(projectId)}`, {
    waitUntil: "load",
  });
  await expect(page.locator("main h1")).toBeVisible();
  await page.waitForTimeout(250);
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1),
  ).toBe(false);
  await page.screenshot({
    path: path.join(SCREENSHOT_DIR, "02-workspace-tablet-1024.png"),
    fullPage: false,
  });

  // Mobile 390x844 responsive drawer + zero overflow sweep across all 9 routes
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/", { waitUntil: "load" });
  await expect(page.locator("main h1")).toBeVisible();
  await page.waitForTimeout(200);
  await page.screenshot({
    path: path.join(SCREENSHOT_DIR, "01-launchpad-mobile-390.png"),
    fullPage: false,
  });

  await page.getByRole("button", { name: "Open navigation menu" }).click();
  await expect(page.getByRole("navigation", { name: "Mobile navigation" })).toBeVisible();
  await page.screenshot({
    path: path.join(SCREENSHOT_DIR, "00-mobile-drawer-390.png"),
    fullPage: false,
  });
  await page.getByRole("button", { name: "Close navigation menu" }).click();

  for (const route of PROJECT_ROUTES) {
    const targetUrl = route.withProject
      ? `${route.path}?project=${encodeURIComponent(projectId)}`
      : route.path;
    await page.goto(targetUrl, { waitUntil: "load" });
    await expect(page.locator("main h1")).toBeVisible();
    await page.waitForTimeout(200);
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth + 1,
    );
    expect(overflow, `Horizontal overflow on ${route.name} at mobile 390x844`).toBe(false);
  }

  fs.writeFileSync(
    path.join(SCREENSHOT_DIR, "audit-metrics.json"),
    JSON.stringify({ projectId, routes: perfMetrics }, null, 2),
    "utf-8",
  );

  expect(externalRequests, `Unexpected external network calls: ${externalRequests.join(", ")}`).toEqual([]);
  expect(pageErrors, `Uncaught page errors: ${pageErrors.join(", ")}`).toEqual([]);
  expect(consoleErrors, `Console errors: ${consoleErrors.join(", ")}`).toEqual([]);
});
