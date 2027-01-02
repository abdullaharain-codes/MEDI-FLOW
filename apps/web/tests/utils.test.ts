import { describe, expect, it } from "vitest";

import { cn } from "@/lib/utils";

describe("cn (design.md custom tokens with tailwind-merge)", () => {
  it("keeps custom font-size classes alongside custom text-* color classes", () => {
    expect(cn("text-page-title font-semibold text-foreground")).toBe(
      "text-page-title font-semibold text-foreground",
    );
    expect(cn("mb-4 text-center text-section font-semibold text-primary")).toBe(
      "mb-4 text-center text-section font-semibold text-primary",
    );
  });

  it("still merges real conflicts and keeps custom radii", () => {
    expect(cn("text-page-title", "text-2xl", "text-primary")).toBe(
      "text-2xl text-primary",
    );
    expect(cn("rounded-control", "rounded-card")).toBe("rounded-card");
  });
});
