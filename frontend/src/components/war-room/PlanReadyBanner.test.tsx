import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { run, script } from "@/test/fixtures";
import type { Run } from "@/lib/types";
import { PlanReadyBanner } from "./PlanReadyBanner";

function Page({ value }: { value: Run }) {
  return <PlanReadyBanner run={value} />;
}

function draw(first: Run) {
  const view = render(
    <MemoryRouter initialEntries={["/war-room/r1"]}>
      <Routes>
        <Route path="/war-room/:id" element={<Page value={first} />} />
        <Route path="/blueprint/:id" element={<p>Attack plan page</p>} />
      </Routes>
    </MemoryRouter>,
  );
  const update = (next: Run) =>
    view.rerender(
      <MemoryRouter initialEntries={["/war-room/r1"]}>
        <Routes>
          <Route path="/war-room/:id" element={<Page value={next} />} />
          <Route path="/blueprint/:id" element={<p>Attack plan page</p>} />
        </Routes>
      </MemoryRouter>,
    );
  return update;
}

describe("after the debate", () => {
  it("says the script is being written while it is", () => {
    draw(run({ status: "approved", script_status: "running", auto_script: true }));
    expect(screen.getByRole("status")).toHaveTextContent("writing the attack script");
  });

  it("opens the attack plan by itself once the script it watched being written is ready", () => {
    const update = draw(run({ status: "approved", script_status: "running", auto_script: true }));
    update(run({ status: "approved", script_status: "approved", script, auto_script: true }));
    expect(screen.getByText("Attack plan page")).toBeInTheDocument();
  });

  it("does not jump away from an old run: it offers a link instead", () => {
    draw(run({ status: "approved", script_status: "approved", script, auto_script: true }));
    const open = screen.getByRole("button", { name: "Open the attack plan" });
    expect(open.closest("a")).toHaveAttribute("href", "/blueprint/r1");
  });

  it("says what to do when the script failed", () => {
    draw(run({ status: "approved", script_status: "failed", script_error: "Budget reached." }));
    expect(screen.getByRole("alert")).toHaveTextContent("Budget reached.");
    expect(
      screen.getByRole("button", { name: "Try again on the attack plan" }),
    ).toBeInTheDocument();
  });
});
