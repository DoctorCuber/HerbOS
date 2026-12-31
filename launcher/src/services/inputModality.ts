export type InputModality = "remote" | "keyboard" | "mouse";

export interface InputDeviceSnapshot {
  physicalKeyboard: boolean;
  mouse: boolean;
}

let modality: InputModality = "remote";
let devices: InputDeviceSnapshot = { physicalKeyboard: false, mouse: false };
const listeners = new Set<() => void>();

function emit() {
  listeners.forEach((listener) => listener());
}

export function getInputModality(): InputModality {
  return modality;
}

export function getInputDevices(): InputDeviceSnapshot {
  return devices;
}

export function setInputDevices(next: InputDeviceSnapshot) {
  const hadPhysical = devices.physicalKeyboard || devices.mouse;
  devices = {
    physicalKeyboard: Boolean(next.physicalKeyboard),
    mouse: Boolean(next.mouse)
  };
  const hasPhysical = devices.physicalKeyboard || devices.mouse;
  if (!hadPhysical && hasPhysical && modality === "remote") {
    modality = devices.physicalKeyboard ? "keyboard" : "mouse";
  }
  if (hadPhysical && !hasPhysical && (modality === "keyboard" || modality === "mouse")) {
    modality = "remote";
  }
  emit();
}

export function noteRemoteInput() {
  if (modality !== "remote") {
    modality = "remote";
    emit();
  }
}

export function noteKeyboardTyping() {
  if (modality !== "keyboard") {
    modality = "keyboard";
    emit();
  }
}

export function noteMouseInput() {
  if (modality !== "mouse") {
    modality = "mouse";
    emit();
  }
}

export function shouldShowOnScreenKeyboard(): boolean {
  if (modality === "keyboard" || modality === "mouse") return false;
  return true;
}

export function subscribeInputModality(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function resetInputModalityForTests() {
  modality = "remote";
  devices = { physicalKeyboard: false, mouse: false };
}
