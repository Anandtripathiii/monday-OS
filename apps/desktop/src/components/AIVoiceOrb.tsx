import React, { useEffect, useRef } from "react";
import type { AudioBands } from "../services/api";
import { CORAL_DARK_TOKENS, readCssToken, rgbaFromHex } from "../design/theme";

export interface OrbProps {
  voiceState: string;
  audioLevel: number;
  audioBands?: AudioBands;
  isSpeaking?: boolean;
  voiceGender?: "male" | "female";
  size?: number;
  accentColor?: string;
  orbStyle?: "neural" | "fluid" | "minimal";
  particleDensity?: number;
  lightingIntensity?: number;
  audioSensitivity?: number;
  fpsLimit?: number;
  performanceMode?: "balanced" | "quality" | "low_power";
  reducedMotion?: boolean;
  notificationPulse?: boolean;
  onClick?: () => void;
  title?: string;
}

/**
 * Nothing Hardware Glyph Inspired Monochrome + Signature Red Concentric Sphere:
 * Segmented Glyph LED arcs & micro-lattice matrix driven by real FFT [low, mid, high, peak] bands.
 * Zero blurry gradients, zero neon rainbows, steady silhouette with razor-clean contrast.
 */
export const AIVoiceOrb: React.FC<OrbProps> = ({
  voiceState,
  audioLevel,
  audioBands,
  isSpeaking = false,
  voiceGender = "female",
  size = 112,
  accentColor,
  orbStyle = "neural",
  particleDensity = 0.75,
  lightingIntensity = 0.85,
  audioSensitivity = 1.0,
  fpsLimit = 60,
  performanceMode = "balanced",
  reducedMotion = false,
  notificationPulse = false,
  onClick,
  title,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const propsRef = useRef({
    voiceState,
    audioLevel,
    audioBands,
    isSpeaking,
    voiceGender,
    accentColor,
    orbStyle,
    particleDensity,
    lightingIntensity,
    audioSensitivity,
    fpsLimit,
    performanceMode,
    reducedMotion,
    notificationPulse,
  });
  propsRef.current = {
    voiceState,
    audioLevel,
    audioBands,
    isSpeaking,
    voiceGender,
    accentColor,
    orbStyle,
    particleDensity,
    lightingIntensity,
    audioSensitivity,
    fpsLimit,
    performanceMode,
    reducedMotion,
    notificationPulse,
  };

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let rafId = 0;
    let t = 0;
    let lastDraw = 0;
    let smLow = 0;
    let smMid = 0;
    let smHigh = 0;
    let smAmp = 0;
    let pulseDecay = 0;
    let prevState = "";
    let disposed = false;

    const shouldAnimateNow = () => {
      const p = propsRef.current;
      if (p.reducedMotion || document.hidden) return false;
      const st = p.isSpeaking ? "speaking" : (p.voiceState || "standby");
      if (st === "disabled") return false;
      if (st === "standby" && pulseDecay <= 0.03 && !p.notificationPulse && (p.audioLevel || 0) < 2) {
        return false;
      }
      return true;
    };

    const renderFrame = (now: number) => {
      rafId = 0;
      if (disposed) return;
      const p = propsRef.current;
      const animate = shouldAnimateNow();
      if (animate) {
        const effFps = p.performanceMode === "low_power" ? 24 : Math.max(20, Math.min(36, p.fpsLimit || 36));
        if (lastDraw && now - lastDraw < 1000 / effFps) {
          rafId = window.requestAnimationFrame(renderFrame);
          return;
        }
      }
      const dt = Math.min(0.05, lastDraw ? (now - lastDraw) / 1000 : 0.016);
      lastDraw = now;

      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const px = Math.round(size * dpr);
      if (canvas.width !== px || canvas.height !== px) {
        canvas.width = px;
        canvas.height = px;
      }

      if (p.voiceState !== prevState) {
        if (p.voiceState === "wake_word_detected" || p.voiceState === "completed") pulseDecay = 1.0;
        prevState = p.voiceState;
      }
      if (p.notificationPulse) pulseDecay = Math.max(pulseDecay, 0.9);
      pulseDecay = Math.max(0, pulseDecay - dt * 1.25);

      const st = p.isSpeaking ? "speaking" : (p.voiceState || "standby");
      const sens = Math.max(0.3, Math.min(2.2, p.audioSensitivity || 1.0));
      const rawAmp = Math.min(1, ((p.audioLevel || 0) / 80) * sens);
      const rawLow = Math.min(1, ((p.audioBands?.low ?? p.audioLevel ?? 0) / 80) * sens);
      const rawMid = Math.min(1, ((p.audioBands?.mid ?? p.audioLevel ?? 0) / 80) * sens);
      const rawHigh = Math.min(1, ((p.audioBands?.high ?? p.audioLevel ?? 0) / 80) * sens);

      const atk = 0.25;
      smAmp += (rawAmp - smAmp) * atk;
      smLow += (rawLow - smLow) * atk;
      smMid += (rawMid - smMid) * atk;
      smHigh += (rawHigh - smHigh) * atk;

      const motionScale = p.reducedMotion ? 0.15 : 1.0;
      const spd =
        st === "understanding" || st === "thinking" || st === "executing"
          ? 2.1
          : st === "speaking" || st === "listening"
            ? 1.5
            : st === "disabled"
              ? 0.2
              : 0.7;
      t += dt * spd * motionScale;

      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, size, size);

      const cx = size / 2;
      const cy = size / 2;
      const R = size * 0.37;
      const light = Math.max(0.3, Math.min(1.4, p.lightingIntensity || 0.85));
      const accentHex = readCssToken("--accent", CORAL_DARK_TOKENS.accent);
      const red = p.accentColor || accentHex;
      const chassisHex = readCssToken("--notch", CORAL_DARK_TOKENS.notch);
      const inkHex = readCssToken("--notch-text", CORAL_DARK_TOKENS.text);

      // 1. Matte Coral-Black Hardware Chassis Sphere
      ctx.fillStyle = chassisHex;
      ctx.beginPath();
      ctx.arc(cx, cy, R * 1.12, 0, Math.PI * 2);
      ctx.fill();

      ctx.strokeStyle =
        st === "listening" || st === "wake_word_detected" || st === "error" || p.notificationPulse
          ? red
          : rgbaFromHex(inkHex, 0.22);
      ctx.lineWidth = Math.max(1, size * 0.015);
      ctx.beginPath();
      ctx.arc(cx, cy, R * 1.12, 0, Math.PI * 2);
      ctx.stroke();

      // 2. Micro-Dot Matrix Lattice Inside Core
      if (p.orbStyle !== "minimal" && size >= 32) {
        const rings = size >= 90 ? 4 : 2;
        const baseDots = Math.round(10 * Math.max(0.4, Math.min(1.2, p.particleDensity ?? 0.75)));
        for (let ring = 1; ring <= rings; ring++) {
          const rr = (R * 0.82 * ring) / rings;
          const cnt = Math.max(6, Math.round(baseDots * (ring / rings) * 1.6));
          for (let i = 0; i < cnt; i++) {
            const ang = (i / cnt) * Math.PI * 2 + (ring % 2 === 0 ? t * 0.25 : -t * 0.2);
            const bandEnergy = ring === 1 ? smLow : ring === 2 ? smMid : smHigh;
            const dotR = Math.max(0.75, (size / 120) * (1.1 + bandEnergy * 1.6));
            const alpha = st === "disabled" ? 0.14 : Math.min(0.92, (0.20 + bandEnergy * 0.65) * light);
            const x = cx + Math.cos(ang) * rr * (1 + bandEnergy * 0.08 * motionScale);
            const y = cy + Math.sin(ang) * rr * (1 + bandEnergy * 0.08 * motionScale);
            ctx.fillStyle =
              st === "listening" && ring === 1 && i % 2 === 0
                ? red
                : rgbaFromHex(inkHex, Number(alpha.toFixed(2)));
            ctx.beginPath();
            ctx.arc(x, y, dotR, 0, Math.PI * 2);
            ctx.fill();
          }
        }
      }

      // 3. Concentric Hardware Glyph LED Arcs driven by FFT bands
      const arcConfigs =
        st === "disabled"
          ? [{ r: 0.94, a0: 0, span: Math.PI * 1.9, col: rgbaFromHex(inkHex, 0.16), w: 1.4 }]
          : st === "understanding" || st === "thinking" || st === "executing"
            ? [
                { r: 0.96, a0: t * 2.6, span: Math.PI * 0.72, col: inkHex, w: 2.2 },
                { r: 0.96, a0: t * 2.6 + Math.PI, span: Math.PI * 0.55, col: red, w: 2.2 },
                { r: 0.72, a0: -t * 1.8, span: Math.PI * 0.8, col: rgbaFromHex(inkHex, 0.45), w: 1.5 },
              ]
            : st === "speaking"
              ? [
                  { r: 0.96, a0: -0.4 + Math.sin(t * 2) * 0.25, span: Math.PI * (0.45 + smMid * 0.65), col: inkHex, w: 2.4 },
                  { r: 0.96, a0: Math.PI - 0.4 + Math.sin(t * 2) * 0.25, span: Math.PI * (0.45 + smHigh * 0.65), col: inkHex, w: 2.4 },
                  { r: 0.76, a0: t * 1.2, span: Math.PI * (0.5 + smLow * 0.7), col: red, w: 1.8 },
                ]
              : st === "listening" || st === "wake_word_detected"
                ? [
                    { r: 0.96, a0: -Math.PI * 0.5 + t * 0.8, span: Math.PI * (0.65 + smLow * 0.75), col: red, w: 2.6 },
                    { r: 0.96, a0: Math.PI * 0.5 + t * 0.8, span: Math.PI * (0.55 + smMid * 0.75), col: inkHex, w: 2.2 },
                    { r: 0.74, a0: -t * 1.1, span: Math.PI * (0.7 + smHigh * 0.6), col: rgbaFromHex(inkHex, 0.5), w: 1.6 },
                  ]
                : [
                    { r: 0.94, a0: t * 0.4, span: Math.PI * 0.42, col: rgbaFromHex(inkHex, 0.58), w: 1.8 },
                    { r: 0.94, a0: t * 0.4 + Math.PI, span: Math.PI * 0.42, col: rgbaFromHex(inkHex, 0.34), w: 1.8 },
                  ];

      ctx.lineCap = "round";
      for (const arc of arcConfigs) {
        ctx.strokeStyle = arc.col;
        ctx.lineWidth = Math.max(1.2, (size / 96) * arc.w);
        ctx.beginPath();
        ctx.arc(cx, cy, R * arc.r, arc.a0, arc.a0 + arc.span);
        ctx.stroke();
      }

      // 4. Center Signature Status Dot / Aperture Core
      const coreRadius = Math.max(2.6, size * (0.055 + smAmp * 0.035));
      ctx.fillStyle =
        st === "listening" || st === "wake_word_detected" || st === "error" || p.notificationPulse
          ? red
          : st === "disabled"
            ? rgbaFromHex(inkHex, 0.22)
            : inkHex;
      ctx.beginPath();
      ctx.arc(cx, cy, coreRadius, 0, Math.PI * 2);
      ctx.fill();

      // 5. Transient Ring Pulse on Wake / Completed / Alert
      if (pulseDecay > 0.03) {
        const prog = 1 - pulseDecay;
        ctx.strokeStyle = p.notificationPulse || st === "wake_word_detected"
          ? rgbaFromHex(red, Number((pulseDecay * 0.85).toFixed(2)))
          : rgbaFromHex(inkHex, Number((pulseDecay * 0.7).toFixed(2)));
        ctx.lineWidth = 1.6;
        ctx.beginPath();
        ctx.arc(cx, cy, R * (1.12 + prog * 0.25), 0, Math.PI * 2);
        ctx.stroke();
      }

      if (shouldAnimateNow() && !rafId && !disposed) {
        rafId = window.requestAnimationFrame(renderFrame);
      }
    };

    const kick = () => {
      if (!rafId && !disposed) {
        rafId = window.requestAnimationFrame(renderFrame);
      }
    };
    const onVisibility = () => {
      if (!document.hidden) kick();
    };
    const themeObs = new MutationObserver(() => kick());
    themeObs.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    document.addEventListener("visibilitychange", onVisibility);
    kick();
    return () => {
      disposed = true;
      themeObs.disconnect();
      document.removeEventListener("visibilitychange", onVisibility);
      if (rafId) window.cancelAnimationFrame(rafId);
    };
  }, [size, reducedMotion, voiceState, isSpeaking, notificationPulse, audioLevel > 2, accentColor, orbStyle, performanceMode]);

  return (
    <canvas
      ref={canvasRef}
      width={size}
      height={size}
      onClick={onClick}
      title={title}
      style={{
        width: size,
        height: size,
        flexShrink: 0,
        display: "block",
        cursor: onClick ? "pointer" : "default",
      }}
    />
  );
};
