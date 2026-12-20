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
        background: "#2A2B30",
        color: "#E6E6E9",
        borderRadius: 8,
        fontSize: 12,
        lineHeight: "16px",
        fontWeight: 500,
        padding: "2px 8px",
        fontFamily: "inherit",
        border: "1px solid rgba(255, 255, 255, 0.08)",
        letterSpacing: "0.01em",
      }}
    >
      {label}
    </kbd>
  );
};
