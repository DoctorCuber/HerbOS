import { describe, expect, it, beforeEach } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import App from "../App";
import { noteKeyboardTyping, resetInputModalityForTests } from "../services/inputModality";

describe("physical keyboard text entry", () => {
  beforeEach(() => {
    resetInputModalityForTests();
  });

  it("hides the on-screen keyboard after a physical keyboard is used", async () => {
    render(<App />);
    await new Promise((resolve) => setTimeout(resolve, 60));
    noteKeyboardTyping();
    fireEvent.click(screen.getByTestId("nav-tab-search"));
    fireEvent.click(screen.getByTestId("search-trigger"));
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(screen.queryByTestId("herbosk-overlay")).not.toBeInTheDocument();
    expect(screen.getByTestId("hardware-text-entry")).toBeInTheDocument();
    fireEvent.change(screen.getByTestId("hardware-text-input"), { target: { value: "dune" } });
    fireEvent.submit(screen.getByTestId("hardware-text-entry").querySelector("form")!);
    expect(screen.queryByTestId("hardware-text-entry")).not.toBeInTheDocument();
  });
});
