import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import HomePage from "@/app/page";

describe("HomePage", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("shows health status when the API responds", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({ status: "ok", mysql: "ok", redis: "ok" }),
      }),
    );

    render(<HomePage />);

    expect(screen.getByRole("status")).toHaveTextContent("Checking API health...");
    expect(await screen.findByLabelText("health result")).toBeInTheDocument();
    expect(screen.getByText("Overall status")).toBeInTheDocument();
    expect(screen.getByText("MySQL")).toBeInTheDocument();
    expect(screen.getByText("Redis")).toBeInTheDocument();
    expect(screen.getAllByText("OK")).toHaveLength(3);
    expect(fetch).toHaveBeenCalledWith("/api/v1/health", expect.objectContaining({ cache: "no-store" }));
  });

  it("shows an error when the API cannot be reached", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("Network error")));

    render(<HomePage />);

    expect(await screen.findByRole("alert")).toHaveTextContent("Health check failed");
    expect(screen.getByText("Network error")).toBeInTheDocument();
  });
});
