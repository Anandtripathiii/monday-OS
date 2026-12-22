import React from "react";
import { KeyChip } from "./KeyChip";
import { formatShortcutChips } from "./notchMachine";

interface HintLineProps {
  shortcutAgent?: string;
}

export const HintLine: React.FC<HintLineProps> = ({ shortcutAgent }) => {
  const chips = formatShortcutChips(shortcutAgent);
  return (
    <div
      className="notch-hint-line"
      data-shortcut={shortcutAgent || "LeftCtrl+LeftAlt"}
      style={{
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        gap: 6,
        fontSize: 15,
        fontWeight: 500,
        lineHeight: "20px",
        color: "var(--notch-text-muted)",
        whiteSpace: "nowrap",
        userSelect: "none",
      }}
    >
      <span>Type or hold</span>
      <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
        {chips.map((chip, idx) => (
          <KeyChip key={`${idx}:${chip}`} label={chip} />
        ))}
      </span>
      <span>to speak</span>
    </div>
  );
};
