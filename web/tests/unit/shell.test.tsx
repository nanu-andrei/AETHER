import React from "react";
import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import { AetherProviders } from "@/components/providers";
import { AetherShell } from "@/components/aether-shell";
import LaunchpadPage from "@/app/page";

vi.mock("next/navigation", () => ({
  usePathname: () => "/",
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
}));

describe("AETHER M1 shell", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation((input: string | URL | Request) => {
        const url = String(input);
        if (url.includes("/api/v1/auth/session")) {
          return Promise.resolve({
            ok: true,
            status: 200,
            json: async () => ({ authenticated: false, csrf_token: null, expires_at: null }),
          });
        }
        return Promise.resolve({
          ok: true,
          json: async () => ({
            status: "ok",
            worker_status: "online",
            release_version: "0.1.0",
          }),
        });
      }),
    );
  });

  it("renders all nine primary navigation routes and launchpad CTA", async () => {
    render(
      <AetherProviders>
        <AetherShell>
          <LaunchpadPage />
        </AetherShell>
      </AetherProviders>,
    );
    expect(screen.getByTestId("aether-shell")).toBeInTheDocument();
    expect(screen.getByTestId("project-launchpad")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "New project" })).toBeEnabled();
    expect(screen.getAllByRole("link").length).toBeGreaterThanOrEqual(9);
    await waitFor(() => expect(screen.getByText(/ok · v0\.1\.0/)).toBeInTheDocument());
  });
});
