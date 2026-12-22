import React from "react";
import type { NotchState } from "./notchMachine";

interface NotchOrbProps {
  state: NotchState;
  level?: number;
  reducedMotion?: boolean;
  size?: number;
}

/**
 * Compact 22px MONDAY Notch Orb.
 * Uses pure GPU compositor CSS animations (transform + opacity) rather than a canvas rAF loop,
 * keeping idle CPU/GPU near 0%.
 */
export const NotchOrb: React.FC<NotchOrbProps> = ({
  state,
  level = 0,
  reducedMotion = false,
  size = 22,
}) => {
  const normLevel = Math.max(0, Math.min(1, level / 75));
  const activeScale =
    state === "listening" || state === "replying"
      ? 1 + normLevel * 0.22
      : 1;
  const ringStroke =
    state === "error"
      ? "var(--danger)"
      : state === "listening" || state === "replying" || state === "confirming"
        ? "var(--accent)"
        : "var(--notch-text)";

  return (
    <span
      className="notch-orb"
      data-state={state}
      data-reduced={reducedMotion ? "true" : "false"}
      aria-label={`MONDAY orb ${state}`}
      style={{
        width: size,
        height: size,
        display: "inline-flex",
        alignItems: "center",
        justifyContent: "center",
        flexShrink: 0,
        transform: `scale(${activeScale.toFixed(3)})`,
        transition: reducedMotion ? "none" : "transform 90ms ease-out",
      }}
    >
      <svg
        width={size}
        height={size}
        viewBox="0 0 24 24"
        fill="none"
        className="notch-orb-svg"
        aria-hidden="true"
      >
        <circle
          cx="12"
          cy="12"
          r="9.25"
          stroke="var(--notch-ring-idle)"
          strokeWidth="1.6"
        />
        <path
          d="M12 2.75 A 9.25 9.25 0 0 1 20.6 8.6"
          stroke={ringStroke}
          strokeWidth="2.1"
          strokeLinecap="round"
        />
        <path
          d="M12 21.25 A 9.25 9.25 0 0 1 3.4 15.4"
          stroke="var(--notch-ring-sub)"
          strokeWidth="1.6"
          strokeLinecap="round"
        />
        <circle
          cx="12"
          cy="12"
          r={state === "listening" || state === "replying" ? 3.2 : 2.5}
          fill={ringStroke}
          className="notch-orb-core"
        />
      </svg>
    </span>
  );
};
