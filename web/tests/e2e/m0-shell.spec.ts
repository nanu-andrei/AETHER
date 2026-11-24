import { expect, test } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

const ROUTES = [
  "/",
  "/workspace/",
  "/library/",
  "/evidence/",
  "/experiments/",
  "/manuscript/",
  "/review/",
  "/memory/",
  "/settings/",
] as const;

test("renders all 9 Observatory routes without CSP or console errors", async ({ page }) => {
  const consoleErrors: string[] = [];
  const pageErrors: string[] = [];
  const cspViolations: string[] = [];

  page.on("console", (msg) => {
    if (msg.type() === "error") {
      consoleErrors.push(msg.text());
    }
  });
  page.on("pageerror", (err) => {
    pageErrors.push(String(err));
  });

  await page.addInitScript(() => {
    window.addEventListener("securitypolicyviolation", (event) => {
      const target = document.documentElement;
      const existing = target.getAttribute("data-csp-violations") ?? "";
      const next = `${event.violatedDirective}:${event.blockedURI}`;
      target.setAttribute("data-csp-violations", existing ? `${existing};${next}` : next);
    });
  });

  for (const route of ROUTES) {
    const response = await page.goto(route, { waitUntil: "networkidle" });
    expect(response?.status()).toBe(200);
    await expect(page.locator("aside[aria-label='Primary navigation'] nav")).toBeVisible();
    await expect(page.locator("main h1")).toBeVisible();

    const violations = await page.evaluate(() =>
      document.documentElement.getAttribute("data-csp-violations"),
    );
    if (violations) {
      cspViolations.push(`${route} -> ${violations}`);
    }
    expect(cspViolations, `CSP violations detected: ${cspViolations.join(", ")}`).toEqual([]);
    expect(pageErrors, `Uncaught page errors: ${pageErrors.join(", ")}`).toEqual([]);
    expect(consoleErrors, `Console errors: ${consoleErrors.join(", ")}`).toEqual([]);
    await expect(page.getByText(/ok · v0\.1\.0/)).toBeVisible();
  }

  await page.goto("/", { waitUntil: "networkidle" });
  await page.getByRole("link", { name: "Mnemosyne" }).click();
  await expect(page).toHaveURL(/\/memory\/$/);
  await expect(page.locator("main h1")).toBeVisible();
  expect(consoleErrors).toEqual([]);

  const accessibilityScan = await new AxeBuilder({ page }).analyze();
  expect(accessibilityScan.violations).toEqual([]);
});
