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
