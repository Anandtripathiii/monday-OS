import React, { useEffect, useRef } from "react";
import {
  buildNotchPath,
  NOTCH_CANVAS_HEIGHT,
  NOTCH_CANVAS_WIDTH,
  NOTCH_IDLE_HEIGHT,
  NOTCH_IDLE_WIDTH,
  type NotchState,
} from "./notchMachine";

interface NotchShellProps {
  state: NotchState;
  targetWidth: number;
  targetHeight: number;
  reducedMotion: boolean;
  onFrameSize: (cb: (width: number, height: number, pathD: string) => void) => void;
  onPointerPresence: (inside: boolean) => void;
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
  onFrameSize,
  onPointerPresence,
  onNotchClick,
  children,
}) => {
  const pathRef = useRef<SVGPathElement | null>(null);
  const contentBoxRef = useRef<HTMLDivElement | null>(null);
  const liveDimsRef = useRef({ width: NOTCH_IDLE_WIDTH, height: NOTCH_IDLE_HEIGHT });
  const interactiveRef = useRef<boolean | null>(null);

  useEffect(() => {
    if (pathRef.current && !pathRef.current.getAttribute("d")) {
      pathRef.current.setAttribute("d", buildNotchPath(NOTCH_IDLE_WIDTH, NOTCH_IDLE_HEIGHT));
    }
    onFrameSize((w, h, pathD) => {
      liveDimsRef.current = { width: w, height: h };
      if (pathRef.current) {
        pathRef.current.setAttribute("d", pathD);
      }
    });
  }, [onFrameSize]);

  useEffect(() => {
    const cx = NOTCH_CANVAS_WIDTH / 2;
    const setInteractive = (inside: boolean) => {
      if (interactiveRef.current === inside) return;
      interactiveRef.current = inside;
      onPointerPresence(inside);
    };
    const onMove = (ev: MouseEvent) => {
      const { width, height } = liveDimsRef.current;
      const half = width / 2 + 10;
      const inside =
        ev.clientX >= cx - half &&
        ev.clientX <= cx + half &&
        ev.clientY >= 0 &&
        ev.clientY <= height;
      setInteractive(inside);
    };
    const onLeave = () => setInteractive(false);
    window.addEventListener("mousemove", onMove, { passive: true });
    document.addEventListener("mouseleave", onLeave);
    return () => {
      window.removeEventListener("mousemove", onMove);
      document.removeEventListener("mouseleave", onLeave);
    };
  }, [onPointerPresence]);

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
          fill="#000000"
          style={{
            pointerEvents: "auto",
            cursor: state === "idle" ? "pointer" : "default",
            transition: reducedMotion ? "opacity 150ms ease" : undefined,
          }}
          onClick={onNotchClick}
        />
      </svg>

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
          padding: "10px 18px 12px 14px",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          pointerEvents: "auto",
          cursor: state === "idle" ? "pointer" : "default",
          overflow: "hidden",
          transition: reducedMotion ? "opacity 150ms ease" : undefined,
        }}
        onClick={onNotchClick}
      >
        {children}
      </div>
    </div>
  );
};
