export type NotchState =
  | "bump"
  | "idle"
  | "typing"
  | "listening"
  | "thinking"
  | "replying"
  | "confirming"
  | "error";

export type TopNotchVisibilityMode = "hover" | "always" | "hidden";

export const NOTCH_BUMP_WIDTH = 120;
export const NOTCH_BUMP_HEIGHT = 10;
export const NOTCH_HOTZONE_WIDTH = 240;
export const NOTCH_HOTZONE_HEIGHT = 8;
export const NOTCH_HOVER_DWELL_MS = 250;
export const NOTCH_RETRACT_DELAY_MS = 600;
export const NOTCH_POST_SESSION_HOLD_MS = 1500;

export const NOTCH_IDLE_WIDTH = 440;
export const NOTCH_IDLE_HEIGHT = 72;
export const NOTCH_MAX_WIDTH = 640;
export const NOTCH_MAX_HEIGHT = 220;
export const NOTCH_EAR_RADIUS = 14;
export const NOTCH_BOTTOM_RADIUS = 28;
export const NOTCH_CANVAS_WIDTH = 680;
export const NOTCH_CANVAS_HEIGHT = 236;

export const EXPANDABLE_NOTCH_STATES: ReadonlySet<NotchState> = new Set([
  "replying",
  "confirming",
  "error",
]);

/**
 * Core size invariant: the notch ONLY expands beyond 440x72 when MONDAY replies, asks confirmation,
 * or reports an error. Idle, typing, listening, and thinking stay at 440x72; resting bump is 120x10.
 */
export function mayNotchExpand(state: NotchState): boolean {
  return EXPANDABLE_NOTCH_STATES.has(state);
}

/**
 * Builds one continuous SVG path with a flat y=0 top edge, smooth outward concave
 * top corner "ears", vertical sides, and rounded bottom corners tapering cleanly to 120x10 bump.
 */
export function buildNotchPath(
  width: number,
  height: number,
  canvasWidth = NOTCH_CANVAS_WIDTH,
  bottomRadius = NOTCH_BOTTOM_RADIUS,
  earRadius = NOTCH_EAR_RADIUS,
): string {
  const w = Math.max(96, Math.min(NOTCH_MAX_WIDTH, width));
  const h = Math.max(8, Math.min(NOTCH_MAX_HEIGHT, height));
  const t = Math.max(0, Math.min(1, (h - NOTCH_BUMP_HEIGHT) / (NOTCH_IDLE_HEIGHT - NOTCH_BUMP_HEIGHT)));
  // Smooth continuous floats during animation (no integer stair-stepping mid-flight).
  const scaledEar = 4 + (earRadius - 4) * t;
  const scaledBottom = 6 + (bottomRadius - 6) * t;
  const ear = Math.min(scaledEar, h * 0.45, (canvasWidth - w) / 2);
  const r = Math.min(scaledBottom, w / 2 - 4, Math.max(3, h - ear * 0.35));
  const cx = canvasWidth / 2;
  const xL = cx - w / 2;
  const xR = cx + w / 2;
  const k = 0.55228475; // cubic Bezier approximation of a circular quadrant

  return [
    `M ${(xL - ear).toFixed(2)} 0`,
    `C ${(xL - ear + ear * k).toFixed(2)} 0 ${xL.toFixed(2)} ${(ear * (1 - k)).toFixed(2)} ${xL.toFixed(2)} ${ear.toFixed(2)}`,
    `L ${xL.toFixed(2)} ${(h - r).toFixed(2)}`,
    `C ${xL.toFixed(2)} ${(h - r + r * k).toFixed(2)} ${(xL + r - r * k).toFixed(2)} ${h.toFixed(2)} ${(xL + r).toFixed(2)} ${h.toFixed(2)}`,
    `L ${(xR - r).toFixed(2)} ${h.toFixed(2)}`,
    `C ${(xR - r + r * k).toFixed(2)} ${h.toFixed(2)} ${xR.toFixed(2)} ${(h - r + r * k).toFixed(2)} ${xR.toFixed(2)} ${(h - r).toFixed(2)}`,
    `L ${xR.toFixed(2)} ${ear.toFixed(2)}`,
    `C ${xR.toFixed(2)} ${(ear * (1 - k)).toFixed(2)} ${(xR + ear - ear * k).toFixed(2)} 0 ${(xR + ear).toFixed(2)} 0`,
    "Z",
  ].join(" ");
}

const KEY_LABELS: Record<string, string> = {
  leftctrl: "control",
  rightctrl: "control",
  ctrl: "control",
  control: "control",
  leftcontrol: "control",
  commandorcontrol: "control",
  leftalt: "alt",
  rightalt: "alt",
  alt: "alt",
  option: "alt",
  leftshift: "shift",
  rightshift: "shift",
  shift: "shift",
  super: "win",
  meta: "win",
  win: "win",
  space: "space",
  backtick: "`",
};

/** Converts Settings shortcut string (e.g. "LeftCtrl+LeftAlt") into chip labels. */
export function formatShortcutChips(shortcut: string | undefined | null): string[] {
  const raw = String(shortcut || "LeftCtrl+LeftAlt").trim();
  const parts = raw
    .split("+")
    .map((p) => p.trim())
    .filter(Boolean)
    .map((token) => KEY_LABELS[token.toLowerCase()] || token.toLowerCase());
  if (parts.length === 0) return ["alt", "control"];
  // Present default LeftCtrl+LeftAlt in natural [alt] [control] visual order if untouched,
  // while preserving custom order for any user-modified shortcuts.
  if (raw === "LeftCtrl+LeftAlt" && parts.length === 2 && parts[0] === "control" && parts[1] === "alt") {
    return ["alt", "control"];
  }
  return parts.slice(0, 4);
}

/** Keeps the latest concise text window for display in the 3-line notch viewport. */
export function trimToNotchViewportText(text: string, maxChars = 220): string {
  const clean = text.replace(/\s+/g, " ").trim();
  if (clean.length <= maxChars) return clean;
  const tail = clean.slice(-maxChars);
  const firstSpace = tail.indexOf(" ");
  return `…${firstSpace > 0 ? tail.slice(firstSpace + 1) : tail}`;
}
