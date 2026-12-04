import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { DebateFeed } from "./DebateFeed";
import { event, run } from "@/test/fixtures";

const base = {
  changes: new Map(),
  run: run(),
  replay: false,
  onDecide: () => {},
  deciding: false,
};

describe("DebateFeed", () => {
  it("shows an empty state before any event arrives", () => {
    render(<DebateFeed {...base} events={[]} />);
    expect(screen.getByText(/No events yet/)).toBeInTheDocument();
  });

  it("lists each event under its agent name, in a live region", () => {
    render(
      <DebateFeed
        {...base}
        events={[
          event({ id: 1, agent: "Base Scout", text: "Found 12 defenses." }),
          event({ id: 2, agent: "Battle Strategist", text: "Entering from the 9 o'clock side." }),
        ]}
      />,
    );
    const list = screen.getByRole("list", { name: "Agent events" });
    expect(list).toHaveAttribute("aria-live", "polite");
    expect(screen.getByText("Base Scout")).toBeInTheDocument();
    expect(screen.getByText("Battle Strategist")).toBeInTheDocument();
    expect(screen.getByText("Found 12 defenses.")).toBeInTheDocument();
  });

  it("says so when an agent gave no rationale, instead of inventing one", () => {
    render(<DebateFeed {...base} events={[event({ type: "plan", data: { rationale: "" } })]} />);
    expect(screen.getByText(/the agent gave no reason/)).toBeInTheDocument();
  });

  it("shows the reason an agent gave for a model step", () => {
    render(
      <DebateFeed
        {...base}
        events={[event({ type: "plan", data: { rationale: "The left side has fewer defenses." } })]}
      />,
    );
    expect(screen.getByText(/The left side has fewer defenses\./)).toBeInTheDocument();
  });

  it("labels a replayed feed", () => {
    render(<DebateFeed {...base} replay events={[event()]} />);
    expect(screen.getByText("Replay")).toBeInTheDocument();
  });

  it("offers Accept and Reject only when the run waits for the human", () => {
    const onDecide = vi.fn();
    const events = [event({ id: 7, type: "needs_human", text: "Needs your call." })];
    const { rerender } = render(
      <DebateFeed {...base} events={events} onDecide={onDecide} run={run({ status: "running" })} />,
    );
    expect(screen.queryByRole("button", { name: /Accept as is/ })).not.toBeInTheDocument();

    rerender(
      <DebateFeed
        {...base}
        events={events}
        onDecide={onDecide}
        run={run({ status: "awaiting_human" })}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: /Accept as is/ }));
    fireEvent.click(screen.getByRole("button", { name: /Reject plan/ }));
    expect(onDecide.mock.calls).toEqual([["accept"], ["reject"]]);
  });

  it("hides the decision buttons while replaying stored events", () => {
    render(
      <DebateFeed
        {...base}
        replay
        events={[event({ id: 7, type: "needs_human" })]}
        run={run({ status: "awaiting_human" })}
      />,
    );
    expect(screen.queryByRole("button", { name: /Accept as is/ })).not.toBeInTheDocument();
  });
});
