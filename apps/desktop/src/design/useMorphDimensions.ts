import { useEffect, useRef, useState } from "react";
import {
  evaluateCubicBezier,
  notchMotion,
  snapToDevicePixel,
  type MorphPhaseKind,
} from "./motion";

export interface MorphDimensionsInput {
  targetWidth: number;
  targetHeight: number;
  /** Distinguishes bump->idle ("reveal") vs idle->expanded ("grow") vs shrink/retract. */
  phaseKind: MorphPhaseKind;
  reducedMotion: boolean;
  minWidth?: number;
  maxWidth?: number;
  minHeight?: number;
  maxHeight?: number;
  /** Callback invoked at 60/120Hz ONLY while actively morphing, plus once on settle/mount. */
  onFrame: (width: number, height: number, settled: boolean) => void;
  /** Optional telemetry tag (e.g. "notch" or "sidepanel") to record frame deltas during stress tests. */
  telemetryName?: string;
}

export interface MorphContentPhase {
  /** Whether inner content should currently be faded in ("visible") or faded out ("hidden"). */
  contentVisible: boolean;
  /** CSS style object driving GPU-only content fade/settle choreography. */
  contentStyle: React.CSSProperties;
}

/**
 * Single rAF morph controller with:
 * - exact ease curves from `notchMotion` (ease-out 340/380ms grow, ease-in-out 260ms shrink)
 * - velocity-continuous interruption recovery (never snaps or resets to 0)
 * - shrink choreography (fade text out 140ms BEFORE shrinking shape; interruptible if re-expanded)
 * - zero rAF frames and zero timers at rest, with final device-pixel snapping
 */
export function useMorphDimensions({
  targetWidth,
  targetHeight,
  phaseKind,
  reducedMotion,
  minWidth = 8,
  maxWidth = 800,
  minHeight = 8,
  maxHeight = 900,
  onFrame,
  telemetryName,
}: MorphDimensionsInput): MorphContentPhase {
  const onFrameRef = useRef(onFrame);
  onFrameRef.current = onFrame;

  const isGrowing = phaseKind === "reveal" || phaseKind === "grow";
  const currentRef = useRef({
    w: targetWidth,
    h: targetHeight,
    vw: 0,
    vh: 0,
  });
  const rafRef = useRef<number>(0);
  const shrinkDelayTimerRef = useRef<number | null>(null);
  const enterDelayTimerRef = useRef<number | null>(null);

  const [contentVisible, setContentVisible] = useState(true);
  const [reducedTick, setReducedTick] = useState(0);

  useEffect(() => {
    const clearTimers = () => {
      if (shrinkDelayTimerRef.current !== null) {
        window.clearTimeout(shrinkDelayTimerRef.current);
        shrinkDelayTimerRef.current = null;
      }
      if (enterDelayTimerRef.current !== null) {
        window.clearTimeout(enterDelayTimerRef.current);
        enterDelayTimerRef.current = null;
      }
    };
    const stopRaf = () => {
      if (rafRef.current) {
        window.cancelAnimationFrame(rafRef.current);
        rafRef.current = 0;
      }
    };

    const goalW = snapToDevicePixel(Math.max(minWidth, Math.min(maxWidth, targetWidth)));
    const goalH = snapToDevicePixel(Math.max(minHeight, Math.min(maxHeight, targetHeight)));

    if (
      Math.abs(currentRef.current.w - goalW) < 0.25 &&
      Math.abs(currentRef.current.h - goalH) < 0.25 &&
      Math.abs(currentRef.current.vw) < 1 &&
      Math.abs(currentRef.current.vh) < 1
    ) {
      clearTimers();
      stopRaf();
      currentRef.current = { w: goalW, h: goalH, vw: 0, vh: 0 };
      onFrameRef.current(goalW, goalH, true);
      setContentVisible(true);
      return;
    }

    if (reducedMotion) {
      clearTimers();
      stopRaf();
      currentRef.current = { w: goalW, h: goalH, vw: 0, vh: 0 };
      setContentVisible(true);
      setReducedTick((t) => t + 1);
      onFrameRef.current(goalW, goalH, true);
      return;
    }

    const startShapeMorph = () => {
      stopRaf();
      const spec = notchMotion[phaseKind];
      const [x1, y1, x2, y2] = spec.ease;
      const durMs = spec.durationMs;
      const startW = currentRef.current.w;
      const startH = currentRef.current.h;
      const initVw = currentRef.current.vw;
      const initVh = currentRef.current.vh;
      const dx = goalW - startW;
      const dy = goalH - startH;
      const isInterrupted = Math.hypot(initVw, initVh) >= 12;

      let startTs = 0;
      let prevTs = 0;
      let prevW = startW;
      let prevH = startH;

      const step = (now: number) => {
        if (!startTs) {
          startTs = now;
          prevTs = now;
        }
        const elapsedMs = now - startTs;
        const frameDtMs = now - prevTs;
        if (telemetryName && prevTs > 0 && elapsedMs > 0) {
          const wObj = window as unknown as Record<string, any>;
          const store = (wObj.__mondayMorphTelemetry ||= {});
          const arr: number[] = (store[telemetryName] ||= []);
          arr.push(frameDtMs);
        }
        prevTs = now;

        const tNorm = Math.max(0, Math.min(1, elapsedMs / durMs));
        const { y } = evaluateCubicBezier(tNorm, x1, y1, x2, y2);

        let w = startW + dx * y;
        let h = startH + dy * y;

        // Smoothly damp out pre-existing velocity only when interrupted mid-flight (~22ms decay -> zero bounce)
        if (isInterrupted && elapsedMs < 150) {
          const tSec = elapsedMs / 1000;
          const damp = Math.exp(-tSec / 0.022);
          w += initVw * tSec * damp;
          h += initVh * tSec * damp;
          w = Math.max(Math.min(startW, goalW) - 4, Math.min(Math.max(startW, goalW) + 4, w));
          h = Math.max(Math.min(startH, goalH) - 4, Math.min(Math.max(startH, goalH) + 4, h));
        }

        const dtSec = Math.max(0.001, frameDtMs / 1000);
        currentRef.current = {
          w,
          h,
          vw: (w - prevW) / dtSec,
          vh: (h - prevH) / dtSec,
        };
        prevW = w;
        prevH = h;

        if (tNorm >= 1) {
          rafRef.current = 0;
          const finalW = snapToDevicePixel(goalW);
          const finalH = snapToDevicePixel(goalH);
          currentRef.current = { w: finalW, h: finalH, vw: 0, vh: 0 };
          onFrameRef.current(finalW, finalH, true);
          return;
        }

        onFrameRef.current(w, h, false);
        rafRef.current = window.requestAnimationFrame(step);
      };

      rafRef.current = window.requestAnimationFrame(step);
    };

    clearTimers();
    if (isGrowing) {
      // Growing: start shape morph immediately, fade content in when ~55% open (140ms)
      setContentVisible(false);
      startShapeMorph();
      enterDelayTimerRef.current = window.setTimeout(() => {
        setContentVisible(true);
      }, notchMotion.contentEnterDelayMs);
    } else {
      // Shrinking: fade text out first (140ms), then shrink shape (interruptible)
      setContentVisible(false);
      shrinkDelayTimerRef.current = window.setTimeout(() => {
        startShapeMorph();
      }, notchMotion.contentExitDurationMs);
    }

    return () => {
      clearTimers();
      stopRaf();
    };
  }, [targetWidth, targetHeight, phaseKind, isGrowing, reducedMotion, minWidth, maxWidth, minHeight, maxHeight, telemetryName]);

  void reducedTick;

  const contentStyle: React.CSSProperties = reducedMotion
    ? {
        opacity: contentVisible ? 1 : 0,
        transition: `opacity ${notchMotion.reducedFadeMs}ms ease`,
        willChange: "opacity",
      }
    : {
        opacity: contentVisible ? 1 : 0,
        transform: contentVisible ? "translate3d(0, 0, 0)" : `translate3d(0, ${notchMotion.contentEnterOffsetPx}px, 0)`,
        transition: contentVisible
          ? `opacity ${notchMotion.contentEnterDurationMs}ms ${notchMotion.reveal.css}, transform ${notchMotion.contentEnterDurationMs}ms ${notchMotion.reveal.css}`
          : `opacity ${notchMotion.contentExitDurationMs}ms ${notchMotion.shrink.css}, transform ${notchMotion.contentExitDurationMs}ms ${notchMotion.shrink.css}`,
        willChange: "opacity, transform",
      };

  return { contentVisible, contentStyle };
}
