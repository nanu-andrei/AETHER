import React from "react";
import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import { AetherShell } from "@/components/aether-shell";
import LaunchpadPage from "@/app/page";

vi.mock("next/navigation", () => ({
  usePathname: () => "/",
}));

describe("AETHER M0 shell", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          status: "ok",
          worker_status: "offline",
          release_version: "0.1.0",
        }),
      }),
    );
  });

  it("renders all nine primary navigation routes and launchpad CTA", async () => {
    render(
      <AetherShell>
        <LaunchpadPage />
      </AetherShell>,
    );
    expect(screen.getByTestId("aether-shell")).toBeInTheDocument();
    expect(screen.getByTestId("project-launchpad")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "New project" })).toBeEnabled();
    expect(screen.getAllByRole("link").length).toBeGreaterThanOrEqual(9);
    await waitFor(() => expect(screen.getByText(/ok · v0\.1\.0/)).toBeInTheDocument());
  });
});
