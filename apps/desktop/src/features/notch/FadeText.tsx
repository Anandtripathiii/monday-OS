import React, { useMemo } from "react";
import { trimToNotchViewportText } from "./notchMachine";

interface FadeTextProps {
  text: string;
  singleLine?: boolean;
  fadingOut?: boolean;
  reducedMotion?: boolean;
  urgent?: boolean;
}

/**
 * Reuses MONDAY Part 6 word-by-word fade animation:
 * Words appear white (#FFFFFF) and gently settle into soft grey (#9A9CA3).
 * In singleLine mode (listening), clips old words cleanly off the left with a soft gradient mask.
 */
export const FadeText: React.FC<FadeTextProps> = ({
  text,
  singleLine = false,
  fadingOut = false,
  reducedMotion = false,
  urgent = false,
}) => {
  const displayText = useMemo(() => {
    const clean = text.replace(/\s+/g, " ").trim();
    if (!clean) return "";
    return singleLine ? clean : trimToNotchViewportText(clean, 240);
  }, [text, singleLine]);

  const words = useMemo(
    () => (displayText ? displayText.split(/\s+/).filter(Boolean).slice(-42) : []),
    [displayText],
  );

  if (!words.length) return null;

  return (
    <div
      className={`notch-fade-text ${singleLine ? "is-single-line" : "is-multi-line"} ${fadingOut ? "is-fading-out" : ""}`}
      data-reduced={reducedMotion ? "true" : "false"}
      role="status"
      aria-live="polite"
      style={{
        color: urgent ? "var(--danger-text)" : "var(--notch-text)",
      }}
    >
      {words.map((word, index) => (
        <span
          key={`${index}:${word}`}
          className="notch-fade-word"
          style={{
            animationDelay: reducedMotion ? "0ms" : `${Math.min(index, 24) * 48}ms`,
            color: urgent ? "var(--danger-text)" : undefined,
          }}
        >
          {word}{" "}
        </span>
      ))}
    </div>
  );
};
