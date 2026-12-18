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

  // Single warm amber accent (#F59E0B) by default unless overridden
  const rawAcc = prefs.accent_color || "";
  const accent = rawAcc && rawAcc !== "#8FC5B5" && rawAcc !== "#D71921" ? rawAcc : "#F59E0B";
  root.style.setProperty("--accent", accent);
  root.style.setProperty("--accent-soft", `${accent}24`);

  const alpha = typeof prefs.glass_opacity === "number" ? Math.max(0.45, Math.min(0.98, prefs.glass_opacity)) : 0.90;
  const blur = typeof prefs.blur_intensity === "number" ? Math.max(0, Math.min(36, prefs.blur_intensity)) : 14;
  const scale = typeof prefs.font_scale === "number" ? Math.max(0.85, Math.min(1.25, prefs.font_scale)) : 1.0;

  root.style.setProperty("--glass-alpha", String(alpha));
  root.style.setProperty("--glass-blur", `${blur}px`);
  root.style.setProperty("--font-scale", String(scale));
  root.style.setProperty(
    "--glass-surface",
    resolvedTheme === "dark" ? `rgba(23, 25, 29, ${Math.max(0.86, alpha)})` : `rgba(255, 255, 255, ${Math.max(0.92, alpha)})`
  );
  root.style.setProperty(
    "--glass-elevated",
    resolvedTheme === "dark" ? "#1E2127" : "#FFFFFF"
  );

  const reduced = prefersReducedMotion(prefs);
  const subtle = prefs.animation_intensity === "subtle";
  root.setAttribute("data-motion", reduced ? "reduced" : subtle ? "subtle" : "full");
}

export function prefersReducedMotion(prefs: { reduced_motion?: boolean | number; animation_intensity?: string }): boolean {
  return Boolean(prefs.reduced_motion)
    || prefs.animation_intensity === "reduced"
    || Boolean(window.matchMedia?.("(prefers-reduced-motion: reduce)").matches);
}
