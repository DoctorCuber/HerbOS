import React, { useEffect, useRef, useState } from "react";
import { InputFieldCategory } from "./OnScreenKeyboard";

interface HardwareTextEntryProps {
  visible: boolean;
  label: string;
  fieldType: InputFieldCategory;
  initialValue: string;
  onCommit: (value: string, action: "done" | "search") => void;
  onCancel: () => void;
}

export const HardwareTextEntry: React.FC<HardwareTextEntryProps> = ({
  visible,
  label,
  fieldType,
  initialValue,
  onCommit,
  onCancel
}) => {
  const [value, setValue] = useState(initialValue || "");
  const inputRef = useRef<HTMLInputElement>(null);
  const password = fieldType === "password" || fieldType === "wifi-password" || fieldType === "ssh-password";

  useEffect(() => {
    if (!visible) return;
    setValue(initialValue || "");
    const timer = window.setTimeout(() => inputRef.current?.focus(), 20);
    return () => window.clearTimeout(timer);
  }, [visible, initialValue]);

  if (!visible) return null;

  return (
    <div
      data-testid="hardware-text-entry"
      className="fixed inset-0 z-50 flex items-end justify-center bg-black/35 px-8 py-10"
    >
      <form
        className="w-full max-w-3xl rounded-[2rem] bg-white border border-white/90 shadow-[0_24px_64px_-16px_rgba(15,23,42,0.28)] p-6 text-zinc-900"
        onSubmit={(event) => {
          event.preventDefault();
          onCommit(value, fieldType === "search" ? "search" : "done");
        }}
      >
        <div className="text-base font-semibold mb-3">{label}</div>
        <input
          ref={inputRef}
          data-testid="hardware-text-input"
          type={password ? "password" : "text"}
          value={value}
          onChange={(event) => setValue(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Escape") {
              event.preventDefault();
              onCancel();
            }
          }}
          className="w-full rounded-2xl border border-zinc-200 bg-zinc-50 px-4 py-3 text-lg outline-none focus:border-indigo-500"
          autoComplete="off"
        />
        <div className="mt-3 text-xs text-zinc-500">Type with the keyboard • Enter to confirm • Esc to close</div>
      </form>
    </div>
  );
};
