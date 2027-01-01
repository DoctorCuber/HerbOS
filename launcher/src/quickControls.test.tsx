import React from "react";
import { cleanup, render, screen, fireEvent, act, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";
import { EMPTY_TELEMETRY, systemBridge, type AudioSinkItem } from "./services/systemBridge";

const TWO_SINKS: AudioSinkItem[] = [
  { id: "speakers", name: "speakers", description: "Speakers", active: true, type: "analog" },
  { id: "hdmi", name: "hdmi", description: "HDMI TV", active: false, type: "hdmi" }
];

const ONE_SINK: AudioSinkItem[] = [
  { id: "speakers", name: "speakers", description: "Speakers", active: true, type: "analog" }
];

function pressRemoteKey(code: string, key?: string) {
  act(() => {
    fireEvent.keyDown(window, { code, key: key || code });
    fireEvent.keyUp(window, { code, key: key || code });
  });
}

async function waitForUi(ms = 50) {
  await act(async () => {
    await new Promise((r) => setTimeout(r, ms));
  });
}

async function openQuickControls() {
  fireEvent.click(screen.getByTestId("quick-control-panel-btn"));
  expect(screen.getByTestId("quick-control-panel")).toBeInTheDocument();
  await waitForUi();
}

function focusedOverlayId() {
  return document.querySelector<HTMLElement>('[data-focus-scope="overlay"][data-focused="true"]')
    ?.getAttribute("data-focus-id") || "";
}

async function dpadActivate(testId: string) {
  const target = screen.getByTestId(testId);
  const row = Number(target.getAttribute("data-focus-row"));
  const col = Number(target.getAttribute("data-focus-col"));
  for (let step = 0; step < 24; step += 1) {
    const current = document.querySelector<HTMLElement>('[data-focus-scope="overlay"][data-focused="true"]');
    if (!current) throw new Error(`Quick controls lost focus before ${testId}`);
    if (current.getAttribute("data-testid") === testId) break;
    const curRow = Number(current.getAttribute("data-focus-row"));
    const curCol = Number(current.getAttribute("data-focus-col"));
    if (curRow < row) pressRemoteKey("ArrowDown");
    else if (curRow > row) pressRemoteKey("ArrowUp");
    else if (curCol < col) pressRemoteKey("ArrowRight");
    else pressRemoteKey("ArrowLeft");
  }
  expect(screen.getByTestId(testId)).toHaveAttribute("data-focused", "true");
  pressRemoteKey("Enter");
  await waitForUi(40);
}

function telemetryWithSinks(sinks: AudioSinkItem[], activeAudioSink = sinks.find((s) => s.active)?.description || "") {
  return {
    ...EMPTY_TELEMETRY,
    audioSinks: sinks,
    activeAudioSink,
    volumePercent: 80,
    muted: false
  };
}

describe("Quick controls mouse and D-pad actions", () => {
  beforeEach(() => {
    window.history.pushState({}, "", "/");
    localStorage.clear();
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("activates Home, Settings, and Screensaver with a mouse click", async () => {
    render(<App />);
    await waitForUi(60);
    await openQuickControls();
    fireEvent.click(screen.getByTestId("qcp-home"));
    expect(screen.queryByTestId("quick-control-panel")).not.toBeInTheDocument();
    expect(screen.getByTestId("home-screen")).toBeInTheDocument();

    await openQuickControls();
    fireEvent.click(screen.getByTestId("qcp-settings"));
    expect(screen.queryByTestId("quick-control-panel")).not.toBeInTheDocument();
    expect(screen.getByTestId("settings-screen")).toBeInTheDocument();

    fireEvent.click(screen.getByTestId("nav-tab-home"));
    await openQuickControls();
    fireEvent.click(screen.getByTestId("qcp-screensaver"));
    expect(screen.queryByTestId("quick-control-panel")).not.toBeInTheDocument();
    expect(screen.getByTestId("ambient-screensaver")).toBeInTheDocument();
  });

  it("activates Home, Settings, and Screensaver with D-pad and OK", async () => {
    render(<App />);
    await waitForUi(60);
    await openQuickControls();
    expect(focusedOverlayId()).toBe("overlay-home");
    await dpadActivate("qcp-home");
    expect(screen.queryByTestId("quick-control-panel")).not.toBeInTheDocument();
    expect(screen.getByTestId("home-screen")).toBeInTheDocument();

    await openQuickControls();
    await dpadActivate("qcp-settings");
    expect(screen.getByTestId("settings-screen")).toBeInTheDocument();

    fireEvent.click(screen.getByTestId("nav-tab-home"));
    await openQuickControls();
    await dpadActivate("qcp-screensaver");
    expect(screen.getByTestId("ambient-screensaver")).toBeInTheDocument();
  });

  it("changes volume, mute, and brightness from mouse clicks", async () => {
    const volume = vi.spyOn(systemBridge, "setAudioVolume");
    const brightness = vi.spyOn(systemBridge, "setHardwareBrightness");
    render(<App />);
    await waitForUi(60);
    await openQuickControls();

    fireEvent.click(screen.getByTestId("qcp-vol-down"));
    expect(screen.getByTestId("qcp-volume-value").textContent).toBe("70%");
    fireEvent.click(screen.getByTestId("qcp-vol-up"));
    expect(screen.getByTestId("qcp-volume-value").textContent).toBe("80%");
    fireEvent.click(screen.getByTestId("qcp-vol-mute"));
    expect(screen.getByTestId("qcp-volume-value").textContent).toBe("Muted");
    fireEvent.click(screen.getByTestId("qcp-vol-mute"));
    expect(screen.getByTestId("qcp-volume-value").textContent).toBe("80%");

    fireEvent.click(screen.getByTestId("qcp-bright-down"));
    expect(screen.getByTestId("qcp-brightness-value").textContent).toBe("90%");
    fireEvent.click(screen.getByTestId("qcp-bright-70"));
    expect(screen.getByTestId("qcp-brightness-value").textContent).toBe("70%");
    fireEvent.click(screen.getByTestId("qcp-bright-40"));
    expect(screen.getByTestId("qcp-brightness-value").textContent).toBe("40%");
    fireEvent.click(screen.getByTestId("qcp-bright-100"));
    expect(screen.getByTestId("qcp-brightness-value").textContent).toBe("100%");
    fireEvent.click(screen.getByTestId("qcp-bright-up"));
    expect(screen.getByTestId("qcp-brightness-value").textContent).toBe("100%");

    expect(volume).toHaveBeenCalled();
    expect(brightness).toHaveBeenCalled();
  });

  it("changes volume, mute, and brightness with D-pad and OK", async () => {
    render(<App />);
    await waitForUi(60);
    await openQuickControls();
    await dpadActivate("qcp-vol-down");
    expect(screen.getByTestId("qcp-volume-value").textContent).toBe("70%");
    await dpadActivate("qcp-vol-up");
    expect(screen.getByTestId("qcp-volume-value").textContent).toBe("80%");
    await dpadActivate("qcp-vol-mute");
    expect(screen.getByTestId("qcp-volume-value").textContent).toBe("Muted");
    await dpadActivate("qcp-bright-70");
    expect(screen.getByTestId("qcp-brightness-value").textContent).toBe("70%");
    await dpadActivate("qcp-bright-down");
    expect(screen.getByTestId("qcp-brightness-value").textContent).toBe("60%");
    await dpadActivate("qcp-bright-up");
    expect(screen.getByTestId("qcp-brightness-value").textContent).toBe("70%");
  });

  it("switches Light, Dark, Auto, and wallpaper from mouse clicks", async () => {
    render(<App />);
    await waitForUi(60);
    await openQuickControls();
    fireEvent.click(screen.getByTestId("qcp-mode-dark"));
    expect(screen.getByTestId("herbos-root")).toHaveAttribute("data-theme", "dark");
    fireEvent.click(screen.getByTestId("qcp-mode-light"));
    expect(screen.getByTestId("herbos-root")).toHaveAttribute("data-theme", "light");
    fireEvent.click(screen.getByTestId("qcp-mode-auto"));
    expect(screen.getByTestId("qcp-mode-auto")).toHaveAttribute("aria-pressed", "true");
    const before = screen.getByTestId("qcp-next-wallpaper").textContent;
    fireEvent.click(screen.getByTestId("qcp-next-wallpaper"));
    expect(screen.getByTestId("qcp-next-wallpaper").textContent).not.toBe(before);
  });

  it("switches Light, Dark, Auto, and wallpaper with D-pad and OK", async () => {
    render(<App />);
    await waitForUi(60);
    await openQuickControls();
    await dpadActivate("qcp-mode-dark");
    expect(screen.getByTestId("herbos-root")).toHaveAttribute("data-theme", "dark");
    await dpadActivate("qcp-mode-light");
    expect(screen.getByTestId("herbos-root")).toHaveAttribute("data-theme", "light");
    await dpadActivate("qcp-mode-auto");
    expect(screen.getByTestId("qcp-mode-auto")).toHaveAttribute("aria-pressed", "true");
    const before = screen.getByTestId("qcp-next-wallpaper").textContent;
    await dpadActivate("qcp-next-wallpaper");
    expect(screen.getByTestId("qcp-next-wallpaper").textContent).not.toBe(before);
  });

  it("sends CEC wake, standby, and mute from mouse clicks", async () => {
    const cec = vi.spyOn(systemBridge, "updateHardwareCec").mockResolvedValue({
      ok: true,
      command: { ok: true, message: "HDMI-CEC sent" }
    });
    render(<App />);
    await waitForUi(60);
    await openQuickControls();
    fireEvent.click(screen.getByTestId("qcp-cec-wake"));
    fireEvent.click(screen.getByTestId("qcp-cec-standby"));
    fireEvent.click(screen.getByTestId("qcp-cec-mute"));
    await waitFor(() => expect(cec).toHaveBeenCalledTimes(3));
    expect(cec).toHaveBeenNthCalledWith(1, { action: "wake" });
    expect(cec).toHaveBeenNthCalledWith(2, { action: "standby" });
    expect(cec).toHaveBeenNthCalledWith(3, { action: "mute" });
  });

  it("sends CEC wake, standby, and mute with D-pad and OK", async () => {
    const cec = vi.spyOn(systemBridge, "updateHardwareCec").mockResolvedValue({
      ok: true,
      command: { ok: true, message: "HDMI-CEC sent" }
    });
    render(<App />);
    await waitForUi(60);
    await openQuickControls();
    await dpadActivate("qcp-cec-wake");
    await dpadActivate("qcp-cec-standby");
    await dpadActivate("qcp-cec-mute");
    await waitFor(() => expect(cec).toHaveBeenCalledTimes(3));
    expect(cec.mock.calls.map((call) => call[0])).toEqual([
      { action: "wake" },
      { action: "standby" },
      { action: "mute" }
    ]);
  });

  it("requests Restart and Power off from mouse and D-pad without powering down in tests", async () => {
    const power = vi.spyOn(systemBridge, "powerAction").mockResolvedValue(undefined);
    render(<App />);
    await waitForUi(60);
    await openQuickControls();
    fireEvent.click(screen.getByTestId("qcp-restart"));
    fireEvent.click(screen.getByTestId("qcp-power"));
    await waitFor(() => expect(power).toHaveBeenCalledTimes(2));
    expect(power).toHaveBeenNthCalledWith(1, "reboot");
    expect(power).toHaveBeenNthCalledWith(2, "shutdown");

    power.mockClear();
    await dpadActivate("qcp-restart");
    await dpadActivate("qcp-power");
    await waitFor(() => expect(power).toHaveBeenCalledTimes(2));
    expect(power).toHaveBeenNthCalledWith(1, "reboot");
    expect(power).toHaveBeenNthCalledWith(2, "shutdown");
  });

  it("does not cycle audio when only one output is listed", async () => {
    vi.spyOn(systemBridge, "fetchTelemetry").mockResolvedValue(telemetryWithSinks(ONE_SINK));
    const cycle = vi.spyOn(systemBridge, "cycleNextAudioSink");
    render(<App />);
    await waitFor(() => expect(systemBridge.fetchTelemetry).toHaveBeenCalled());
    await waitForUi(60);
    await openQuickControls();
    fireEvent.click(screen.getByTestId("qcp-switch-audio"));
    expect(cycle).not.toHaveBeenCalled();
    expect(screen.getByTestId("osd-toast").textContent).toBe("No other audio output available");
  });

  it("shows the backend message when an audio switch fails", async () => {
    vi.spyOn(systemBridge, "fetchTelemetry").mockResolvedValue(telemetryWithSinks(TWO_SINKS));
    vi.spyOn(systemBridge, "cycleNextAudioSink").mockResolvedValue({
      ok: false,
      message: "Output unavailable. Check the cable and refresh."
    });
    render(<App />);
    await waitFor(() => expect(systemBridge.fetchTelemetry).toHaveBeenCalled());
    await waitForUi(60);
    await openQuickControls();
    fireEvent.click(screen.getByTestId("qcp-switch-audio"));
    await waitFor(() => {
      expect(screen.getByTestId("osd-toast").textContent).toBe("Output unavailable. Check the cable and refresh.");
    });
  });

  it("completes a delayed audio switch that previously exceeded the 2.5s remote timeout", async () => {
    let active = "Speakers";
    const telemetry = vi.spyOn(systemBridge, "fetchTelemetry").mockImplementation(async () =>
      telemetryWithSinks(
        TWO_SINKS.map((sink) => ({ ...sink, active: sink.description === active })),
        active
      )
    );
    vi.spyOn(systemBridge, "cycleNextAudioSink").mockImplementation(async () => {
      await new Promise((r) => setTimeout(r, 3200));
      active = "HDMI TV";
      return { ok: true, activeSink: "HDMI TV", sinks: TWO_SINKS, message: "Audio output switched to HDMI TV" };
    });
    const execute = vi.spyOn(systemBridge, "executeRemoteTask");
    render(<App />);
    await waitFor(() => expect(screen.getByTestId("quick-control-panel-btn")).toBeInTheDocument());
    await waitForUi(60);
    await openQuickControls();
    expect(screen.getByTestId("qcp-switch-audio").textContent).toContain("Speakers");
    fireEvent.click(screen.getByTestId("qcp-switch-audio"));
    await waitFor(() => {
      expect(screen.getByTestId("osd-toast").textContent).toBe("Audio: HDMI TV");
    }, { timeout: 5000 });
    expect(screen.getByTestId("qcp-switch-audio").textContent).toContain("HDMI TV");
    expect(execute).not.toHaveBeenCalledWith("system:next_audio_sink");
    expect(telemetry.mock.calls.length).toBeGreaterThan(1);
  }, 8000);

  it("switches audio output with D-pad and OK", async () => {
    let active = "Speakers";
    vi.spyOn(systemBridge, "fetchTelemetry").mockImplementation(async () =>
      telemetryWithSinks(
        TWO_SINKS.map((sink) => ({ ...sink, active: sink.description === active })),
        active
      )
    );
    vi.spyOn(systemBridge, "cycleNextAudioSink").mockImplementation(async () => {
      active = "HDMI TV";
      return {
        ok: true,
        activeSink: "HDMI TV",
        sinks: TWO_SINKS.map((sink) => ({ ...sink, active: sink.description === "HDMI TV" })),
        message: "Audio output switched to HDMI TV"
      };
    });
    render(<App />);
    await waitFor(() => expect(systemBridge.fetchTelemetry).toHaveBeenCalled());
    await waitForUi(60);
    await openQuickControls();
    await dpadActivate("qcp-switch-audio");
    await waitFor(() => {
      expect(screen.getByTestId("qcp-switch-audio").textContent).toContain("HDMI TV");
    });
    expect(screen.getByTestId("osd-toast").textContent).toBe("Audio: HDMI TV");
  });
});

describe("Quick controls audio cycle request", () => {
  const originalUserAgent = navigator.userAgent;

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    Object.defineProperty(navigator, "userAgent", { configurable: true, get: () => originalUserAgent });
  });

  it("waits up to 10 seconds and keeps a delayed switch that would have aborted at 2.5 seconds", async () => {
    Object.defineProperty(navigator, "userAgent", { configurable: true, get: () => "HerbOSLauncher" });
    const timeout = vi.spyOn(AbortSignal, "timeout");
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      expect(String(input)).toContain("/api/audio/cycle");
      expect(init?.method).toBe("POST");
      await new Promise((r) => setTimeout(r, 3000));
      return {
        ok: true,
        json: async () => ({ ok: true, activeSink: "HDMI TV", message: "Audio output switched to HDMI TV" })
      } as Response;
    }));

    const result = await systemBridge.cycleNextAudioSink();
    expect(timeout).toHaveBeenCalledWith(10000);
    expect(timeout).not.toHaveBeenCalledWith(2500);
    expect(result).toMatchObject({ ok: true, activeSink: "HDMI TV" });
  }, 8000);
});
