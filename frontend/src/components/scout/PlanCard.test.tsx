import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { api } from "@/lib/api";
import { usage } from "@/test/fixtures";
import { callsLeftText } from "@/components/CallsLeft";
import { PlanCard } from "./PlanCard";

function draw(onStart = vi.fn().mockResolvedValue(null)) {
  vi.spyOn(api, "usage").mockResolvedValue(
    usage({ remaining_live_calls: 41, remaining_calls_today: 280 }),
  );
  render(
    <PlanCard
      roast={false}
      roasted={false}
      starting={false}
      canStart
      onStart={onStart}
      onReset={vi.fn()}
    />,
  );
  return onStart;
}

describe("PlanCard", () => {
  it("starts with the player tag", async () => {
    const onStart = draw();
    fireEvent.change(screen.getByLabelText("Your player tag"), { target: { value: "#2PP" } });
    fireEvent.click(screen.getByRole("button", { name: "Plan the attack" }));
    await vi.waitFor(() => expect(onStart).toHaveBeenCalledWith({ player_tag: "#2PP" }));
  });

  it("checks the tag shape before asking the server", () => {
    const onStart = draw();
    fireEvent.click(screen.getByRole("button", { name: "Plan the attack" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Enter your player tag");
    expect(onStart).not.toHaveBeenCalled();
  });

  it("when the tag lookup fails it says why and switches to a typed army in one click", async () => {
    draw(vi.fn().mockResolvedValue("Could not reach the Clash of Clans API. Try again."));
    fireEvent.change(screen.getByLabelText("Your player tag"), { target: { value: "#2PP" } });
    fireEvent.click(screen.getByRole("button", { name: "Plan the attack" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Could not reach the Clash of Clans API",
    );
    fireEvent.click(screen.getByRole("button", { name: "Type my army instead" }));
    expect(screen.getByRole("radio", { name: "Type my army" })).toHaveAttribute(
      "aria-checked",
      "true",
    );
    expect(screen.getByLabelText("Your Town Hall level")).toBeInTheDocument();
  });

  it("a typed army needs a Town Hall first", () => {
    const onStart = draw();
    fireEvent.click(screen.getByRole("radio", { name: "Type my army" }));
    fireEvent.click(screen.getByRole("button", { name: "Plan the attack" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Enter your Town Hall level");
    expect(onStart).not.toHaveBeenCalled();
  });

  it("shows the model calls left", async () => {
    draw();
    expect(
      await screen.findByText(/Model calls left: 41 on this server, 280 today/),
    ).toBeInTheDocument();
  });
});

describe("calls left", () => {
  it("says so in Replay mode instead of counting", () => {
    expect(callsLeftText(usage({ replay_mode: true }))).toMatch(/Replay mode/);
    expect(callsLeftText(usage({ live_calls: 3, max_live_calls: 10, replay_mode: false }))).toBe(
      "Model calls left: 7 on this server.",
    );
  });
});
