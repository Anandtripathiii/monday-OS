export type AnimationIntensity = "full" | "subtle" | "reduced";

export const MOTION_DURATIONS = {
  buttonMs: 110,
  hoverMs: 120,
  textMs: 160,
  menuMs: 140,
  pageMs: 180,
  dialogMs: 170,
  islandMs: 220,
} as const;

export const MOTION_EASING = {
  standard: "cubic-bezier(0.22, 1, 0.36, 1)",
  spring: "cubic-bezier(0.22, 1, 0.36, 1)",
  exit: "cubic-bezier(0.4, 0, 1, 1)",
} as const;

/**
 * Unified physical motion specification shared by the Top Notch (Part B)
 * and Left Side Panel (Part C). Critically damped / ease curves with zero overshoot.
 */
export const notchMotion = {
  reveal: {
    ease: [0.16, 1, 0.3, 1] as const,
    css: "cubic-bezier(0.16, 1, 0.3, 1)",
    durationMs: 340,
  },
  grow: {
    ease: [0.16, 1, 0.3, 1] as const,
    css: "cubic-bezier(0.16, 1, 0.3, 1)",
    durationMs: 380,
  },
  retract: {
    ease: [0.65, 0, 0.35, 1] as const,
    css: "cubic-bezier(0.65, 0, 0.35, 1)",
    durationMs: 260,
  },
  shrink: {
    ease: [0.65, 0, 0.35, 1] as const,
    css: "cubic-bezier(0.65, 0, 0.35, 1)",
    durationMs: 260,
  },
  contentEnterDelayMs: 140,
  contentEnterDurationMs: 180,
  contentEnterOffsetPx: 4,
  contentExitDurationMs: 140,
  reducedFadeMs: 150,
} as const;

export type MorphPhaseKind = "reveal" | "grow" | "retract" | "shrink";

export function snapToDevicePixel(value: number, dpr?: number): number {
  const scale = dpr && dpr > 0 ? dpr : (typeof window !== "undefined" && window.devicePixelRatio > 0 ? window.devicePixelRatio : 1);
  return Math.round(value * scale) / scale;
}

/** Exact cubic Bezier y(x) evaluation via Newton-Raphson (6 iterations) for x in [0, 1]. */
export function evaluateCubicBezier(
  t: number,
  x1: number,
  y1: number,
  x2: number,
  y2: number,
): { y: number; dyDt: number } {
  if (t <= 0) return { y: 0, dyDt: x1 > 0 ? y1 / x1 : 0 };
  if (t >= 1) return { y: 1, dyDt: x2 < 1 ? (1 - y2) / (1 - x2) : 0 };

  const ax = 3 * x1 - 3 * x2 + 1;
  const bx = 3 * x2 - 6 * x1;
  const cx = 3 * x1;

  const ay = 3 * y1 - 3 * y2 + 1;
  const by = 3 * y2 - 6 * y1;
  const cy = 3 * y1;

  let s = t;
  for (let i = 0; i < 6; i++) {
    const x = ((ax * s + bx) * s + cx) * s - t;
    const dx = (3 * ax * s + 2 * bx) * s + cx;
    if (Math.abs(x) < 1e-6 || Math.abs(dx) < 1e-6) break;
    s = Math.max(0, Math.min(1, s - x / dx));
  }
  const y = ((ay * s + by) * s + cy) * s;
  const dx = Math.max(1e-4, (3 * ax * s + 2 * bx) * s + cx);
  const dy = (3 * ay * s + 2 * by) * s + cy;
  return { y: Math.max(0, Math.min(1, y)), dyDt: dy / dx };
}

export function applyMotionAndThemeTokens(prefs: {
  theme?: string;
  accent_color?: string;
  glass_opacity?: number;
  blur_intensity?: number;
  font_scale?: number;
  animation_intensity?: string;
  reduced_motion?: boolean | number;
}): void {
  const root = document.documentElement;
  let resolvedTheme: "light" | "dark" = "dark";
  if (prefs.theme === "light") {
    resolvedTheme = "light";
  } else if (prefs.theme === "auto") {
    const prefersLight = typeof window !== "undefined" && window.matchMedia?.("(prefers-color-scheme: light)")?.matches;
    resolvedTheme = prefersLight ? "light" : "dark";
  }
  root.setAttribute("data-theme", resolvedTheme);

  const reduced = prefersReducedMotion(prefs);
  const subtle = prefs.animation_intensity === "subtle";
  root.setAttribute("data-motion", reduced ? "reduced" : subtle ? "subtle" : "full");
}

export function prefersReducedMotion(prefs: { reduced_motion?: boolean | number; animation_intensity?: string }): boolean {
  return Boolean(prefs.reduced_motion)
    || prefs.animation_intensity === "reduced"
    || Boolean(window.matchMedia?.("(prefers-reduced-motion: reduce)").matches);
}
