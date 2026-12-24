import { useCallback, useRef } from "react";
import { notchMotion, type MorphPhaseKind } from "../../design/motion";
import { useMorphDimensions } from "../../design/useMorphDimensions";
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
  contentStyle: React.CSSProperties;
  onFrameSize: (cb: (width: number, height: number, pathD: string, settled: boolean) => void) => void;
}

export function useNotchSize(
  state: NotchState,
  desiredWidth: number,
  desiredHeight: number,
  reducedMotion: boolean,
): NotchSizeResult {
  const expandable = mayNotchExpand(state);
  const targetWidth =
    state === "bump"
      ? NOTCH_BUMP_WIDTH
      : expandable
        ? Math.max(NOTCH_IDLE_WIDTH, Math.min(NOTCH_MAX_WIDTH, Math.round(desiredWidth)))
        : NOTCH_IDLE_WIDTH;
  const targetHeight =
    state === "bump"
      ? NOTCH_BUMP_HEIGHT
      : expandable
        ? Math.max(NOTCH_IDLE_HEIGHT, Math.min(NOTCH_MAX_HEIGHT, Math.round(desiredHeight)))
        : NOTCH_IDLE_HEIGHT;

  const prevTargetRef = useRef({ w: targetWidth, h: targetHeight });
  let phaseKind: MorphPhaseKind = "grow";
  const prevArea = prevTargetRef.current.w * prevTargetRef.current.h;
  const nextArea = targetWidth * targetHeight;
  if (state === "bump") {
    phaseKind = "retract";
  } else if (prevTargetRef.current.w <= NOTCH_BUMP_WIDTH + 4 && targetWidth >= NOTCH_IDLE_WIDTH) {
    phaseKind = "reveal";
  } else if (nextArea < prevArea) {
    phaseKind = "shrink";
  } else {
    phaseKind = "grow";
  }
  prevTargetRef.current = { w: targetWidth, h: targetHeight };

  const liveRef = useRef({ w: targetWidth, h: targetHeight });
  const listenerRef = useRef<((w: number, h: number, d: string, settled: boolean) => void) | null>(null);

  const handleFrame = useCallback((w: number, h: number, settled: boolean) => {
    liveRef.current = { w, h };
    listenerRef.current?.(w, h, buildNotchPath(w, h), settled);
  }, []);

  const { contentStyle } = useMorphDimensions({
    targetWidth,
    targetHeight,
    phaseKind,
    reducedMotion,
    minWidth: NOTCH_BUMP_WIDTH,
    maxWidth: NOTCH_MAX_WIDTH,
    minHeight: NOTCH_BUMP_HEIGHT,
    maxHeight: NOTCH_MAX_HEIGHT,
    onFrame: handleFrame,
    telemetryName: "notch",
  });

  const onFrameSize = useCallback(
    (cb: (width: number, height: number, pathD: string, settled: boolean) => void) => {
      listenerRef.current = cb;
      cb(liveRef.current.w, liveRef.current.h, buildNotchPath(liveRef.current.w, liveRef.current.h), true);
    },
    [],
  );

  void notchMotion;

  return {
    targetWidth,
    targetHeight,
    isExpanded: expandable && (targetWidth > NOTCH_IDLE_WIDTH || targetHeight > NOTCH_IDLE_HEIGHT),
    contentStyle,
    onFrameSize,
  };
}
