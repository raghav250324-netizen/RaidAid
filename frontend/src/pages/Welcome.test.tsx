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
  it("shows 'Not measured yet' with the command, and no chips, when no benchmark has run", async () => {
    vi.spyOn(api, "benchmark").mockResolvedValue({
      status: "not_measured",
      command: "cd backend; uv run python ../scripts/benchmark.py",
    });
    draw();
    expect(await screen.findByText(/Not measured yet/)).toBeInTheDocument();
    expect(screen.getByText(/scripts\/benchmark\.py/)).toBeInTheDocument();
    expect(screen.queryByRole("list", { name: "Measured results" })).not.toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("has one h1 with the tagline and one primary button, and no chips when the server is down", async () => {
    vi.spyOn(api, "benchmark").mockRejectedValue(new ApiError("none", 500));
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
