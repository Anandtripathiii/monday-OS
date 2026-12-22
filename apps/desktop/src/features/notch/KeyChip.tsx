import React from "react";

interface KeyChipProps {
  label: string;
}

export const KeyChip: React.FC<KeyChipProps> = ({ label }) => {
  return (
    <kbd
      className="notch-key-chip"
      style={{
        display: "inline-flex",
        alignItems: "center",
        justifyContent: "center",
        background: "var(--notch-chip-bg)",
        color: "var(--notch-text)",
        borderRadius: 8,
        fontSize: 12,
        lineHeight: "16px",
        fontWeight: 500,
        padding: "2px 8px",
        fontFamily: "inherit",
        border: "1px solid var(--notch-border)",
        letterSpacing: "0.01em",
      }}
    >
      {label}
    </kbd>
  );
};
