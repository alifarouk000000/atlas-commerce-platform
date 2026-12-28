import { cleanup, render, screen } from "@testing-library/react";
import { vi } from "vitest";

import App from "./App.jsx";

function mockApi(readyStatus, dependencies) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path) =>
      path === "/api/version"
        ? new Response(JSON.stringify({ version: "1.2.3" }))
        : new Response(
            JSON.stringify({
              status: readyStatus === 200 ? "ready" : "not ready",
              dependencies,
            }),
            { status: readyStatus },
          ),
    ),
  );
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("shows the version and working dependencies", async () => {
  mockApi(200, { database: "ok" });
  render(<App />);
  await screen.findByText("All systems are working");
  expect(screen.getByText("1.2.3")).toBeTruthy();
  expect(screen.getByText("PostgreSQL")).toBeTruthy();
});

test("names the dependency that is down", async () => {
  mockApi(503, { redis: "unavailable" });
  render(<App />);
  await screen.findByText("A dependency is down");
  expect(screen.getByText("Unavailable")).toBeTruthy();
});

test("says when the API does not respond", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("offline")));
  render(<App />);
  await screen.findByText("The API is not responding");
});
