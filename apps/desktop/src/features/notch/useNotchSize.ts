import { useEffect, useRef, useState } from "react";
import { animate } from "motion";
import {
  buildNotchPath,
  mayNotchExpand,
  NOTCH_BUMP_HEIGHT,
  NOTCH_BUMP_WIDTH,
  NOTCH_IDLE_HEIGHT,
  NOTCH_IDLE_WIDTH,
  NOTCH_MAX_HEIGHT,
  NOTCH_MAX_WIDTH,
  type NotchState,
} from "./notchMachine";

export interface NotchSizeResult {
  targetWidth: number;
  targetHeight: number;
  isExpanded: boolean;
  onFrameSize: (cb: (width: number, height: number, pathD: string) => void) => void;
}

export function useNotchSize(
  state: NotchState,
  desiredWidth: number,
  desiredHeight: number,
  reducedMotion: boolean,
): NotchSizeResult {
  const expandable = mayNotchExpand(state);
  const targetWidth = state === "bump"
    ? NOTCH_BUMP_WIDTH
    : expandable
      ? Math.max(NOTCH_IDLE_WIDTH, Math.min(NOTCH_MAX_WIDTH, Math.round(desiredWidth)))
      : NOTCH_IDLE_WIDTH;
  const targetHeight = state === "bump"
    ? NOTCH_BUMP_HEIGHT
    : expandable
      ? Math.max(NOTCH_IDLE_HEIGHT, Math.min(NOTCH_MAX_HEIGHT, Math.round(desiredHeight)))
      : NOTCH_IDLE_HEIGHT;

  const currentRef = useRef({
    width: state === "bump" ? NOTCH_BUMP_WIDTH : NOTCH_IDLE_WIDTH,
    height: state === "bump" ? NOTCH_BUMP_HEIGHT : NOTCH_IDLE_HEIGHT,
  });
  const listenerRef = useRef<((w: number, h: number, d: string) => void) | null>(null);
  const [crossFadeTick, setCrossFadeTick] = useState(0);

  useEffect(() => {
    const startW = currentRef.current.width;
    const startH = currentRef.current.height;
    if (startW === targetWidth && startH === targetHeight) {
      listenerRef.current?.(targetWidth, targetHeight, buildNotchPath(targetWidth, targetHeight));
      return;
    }

    if (reducedMotion) {
      currentRef.current = { width: targetWidth, height: targetHeight };
      listenerRef.current?.(targetWidth, targetHeight, buildNotchPath(targetWidth, targetHeight));
      setCrossFadeTick((v) => v + 1);
      return;
    }

    const ctrl = animate(0, 1, {
      type: "spring",
      duration: 0.28,
      bounce: 0.14,
      onUpdate: (p) => {
        const w = startW + (targetWidth - startW) * p;
        const h = startH + (targetHeight - startH) * p;
        currentRef.current = { width: w, height: h };
        listenerRef.current?.(w, h, buildNotchPath(w, h));
      },
      onComplete: () => {
        currentRef.current = { width: targetWidth, height: targetHeight };
        listenerRef.current?.(targetWidth, targetHeight, buildNotchPath(targetWidth, targetHeight));
      },
    });
    return () => ctrl.stop();
  }, [targetWidth, targetHeight, reducedMotion]);

  void crossFadeTick;

  return {
    targetWidth,
    targetHeight,
    isExpanded: expandable && (targetWidth > NOTCH_IDLE_WIDTH || targetHeight > NOTCH_IDLE_HEIGHT),
    onFrameSize: (cb) => {
      listenerRef.current = cb;
      cb(
        currentRef.current.width,
        currentRef.current.height,
        buildNotchPath(currentRef.current.width, currentRef.current.height),
      );
    },
  };
}
