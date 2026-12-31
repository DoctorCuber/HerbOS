import React from "react";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import { App } from "./App";
import { readCommunityPreferences } from "./services/communityPreferences";

afterEach(() => { cleanup(); localStorage.clear(); });

it("opens the watchlist from Search and returns with Back", async () => {
  render(<App/>);
  fireEvent.click(screen.getByTestId("nav-tab-search"));
  await waitFor(() => expect(document.querySelector('[data-focus-id="search-trigger"]')).toHaveAttribute("data-focused", "true"));
  fireEvent.keyDown(window, { key: "ArrowDown", code: "ArrowDown" });
  fireEvent.keyUp(window, { key: "ArrowDown", code: "ArrowDown" });
  expect(document.querySelector('[data-focus-id="open-watchlist"]')).toHaveAttribute("data-focused", "true");
  fireEvent.keyDown(window, { key: "Enter", code: "Enter" });
  fireEvent.keyUp(window, { key: "Enter", code: "Enter" });
  expect(screen.getByTestId("watchlist-screen")).toBeInTheDocument();
  await waitFor(() => expect(document.querySelector('[data-focus-id="watchlist-title"]')).toHaveAttribute("data-focused", "true"));
  fireEvent.keyDown(window, { key: "Escape", code: "Escape" });
  fireEvent.keyUp(window, { key: "Escape", code: "Escape" });
  expect(screen.getByTestId("search-screen")).toBeInTheDocument();
});

it("saves accessibility, weather and Hindi choices", () => {
  render(<App/>);
  fireEvent.click(screen.getByTestId("nav-tab-settings"));
  fireEvent.click(screen.getByTestId("settings-cat-display"));
  fireEvent.click(screen.getByRole("button", { name: "Large" }));
  fireEvent.click(screen.getByRole("button", { name: "°F" }));
  expect(screen.queryByText(/Color palette|High contrast|हिन्दी/)).toBeNull();
  fireEvent.click(screen.getByTestId("settings-cat-system"));
  fireEvent.click(screen.getByRole("button", { name: "हिन्दी" }));
  expect(screen.getByTestId("herbos-root")).toHaveAttribute("data-text-size", "large");
  expect(screen.getByTestId("nav-tab-home")).toHaveTextContent("होम");
  expect(readCommunityPreferences()).toMatchObject({
    textSize: "large", weatherUnit: "F", language: "hi"
  });
});

it("routes System overview through Language before power controls", async () => {
  render(<App/>);
  fireEvent.click(screen.getByTestId("nav-tab-settings"));
  fireEvent.click(screen.getByTestId("settings-cat-system"));
  const press = (key: string) => {
    fireEvent.keyDown(window, { key, code: key });
    fireEvent.keyUp(window, { key, code: key });
  };
  const focused = () => document.querySelector("[data-focused=true]")?.getAttribute("data-focus-id");
  await waitFor(() => expect(focused()).toBe("settings-cat-system"));
  press("ArrowRight");
  expect(focused()).toBe("system-subtab-overview");
  press("ArrowDown");
  expect(focused()).toBe("language-en");
  press("ArrowRight");
  expect(focused()).toBe("language-hi");
  press("ArrowDown");
  expect(focused()).toBe("sys-shutdown");
  press("ArrowUp");
  expect(focused()).toBe("language-hi");
});
