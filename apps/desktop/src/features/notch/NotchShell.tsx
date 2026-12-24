import React, { useEffect, useRef } from "react";
import {
  buildNotchPath,
  NOTCH_BUMP_HEIGHT,
  NOTCH_BUMP_WIDTH,
  NOTCH_CANVAS_HEIGHT,
  NOTCH_CANVAS_WIDTH,
  NOTCH_HOTZONE_HEIGHT,
  NOTCH_HOTZONE_WIDTH,
  type NotchState,
} from "./notchMachine";

interface NotchShellProps {
  state: NotchState;
  targetWidth: number;
  targetHeight: number;
  reducedMotion: boolean;
  hasUnread?: boolean;
  onFrameSize: (cb: (width: number, height: number, pathD: string, settled: boolean) => void) => void;
  onPointerPresence: (inside: boolean) => void;
  onRevealZoneChange?: (inRevealZone: boolean) => void;
  onNotchClick?: () => void;
  children: React.ReactNode;
}

/**
 * Single physical-notch SVG path anchored flush to the top edge (y = 0) of the monitor.
 * Animates path `d` via motion spring inside a fixed transparent canvas window so
 * neither Electron bounds nor CSS layout thrash per frame.
 */
export const NotchShell: React.FC<NotchShellProps> = ({
  state,
  targetWidth,
  targetHeight,
  reducedMotion,
  hasUnread = false,
  onFrameSize,
  onPointerPresence,
  onRevealZoneChange,
  onNotchClick,
  children,
}) => {
  const pathRef = useRef<SVGPathElement | null>(null);
  const clipLayerRef = useRef<HTMLDivElement | null>(null);
  const contentBoxRef = useRef<HTMLDivElement | null>(null);
  const stateRef = useRef(state);
  stateRef.current = state;
  const liveDimsRef = useRef({
    width: state === "bump" ? NOTCH_BUMP_WIDTH : targetWidth,
    height: state === "bump" ? NOTCH_BUMP_HEIGHT : targetHeight,
  });
  const targetWidthRef = useRef(targetWidth);
  targetWidthRef.current = targetWidth;
  const interactiveRef = useRef<boolean | null>(null);
  const zoneRef = useRef<boolean | null>(null);

  useEffect(() => {
    const initD = buildNotchPath(
      stateRef.current === "bump" ? NOTCH_BUMP_WIDTH : targetWidth,
      stateRef.current === "bump" ? NOTCH_BUMP_HEIGHT : targetHeight,
    );
    if (pathRef.current && !pathRef.current.getAttribute("d")) {
      pathRef.current.setAttribute("d", initD);
    }
    if (clipLayerRef.current && !clipLayerRef.current.style.clipPath) {
      clipLayerRef.current.style.clipPath = `path("${initD}")`;
    }
    onFrameSize((w, h, pathD) => {
      liveDimsRef.current = { width: w, height: h };
      if (pathRef.current) {
        pathRef.current.setAttribute("d", pathD);
      }
      if (clipLayerRef.current) {
        clipLayerRef.current.style.clipPath = `path("${pathD}")`;
      }
      if (contentBoxRef.current) {
        const inset = (targetWidthRef.current - w) / 2;
        contentBoxRef.current.style.setProperty("--notch-inset-x", `${inset.toFixed(2)}px`);
      }
    });
  }, [onFrameSize]);

  useEffect(() => {
    if (state === "bump" && interactiveRef.current !== false) {
      interactiveRef.current = false;
      onPointerPresence(false);
    }
  }, [state, onPointerPresence]);

  useEffect(() => {
    const cx = NOTCH_CANVAS_WIDTH / 2;
    const hotHalf = NOTCH_HOTZONE_WIDTH / 2;
    const setInteractive = (inside: boolean) => {
      if (interactiveRef.current === inside) return;
      interactiveRef.current = inside;
      onPointerPresence(inside);
    };
    const setZone = (inZone: boolean) => {
      if (zoneRef.current === inZone) return;
      zoneRef.current = inZone;
      onRevealZoneChange?.(inZone);
    };
    const onMove = (ev: MouseEvent) => {
      const { width, height } = liveDimsRef.current;
      const shapeHalf = width / 2 + 4;
      const inShape =
        ev.clientX >= cx - shapeHalf &&
        ev.clientX <= cx + shapeHalf &&
        ev.clientY >= 0 &&
        ev.clientY <= height;
      const inHotZone =
        ev.clientX >= cx - hotHalf &&
        ev.clientX <= cx + hotHalf &&
        ev.clientY >= 0 &&
        ev.clientY <= NOTCH_HOTZONE_HEIGHT;
      const isBump = stateRef.current === "bump";
      setZone(inHotZone || inShape);
      setInteractive(!isBump && inShape);
    };
    const onLeave = () => {
      setZone(false);
      setInteractive(false);
    };
    window.addEventListener("mousemove", onMove, { passive: true });
    document.addEventListener("mouseleave", onLeave);
    return () => {
      window.removeEventListener("mousemove", onMove);
      document.removeEventListener("mouseleave", onLeave);
    };
  }, [onPointerPresence, onRevealZoneChange]);

  return (
    <div
      className="notch-viewport"
      data-notch-state={state}
      data-target-width={targetWidth}
      data-target-height={targetHeight}
      style={{
        width: NOTCH_CANVAS_WIDTH,
        height: NOTCH_CANVAS_HEIGHT,
        position: "relative",
        margin: "0 auto",
        pointerEvents: "none",
        userSelect: "none",
        overflow: "hidden",
      }}
    >
      <svg
        width={NOTCH_CANVAS_WIDTH}
        height={NOTCH_CANVAS_HEIGHT}
        viewBox={`0 0 ${NOTCH_CANVAS_WIDTH} ${NOTCH_CANVAS_HEIGHT}`}
        style={{
          position: "absolute",
          top: 0,
          left: 0,
          pointerEvents: "none",
          display: "block",
        }}
        aria-hidden="true"
      >
        <path
          ref={pathRef}
          className="notch-svg-path"
          fill="var(--notch)"
          style={{
            pointerEvents: state === "bump" ? "none" : "auto",
            cursor: state === "idle" ? "pointer" : "default",
            transition: reducedMotion ? "opacity 150ms ease" : undefined,
          }}
          onClick={state === "bump" ? undefined : onNotchClick}
        />
      </svg>

      <div
        ref={clipLayerRef}
        style={{
          position: "absolute",
          inset: 0,
          pointerEvents: "none",
        }}
      >
        <div
          ref={contentBoxRef}
          className={`notch-content-layer ${reducedMotion ? "is-reduced" : ""}`}
          data-notch-box="true"
          style={{
            position: "absolute",
            top: 0,
            left: "50%",
            width: targetWidth,
            height: targetHeight,
            transform: "translateX(-50%)",
            padding: state === "bump" ? 0 : "10px 18px 12px 14px",
            display: "flex",
            flexDirection: "column",
            justifyContent: "flex-start",
            gap: 6,
            pointerEvents: state === "bump" ? "none" : "auto",
            cursor: state === "idle" ? "pointer" : "default",
            overflow: "hidden",
            transition: reducedMotion ? "opacity 150ms ease" : undefined,
          }}
          onClick={state === "bump" ? undefined : onNotchClick}
        >
          {state === "bump" ? (
            hasUnread ? <span className="notch-bump-glow" aria-hidden="true" /> : null
          ) : (
            children
          )}
        </div>
      </div>
    </div>
  );
};
