import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import Welcome from "@/pages/Welcome";
import { api, ApiError } from "@/lib/api";

beforeEach(() => vi.restoreAllMocks());

const draw = () =>
  render(
    <MemoryRouter>
      <Welcome />
    </MemoryRouter>,
  );

describe("Welcome", () => {
  it("has one h1 with the tagline and one primary button, and no chips without a benchmark", async () => {
    vi.spyOn(api, "benchmark").mockRejectedValue(new ApiError("none", 404));
    draw();
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
      "Four AI agents argue. You decide.",
    );
    const go = screen.getByRole("button", { name: "Scout a base" });
    expect(go.closest("a")).toHaveAttribute("href", "/scout");
    expect(screen.queryByRole("list", { name: "Measured results" })).not.toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});
