import React from "react";

export const GlassPanel: React.FC<{
  children: React.ReactNode;
  elevated?: boolean;
  className?: string;
  style?: React.CSSProperties;
}> = ({ children, elevated = false, className = "", style }) => (
  <div className={`glass-panel ${elevated ? "glass-elevated" : ""} ${className}`} style={style}>
    {children}
  </div>
);

export const AnimatedHeading: React.FC<{
  title: string;
  subtitle?: string;
  right?: React.ReactNode;
}> = ({ title, subtitle, right }) => (
  <div className="page-header-anim" style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: 12, marginBottom: 16 }}>
    <div style={{ minWidth: 0, flex: "1 1 220px" }}>
      <h2 className="heading-title">{title}</h2>
      {subtitle && <p className="heading-sub">{subtitle}</p>}
    </div>
    {right && <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap", maxWidth: "100%" }}>{right}</div>}
  </div>
);

export const RealAudioWaveform: React.FC<{
  active: boolean;
  level: number; // 0..100 from real mic or TTS output RMS
  mode: "listening" | "speaking" | "thinking" | "idle";
  bars?: number;
  height?: number;
  accentColor?: string;
}> = ({ active, level, mode, bars = 20, height = 34, accentColor }) => {
  // Smooth frequency-band profile derived deterministically from real RMS level (zero random fake waves)
  const clamped = active ? Math.max(4, Math.min(100, level)) : 0;
  return (
    <div
      className="real-waveform"
      aria-label={`Audio level ${clamped}%`}
      style={{ height, display: "flex", alignItems: "center", justifyContent: "center", gap: 3 }}
    >
      {Array.from({ length: bars }, (_, idx) => {
        const distCenter = 1 - Math.abs(idx - (bars - 1) / 2) / ((bars - 1) / 2 + 0.01);
        const envelope = 0.42 + 0.58 * distCenter;
        const barH =
          mode === "idle" || !active
            ? 3
            : mode === "thinking"
              ? Math.max(4, Math.round(height * (0.16 + 0.14 * distCenter)))
              : Math.max(4, Math.round(height * Math.min(1, (clamped / 100) * envelope + 0.08)));
        const bg =
          accentColor ||
          (mode === "speaking"
            ? "var(--accent-chart-soft)"
            : mode === "listening"
              ? "var(--accent)"
              : mode === "thinking"
                ? "var(--warning)"
                : "var(--text-muted)");
        return (
          <span
            key={idx}
            style={{
              width: 3,
              height: barH,
              borderRadius: 99,
              background: bg,
              opacity: active ? 0.92 : 0.28,
              transition: "height 95ms cubic-bezier(0.22, 1, 0.36, 1), opacity 160ms ease",
            }}
          />
        );
      })}
    </div>
  );
};

export const ToggleSwitch: React.FC<{
  checked: boolean;
  onChange: (next: boolean) => void;
  label: string;
  hint?: string;
}> = ({ checked, onChange, label, hint }) => (
  <label className="toggle-row">
    <div style={{ flex: 1 }}>
      <div style={{ fontSize: 13.5, fontWeight: 500, color: "var(--text)" }}>{label}</div>
      {hint && <div style={{ fontSize: 12, color: "var(--text-muted)", marginTop: 2 }}>{hint}</div>}
    </div>
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      className={`toggle-pill ${checked ? "on" : ""}`}
      onClick={() => onChange(!checked)}
    >
      <span className="toggle-thumb" />
    </button>
  </label>
);
