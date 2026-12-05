import { afterEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "./api";

const reply = (status: number, body: unknown, raw = false) =>
  vi.fn().mockResolvedValue({
    ok: status >= 200 && status < 300,
    status,
    json: () => (raw ? Promise.reject(new SyntaxError("not json")) : Promise.resolve(body)),
  });

afterEach(() => vi.unstubAllGlobals());

/** The ApiError a failing call rejects with. */
const failure = (call: Promise<unknown>) =>
  call.then(
    () => {
      throw new Error("expected the call to fail");
    },
    (e: unknown) => e as ApiError,
  );

describe("api client", () => {
  it("returns the parsed body on success and calls /api", async () => {
    const f = reply(200, { labels: ["Air Defense"] });
    vi.stubGlobal("fetch", f);
    expect(await api.labels()).toEqual({ labels: ["Air Defense"] });
    expect(f.mock.calls[0][0]).toBe("/api/scout/labels");
  });

  it("turns a network failure into a friendly ApiError with status 0", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    const err = await failure(api.usage());
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(0);
    expect(err.message).toMatch(/Cannot reach the server/);
  });

  it("shows the server's detail message for an error response", async () => {
    vi.stubGlobal("fetch", reply(409, { detail: "The clan is not in a war right now." }));
    const err = await failure(api.warTargets("#2PP"));
    expect(err.status).toBe(409);
    expect(err.message).toBe("The clan is not in a war right now.");
  });

  it("hides validation details behind a plain sentence", async () => {
    vi.stubGlobal("fetch", reply(422, { detail: [{ loc: ["body", "x"], msg: "raw detail" }] }));
    const err = await failure(api.rules());
    expect(err.message).toBe("Some of the values sent are not valid.");
    expect(err.message).not.toMatch(/raw detail/);
  });

  it("never shows raw server output when the error body is not JSON", async () => {
    vi.stubGlobal("fetch", reply(500, null, true));
    const err = await failure(api.rules());
    expect(err.status).toBe(500);
    expect(err.message).toBe("Something went wrong (500).");
  });

  it("encodes the clan tag in the URL", async () => {
    const f = reply(200, {});
    vi.stubGlobal("fetch", f);
    await api.warTargets("#2PP");
    expect(f.mock.calls[0][0]).toBe("/api/clan/%232PP/war/targets");
  });

  it("sends JSON for writes", async () => {
    const f = reply(200, { run_id: "r1" });
    vi.stubGlobal("fetch", f);
    await api.startBattle("s1", "#P1");
    const init = f.mock.calls[0][1] as RequestInit;
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body as string)).toEqual({
      scout_id: "s1",
      player_tag: "#P1",
      roast: false,
    });
  });
});
