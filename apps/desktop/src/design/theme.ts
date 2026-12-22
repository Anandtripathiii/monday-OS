export const CORAL_DARK_TOKENS = {
  bgWindow: "#0B0909",
  bgSidebar: "#100D0D",
  bgSurface: "#171313",
  bgRaised: "#201A1A",
  border: "rgba(255, 235, 230, 0.08)",
  text: "#F6F1EF",
  textMuted: "#A39A97",
  textFaint: "#8C827F",
  accent: "#FF5A4F",
  accentHover: "#FF6E64",
  accentPress: "#E94B41",
  accentText: "#FF7A6E",
  accentSoft: "rgba(255, 90, 79, 0.14)",
  onAccent: "#1A0908",
  focus: "#FFC9C2",
  success: "#3DDC84",
  danger: "#E11D48",
  notch: "#000000",
} as const;

export const CORAL_LIGHT_TOKENS = {
  bgWindow: "#FBF7F6",
  bgSidebar: "#F3ECEA",
  bgSurface: "#FFFFFF",
  bgRaised: "#F6EFED",
  border: "rgba(60, 20, 15, 0.10)",
  text: "#1E1514",
  textMuted: "#7A6C69",
  accent: "#D23B32",
  accentHover: "#DC4A41",
  accentPress: "#BC2F27",
  accentText: "#B3261E",
  accentSoft: "rgba(210, 59, 50, 0.10)",
  onAccent: "#FFFFFF",
  focus: "#B3261E",
  success: "#15803D",
  danger: "#BE123C",
  notch: "#000000",
} as const;

export const CORAL_CHART_PALETTE = ["#FF5A4F", "#FF8A7A", "#C4453C", "#A39A97", "#6F6764"] as const;

/** Runtime CSS token reader for Canvas 2D / WebGL / SVG components so no color literal lives outside theme. */
export function readCssToken(name: string, fallback = ""): string {
  if (typeof window === "undefined" || typeof document === "undefined") return fallback;
  const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return v || fallback;
}

export function hexToRgbTuple(hex: string): [number, number, number] {
  const clean = hex.replace(/^#/, "");
  if (clean.length === 3) {
    return [
      parseInt(clean[0] + clean[0], 16),
      parseInt(clean[1] + clean[1], 16),
      parseInt(clean[2] + clean[2], 16),
    ];
  }
  if (clean.length >= 6) {
    return [
      parseInt(clean.slice(0, 2), 16),
      parseInt(clean.slice(2, 4), 16),
      parseInt(clean.slice(4, 6), 16),
    ];
  }
  return [255, 90, 79];
}

export function rgbaFromHex(hex: string, alpha: number): string {
  const [r, g, b] = hexToRgbTuple(hex);
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}
