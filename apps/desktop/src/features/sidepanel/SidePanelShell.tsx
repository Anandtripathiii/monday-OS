import React, { useCallback, useEffect, useRef } from "react";
import { KeyChip } from "../notch/KeyChip";
import { formatShortcutChips } from "../notch/notchMachine";
import { useMorphDimensions } from "../../design/useMorphDimensions";
import type { MorphPhaseKind } from "../../design/motion";
import {
  buildSidePanelPath,
  clampHandleCenterY,
  SIDEPANEL_CANVAS_WIDTH,
  SIDEPANEL_HANDLE_HEIGHT,
  SIDEPANEL_HANDLE_WIDTH,
  SIDEPANEL_OPEN_WIDTH,
  SIDEPANEL_PEEK_HEIGHT,
  SIDEPANEL_PEEK_WIDTH,
  type SidePanelState,
} from "./sidePanelMachine";
import "./sidepanel.css";

interface SidePanelShellProps {
  state: SidePanelState;
  canvasHeight: number;
  handleCenterY: number;
  openHeight: number;
  reducedMotion: boolean;
  shortcutLabel: string;
  dotsActive: boolean;
  menuMounted: boolean;
  menuVisible: boolean;
  isDraggingHandle: boolean;
  onStartDrag: (clientY: number) => void;
  onHandleHover: (inside: boolean) => void;
  onMenuHover: (inside: boolean) => void;
  onHandleClick: () => void;
  onHideFor: (choice: "10m" | "1h" | "forever") => void;
  onInteractiveChange: (inside: boolean) => void;
  children: React.ReactNode;
}

export const SidePanelShell: React.FC<SidePanelShellProps> = ({
  state,
  canvasHeight,
  handleCenterY,
  openHeight,
  reducedMotion,
  shortcutLabel,
  dotsActive,
  menuMounted,
  menuVisible,
  isDraggingHandle,
  onStartDrag,
  onHandleHover,
  onMenuHover,
  onHandleClick,
  onHideFor,
  onInteractiveChange,
  children,
}) => {
  const pathRef = useRef<SVGPathElement | null>(null);
  const clipRef = useRef<HTMLDivElement | null>(null);
  const contentWrapRef = useRef<HTMLDivElement | null>(null);
  const peekMenuRef = useRef<HTMLDivElement | null>(null);
  const interactiveRef = useRef<boolean | null>(null);
  const liveDimsRef = useRef<{ w: number; h: number }>({
    w: state === "open" ? SIDEPANEL_OPEN_WIDTH : SIDEPANEL_HANDLE_WIDTH,
    h: state === "open" ? Math.min(Math.round(canvasHeight * 0.65), Math.max(260, openHeight)) : SIDEPANEL_HANDLE_HEIGHT,
  });

  const prettyChip = (c: string) =>
    c === "alt" ? "Alt" : c === "shift" ? "Shift" : c === "ctrl" ? "Ctrl" : c;

  const safeCenterY = clampHandleCenterY(handleCenterY, canvasHeight);
  const clampedOpenH = Math.min(Math.round(canvasHeight * 0.65), Math.max(260, openHeight));

  const targetWidth =
    state === "hidden"
      ? 2
      : state === "open"
        ? SIDEPANEL_OPEN_WIDTH
        : state === "peek"
          ? SIDEPANEL_PEEK_WIDTH
          : SIDEPANEL_HANDLE_WIDTH;

  const targetHeight =
    state === "hidden"
      ? 40
      : state === "open"
        ? clampedOpenH
        : state === "peek"
          ? SIDEPANEL_PEEK_HEIGHT
          : SIDEPANEL_HANDLE_HEIGHT;

  const prevStateRef = useRef<SidePanelState>(state);
  let phaseKind: MorphPhaseKind = "grow";
  if (state === "open" && prevStateRef.current !== "open") {
    phaseKind = "reveal";
  } else if (state === "handle" || state === "hidden") {
    phaseKind = prevStateRef.current === "open" ? "retract" : "shrink";
  } else if (state === "peek") {
    phaseKind = prevStateRef.current === "open" ? "shrink" : "reveal";
  }
  prevStateRef.current = state;

  const panelBounds = useCallback((w: number, h: number) => {
    const ear = Math.max(2, Math.min(10, w * 0.28, h * 0.14));
    const minTop = 10 + ear;
    const maxTop = Math.max(minTop, canvasHeight - 10 - ear - h);
    const yT = Math.max(minTop, Math.min(maxTop, safeCenterY - h / 2));
    return { yT, w, h };
  }, [canvasHeight, safeCenterY]);

  const applyFrame = useCallback(
    (w: number, h: number) => {
      const d = buildSidePanelPath(w, h, safeCenterY, canvasHeight);
      if (pathRef.current) {
        pathRef.current.setAttribute("d", d);
      }
      if (clipRef.current) {
        clipRef.current.style.clipPath = `path("${d}")`;
      }
      if (contentWrapRef.current) {
        const b = panelBounds(w, h);
        contentWrapRef.current.style.top = `${Math.round(b.yT)}px`;
        contentWrapRef.current.style.width = `${SIDEPANEL_OPEN_WIDTH}px`;
        contentWrapRef.current.style.height = `${Math.round(clampedOpenH)}px`;
      }
    },
    [safeCenterY, canvasHeight, panelBounds, clampedOpenH],
  );

  const { contentStyle } = useMorphDimensions({
    targetWidth,
    targetHeight,
    phaseKind,
    reducedMotion,
    minWidth: 2,
    maxWidth: SIDEPANEL_OPEN_WIDTH + 8,
    minHeight: 24,
    maxHeight: canvasHeight,
    onFrame: (w, h) => {
      liveDimsRef.current = { w, h };
      applyFrame(w, h);
    },
    telemetryName: "sidepanel",
  });

  // Only re-project SVG vertically when handleCenterY or canvasHeight moves during drag/resize (never snap targetWidth/Height before rAF!)
  useEffect(() => {
    applyFrame(liveDimsRef.current.w, liveDimsRef.current.h);
  }, [safeCenterY, canvasHeight, applyFrame]);

  // Accurate per-pixel hit testing so transparent backdrop remains click-through
  const setInteractive = useCallback(
    (inside: boolean) => {
      if (interactiveRef.current === inside) return;
      interactiveRef.current = inside;
      onInteractiveChange(inside);
    },
    [onInteractiveChange],
  );

  useEffect(() => {
    if (state === "hidden") {
      setInteractive(false);
    }
  }, [state, setInteractive]);

  useEffect(() => {
    const onMove = (e: MouseEvent) => {
      if (state === "hidden") {
        setInteractive(false);
        return;
      }
      if (isDraggingHandle) {
        setInteractive(true);
        return;
      }
      const x = e.clientX;
      const y = e.clientY;
      const b = panelBounds(targetWidth, targetHeight);
      const inShape =
        x >= 0 &&
        x <= (state === "open" ? SIDEPANEL_OPEN_WIDTH + 6 : Math.max(20, targetWidth + 10)) &&
        y >= b.yT - 12 &&
        y <= b.yT + b.h + 12;

      let inPeek = false;
      if (menuMounted && peekMenuRef.current) {
        const mr = peekMenuRef.current.getBoundingClientRect();
        inPeek = x >= mr.left - 8 && x <= mr.right + 8 && y >= mr.top - 8 && y <= mr.bottom + 8;
      }
      setInteractive(inShape || inPeek);
    };
    const onLeave = () => {
      if (!isDraggingHandle) setInteractive(false);
    };
    window.addEventListener("mousemove", onMove);
    document.addEventListener("mouseleave", onLeave);
    return () => {
      window.removeEventListener("mousemove", onMove);
      document.removeEventListener("mouseleave", onLeave);
    };
  }, [state, targetWidth, targetHeight, menuMounted, isDraggingHandle, panelBounds, setInteractive]);

  const handleZoneTop = Math.round(safeCenterY - 41);
  const peekTop = Math.max(12, Math.min(canvasHeight - 168, safeCenterY - 64));

  return (
    <div
      className="sp-viewport"
      data-sp-state={state}
      data-target-width={targetWidth}
      data-target-height={targetHeight}
      style={{ display: state === "hidden" ? "none" : "block" }}
    >
      <svg
        className="sp-svg-layer"
        width={SIDEPANEL_CANVAS_WIDTH}
        height={canvasHeight}
        viewBox={`0 0 ${SIDEPANEL_CANVAS_WIDTH} ${canvasHeight}`}
        aria-hidden="true"
      >
        <path ref={pathRef} className="sp-svg-path" />
      </svg>

      {state !== "open" && (
        <div
          className={`sp-handle-zone ${isDraggingHandle ? "is-dragging" : ""}`}
          role="button"
          tabIndex={0}
          aria-label={`Open MONDAY Side Panel (${shortcutLabel})`}
          data-dots-active={dotsActive ? "true" : "false"}
          data-reduced={reducedMotion ? "true" : "false"}
          style={{ top: handleZoneTop }}
          onMouseEnter={() => {
            setInteractive(true);
            onHandleHover(true);
          }}
          onMouseLeave={() => onHandleHover(false)}
          onMouseDown={(e) => {
            if (e.button === 0) onStartDrag(e.clientY);
          }}
          onClick={() => {
            if (!isDraggingHandle) onHandleClick();
          }}
        >
          {[0, 1, 2, 3, 4].map((dot) => (
            <span
              key={dot}
              className="sp-handle-dot"
              style={{ "--dot-delay": `${dot * 35}ms` } as React.CSSProperties}
            />
          ))}
        </div>
      )}

      {menuMounted && (
        <div
          ref={peekMenuRef}
          className={`sp-peek-menu ${menuVisible ? "is-visible" : ""}`}
          role="dialog"
          aria-label="Side handle quick options"
          data-reduced={reducedMotion ? "true" : "false"}
          style={{ top: peekTop }}
          onMouseEnter={() => {
            setInteractive(true);
            onMenuHover(true);
          }}
          onMouseLeave={() => onMenuHover(false)}
        >
          <div className="sp-peek-row">
            <span>Open history</span>
            <span style={{ display: "inline-flex", alignItems: "center", gap: 3 }}>
              {formatShortcutChips(shortcutLabel).map((chip, i) => (
                <KeyChip key={`${i}:${chip}`} label={prettyChip(chip)} />
              ))}
            </span>
          </div>
          <div className="sp-peek-row">
            <span>Drag handle vertically to move</span>
          </div>
          <div style={{ borderTop: "1px solid var(--notch-border)", paddingTop: 7, display: "flex", flexDirection: "column", gap: 6 }}>
            <div style={{ fontSize: 11, color: "var(--notch-text-muted)" }}>Hide sidebar for</div>
            <div className="sp-peek-chip-row">
              <button type="button" className="sp-mini-pill" onClick={() => onHideFor("10m")}>10m</button>
              <button type="button" className="sp-mini-pill" onClick={() => onHideFor("1h")}>1h</button>
              <button type="button" className="sp-mini-pill" onClick={() => onHideFor("forever")}>Forever</button>
            </div>
          </div>
        </div>
      )}

      <div
        ref={clipRef}
        className="sp-clip-layer"
        style={{
          width: SIDEPANEL_CANVAS_WIDTH,
          height: canvasHeight,
          pointerEvents: state === "open" ? "auto" : "none",
        }}
      >
        <div
          ref={contentWrapRef}
          className="sp-panel-content"
          style={{
            left: 0,
            top: Math.round(panelBounds(SIDEPANEL_OPEN_WIDTH, clampedOpenH).yT),
            width: SIDEPANEL_OPEN_WIDTH,
            height: clampedOpenH,
            pointerEvents: state === "open" ? "auto" : "none",
            ...contentStyle,
          }}
        >
          {state === "open" ? children : null}
        </div>
      </div>
    </div>
  );
};
