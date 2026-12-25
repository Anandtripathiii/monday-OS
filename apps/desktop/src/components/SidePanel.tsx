import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Lock, LockOpen, MoreHorizontal, Plus, Search, X } from "lucide-react";
import { mondayApi } from "../services/api";
import { KeyChip } from "../features/notch/KeyChip";
import { formatShortcutChips } from "../features/notch/notchMachine";
import {
  clampHandleCenterY,
  groupConversationsBySession,
  SIDEPANEL_HOVER_DWELL_MS,
  SIDEPANEL_OPEN_LEAVE_MS,
  SIDEPANEL_PEEK_LEAVE_MS,
  type SidePanelState,
} from "../features/sidepanel/sidePanelMachine";
import { SidePanelShell } from "../features/sidepanel/SidePanelShell";

interface Props {
  activeConversationId: string | null;
  onSelectConversation: (convId: string) => void;
  reducedMotion?: boolean;
  shortcutLabel?: string;
}

const MiniStaticOrb: React.FC<{ active?: boolean }> = ({ active = false }) => (
  <svg width="16" height="16" viewBox="0 0 18 18" aria-hidden="true" style={{ flexShrink: 0 }}>
    <circle
      cx="9"
      cy="9"
      r="7"
      fill="none"
      stroke={active ? "var(--accent)" : "var(--notch-ring-idle)"}
      strokeWidth="1.5"
    />
    <circle
      cx="9"
      cy="9"
      r="3.2"
      fill={active ? "var(--accent)" : "var(--notch-ring-sub)"}
    />
  </svg>
);

export const SidePanel: React.FC<Props> = ({
  activeConversationId,
  onSelectConversation,
  reducedMotion = false,
  shortcutLabel: propShortcut,
}) => {
  const desktop = (window as any).mondayDesktop;

  const [panelState, setPanelState] = useState<SidePanelState>("handle");
  const [locked, setLocked] = useState(false);
  const [shortcutLabel, setShortcutLabel] = useState(propShortcut || "Alt+`");
  const [canvasHeight, setCanvasHeight] = useState(800);
  const [monitorKey, setMonitorKey] = useState("primary");
  const [positionsMap, setPositionsMap] = useState<Record<string, number>>({});
  const [handleCenterY, setHandleCenterY] = useState(400);

  const [hideMode, setHideMode] = useState<"show" | "hidden">("show");
  const [hiddenUntil, setHiddenUntil] = useState("");
  const [openedWhileHidden, setOpenedWhileHidden] = useState(false);
  const [tipsDismissed, setTipsDismissed] = useState(false);

  const [conversations, setConversations] = useState<any[]>([]);
  const [search, setSearch] = useState("");
  const [selectedIdx, setSelectedIdx] = useState(0);
  const [menuConvId, setMenuConvId] = useState<string | null>(null);
  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameDraft, setRenameDraft] = useState("");
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [lockEscHint, setLockEscHint] = useState(false);

  const [isDragging, setIsDragging] = useState(false);
  const [dotsActive, setDotsActive] = useState(false);
  const [menuMounted, setMenuMounted] = useState(false);
  const [menuVisible, setMenuVisible] = useState(false);

  const searchRef = useRef<HTMLInputElement | null>(null);
  const renameInputRef = useRef<HTMLInputElement | null>(null);
  const dwellTimerRef = useRef<number | null>(null);
  const menuDelayTimerRef = useRef<number | null>(null);
  const peekLeaveTimerRef = useRef<number | null>(null);
  const menuExitTimerRef = useRef<number | null>(null);
  const openLeaveTimerRef = useRef<number | null>(null);
  const lockEscTimerRef = useRef<number | null>(null);
  const dragStateRef = useRef<{ startY: number; origCenterY: number; moved: boolean } | null>(null);
  const justDraggedRef = useRef(false);
  const hoverStateRef = useRef({ handle: false, menu: false, panel: false });
  const altCyclingRef = useRef(false);

  const clearTimers = useCallback(() => {
    if (dwellTimerRef.current) { window.clearTimeout(dwellTimerRef.current); dwellTimerRef.current = null; }
    if (menuDelayTimerRef.current) { window.clearTimeout(menuDelayTimerRef.current); menuDelayTimerRef.current = null; }
    if (peekLeaveTimerRef.current) { window.clearTimeout(peekLeaveTimerRef.current); peekLeaveTimerRef.current = null; }
    if (menuExitTimerRef.current) { window.clearTimeout(menuExitTimerRef.current); menuExitTimerRef.current = null; }
    if (openLeaveTimerRef.current) { window.clearTimeout(openLeaveTimerRef.current); openLeaveTimerRef.current = null; }
  }, []);

  const isCurrentlySnoozed = useMemo(() => {
    if (hideMode === "hidden") return true;
    if (!hiddenUntil) return false;
    const ts = Date.parse(hiddenUntil);
    return Number.isFinite(ts) && ts > Date.now();
  }, [hideMode, hiddenUntil]);

  const loadConversations = useCallback(async () => {
    try {
      const list = await mondayApi.listConversations();
      setConversations(Array.isArray(list) ? list : []);
    } catch {
      // Keep prior conversations on transient load hiccup
    }
  }, []);

  const syncSettings = useCallback(async (prefs?: any) => {
    try {
      const p = prefs || await mondayApi.getSettings();
      if (!p) return;
      if (p.shortcut_sidepanel) setShortcutLabel(String(p.shortcut_sidepanel));
      setTipsDismissed(Boolean(p.side_panel_tips_dismissed));
      setLocked(Boolean(p.side_panel_locked));
      const vis = String(p.side_panel_visibility || "show").toLowerCase() === "hidden" ? "hidden" : "show";
      setHideMode(vis);
      setHiddenUntil(String(p.side_panel_hidden_until || ""));
      try {
        const parsed = JSON.parse(String(p.side_panel_positions_json || "{}"));
        if (parsed && typeof parsed === "object") {
          setPositionsMap(parsed);
        }
      } catch {
        setPositionsMap({});
      }
      desktop?.notifySidePanelHideSchedule?.({
        visibility: vis,
        hiddenUntil: String(p.side_panel_hidden_until || ""),
        shortcut: String(p.shortcut_sidepanel || "Alt+`"),
      });
    } catch {
      // ignore offline boot
    }
  }, [desktop]);

  useEffect(() => {
    syncSettings();
    loadConversations();
    desktop?.getSidePanelMonitorInfo?.().then((info: any) => {
      if (info?.height) setCanvasHeight(Number(info.height));
      if (info?.monitorKey) setMonitorKey(String(info.monitorKey));
    }).catch(() => {});
    const offMon = desktop?.onSidePanelMonitorChanged?.((info: any) => {
      if (info?.height) setCanvasHeight(Number(info.height));
      if (info?.monitorKey) setMonitorKey(String(info.monitorKey));
    });
    return () => { offMon?.(); };
  }, [desktop, loadConversations, syncSettings]);

  // Apply stored per-monitor handle Y or vertically center
  useEffect(() => {
    const savedY = positionsMap[monitorKey];
    const desired = typeof savedY === "number" && Number.isFinite(savedY)
      ? savedY
      : Math.round(canvasHeight / 2);
    setHandleCenterY(clampHandleCenterY(desired, canvasHeight));
  }, [positionsMap, monitorKey, canvasHeight]);

  // Keep panel hidden vs resting handle synchronized when closed + single one-shot wake timer for 10m/1h snooze
  useEffect(() => {
    if (panelState !== "open") {
      if (isCurrentlySnoozed && panelState !== "hidden") {
        setPanelState("hidden");
        setDotsActive(false);
        setMenuVisible(false);
        setMenuMounted(false);
      } else if (!isCurrentlySnoozed && panelState === "hidden") {
        setPanelState("handle");
      }
    }
    if (!hiddenUntil || hideMode === "hidden") return;
    const msLeft = Date.parse(hiddenUntil) - Date.now();
    if (!Number.isFinite(msLeft) || msLeft <= 0) {
      setHiddenUntil("");
      return;
    }
    const t = window.setTimeout(() => {
      setHiddenUntil("");
      setOpenedWhileHidden(false);
      if (panelState === "hidden") setPanelState("handle");
    }, msLeft + 50);
    return () => window.clearTimeout(t);
  }, [isCurrentlySnoozed, panelState, hiddenUntil, hideMode]);

  const openPanel = useCallback(async (opts?: { focusSearch?: boolean; fromAltCycle?: boolean }) => {
    clearTimers();
    setDotsActive(false);
    setMenuVisible(false);
    setMenuMounted(false);
    setLockEscHint(false);
    setOpenedWhileHidden(isCurrentlySnoozed);
    altCyclingRef.current = Boolean(opts?.fromAltCycle);
    setPanelState("open");
    await loadConversations();
    if (!opts?.fromAltCycle && opts?.focusSearch !== false) {
      await desktop?.setSidePanelFocusable?.(true, false);
      window.setTimeout(() => searchRef.current?.focus(), 60);
    }
  }, [clearTimers, desktop, isCurrentlySnoozed, loadConversations]);

  const closePanel = useCallback(async (opts?: { restoreExternalFocus?: boolean }) => {
    clearTimers();
    setMenuConvId(null);
    setRenamingId(null);
    setConfirmDeleteId(null);
    setLockEscHint(false);
    altCyclingRef.current = false;
    setPanelState(isCurrentlySnoozed ? "hidden" : "handle");
    await desktop?.setSidePanelFocusable?.(false, opts?.restoreExternalFocus !== false);
  }, [clearTimers, desktop, isCurrentlySnoozed]);

  // Sync IPC from Electron main & onboarding practice
  useEffect(() => {
    const offExp = desktop?.onSidePanelExpanded?.((exp: boolean) => {
      if (exp) void openPanel({ focusSearch: true });
      else void closePanel({ restoreExternalFocus: true });
    });
    return () => { offExp?.(); };
  }, [desktop, openPanel, closePanel]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return conversations;
    return conversations.filter((c) => {
      if (String(c.title || "").toLowerCase().includes(q)) return true;
      return (c.messages || []).some((m: any) => String(m.content || "").toLowerCase().includes(q));
    });
  }, [conversations, search]);

  const grouped = useMemo(() => groupConversationsBySession(filtered), [filtered]);
  const flatOrdered = useMemo(() => grouped.flatMap((g) => g.items), [grouped]);

  useEffect(() => {
    if (flatOrdered.length === 0) {
      setSelectedIdx(0);
    } else if (selectedIdx >= flatOrdered.length) {
      setSelectedIdx(flatOrdered.length - 1);
    }
  }, [flatOrdered.length, selectedIdx]);

  const activateConversation = useCallback(async (conv: any) => {
    if (!conv?.id) return;
    onSelectConversation(conv.id);
    try {
      await mondayApi.openConversationInWorkspace(conv.id);
      await desktop?.openConversationInWorkspace?.(conv.id);
    } catch {
      // Fallback already calls onSelectConversation
    }
    if (!locked || altCyclingRef.current) {
      await closePanel({ restoreExternalFocus: false });
    }
  }, [onSelectConversation, desktop, locked, closePanel]);

  // Listen for native global Alt+` / Alt+Shift+` / Alt release / Escape cancel + live updates
  useEffect(() => {
    const handleShortcut = (payload: any) => {
      const action = String(payload?.action || "");
      if (action === "side_panel_cycle_next" || action === "side_panel_cycle_prev") {
        const backward = action === "side_panel_cycle_prev";
        if (panelState !== "open") {
          setSelectedIdx(0);
          void openPanel({ focusSearch: false, fromAltCycle: Boolean(payload?.altHeld !== false) });
        } else {
          altCyclingRef.current = true;
          setSelectedIdx((prev) => {
            const len = Math.max(1, flatOrdered.length);
            return backward ? (prev - 1 + len) % len : (prev + 1) % len;
          });
        }
      } else if (action === "side_panel_alt_released") {
        if (panelState === "open" && altCyclingRef.current) {
          altCyclingRef.current = false;
          const picked = flatOrdered[selectedIdx];
          if (picked) void activateConversation(picked);
          else void closePanel({ restoreExternalFocus: true });
        }
      } else if (action === "side_panel_cancel_alt") {
        if (panelState === "open") {
          void closePanel({ restoreExternalFocus: true });
        }
      } else if (action === "side_panel_toggle") {
        if (panelState === "open") void closePanel({ restoreExternalFocus: true });
        else void openPanel({ focusSearch: true });
      } else if (action === "side_panel_blur_check") {
        if (panelState === "open" && !locked && !menuConvId && !renamingId && !confirmDeleteId) {
          void closePanel({ restoreExternalFocus: false });
        }
      }
    };
    const offSc = desktop?.onShortcutAction?.(handleShortcut);
    const onWin = (ev: Event) => handleShortcut((ev as CustomEvent).detail);
    window.addEventListener("monday:sidepanel-hotkey", onWin);

    const onSettingsUpd = (ev: Event) => {
      const detail = (ev as CustomEvent).detail;
      if (detail) void syncSettings(detail);
    };
    const onConvUpd = () => { void loadConversations(); };
    window.addEventListener("monday:settings-updated", onSettingsUpd);
    window.addEventListener("monday:conversations-updated", onConvUpd);
    return () => {
      offSc?.();
      window.removeEventListener("monday:sidepanel-hotkey", onWin);
      window.removeEventListener("monday:settings-updated", onSettingsUpd);
      window.removeEventListener("monday:conversations-updated", onConvUpd);
    };
  }, [desktop, panelState, flatOrdered, selectedIdx, openPanel, closePanel, activateConversation, syncSettings, loadConversations]);

  // Drag handle vertically with zero jitter + whole-pixel save per monitor
  const startDrag = useCallback((clientY: number) => {
    clearTimers();
    setDotsActive(false);
    setMenuVisible(false);
    setMenuMounted(false);
    setPanelState("handle");
    dragStateRef.current = { startY: clientY, origCenterY: handleCenterY, moved: false };
    setIsDragging(true);
  }, [clearTimers, handleCenterY]);

  useEffect(() => {
    if (!isDragging) return;
    const onMove = (e: MouseEvent) => {
      const st = dragStateRef.current;
      if (!st) return;
      const dy = e.clientY - st.startY;
      if (Math.abs(dy) >= 4) st.moved = true;
      setHandleCenterY(clampHandleCenterY(st.origCenterY + dy, canvasHeight));
    };
    const onUp = (e: MouseEvent) => {
      const st = dragStateRef.current;
      dragStateRef.current = null;
      setIsDragging(false);
      if (!st) return;
      if (st.moved) {
        justDraggedRef.current = true;
        window.setTimeout(() => { justDraggedRef.current = false; }, 90);
        const snappedY = clampHandleCenterY(st.origCenterY + (e.clientY - st.startY), canvasHeight);
        setHandleCenterY(snappedY);
        const nextMap = { ...positionsMap, [monitorKey]: snappedY };
        setPositionsMap(nextMap);
        void mondayApi.patchSettings({ side_panel_positions_json: JSON.stringify(nextMap) }).catch(() => {});
      }
    };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
    return () => {
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
    };
  }, [isDragging, canvasHeight, positionsMap, monitorKey]);

  // Ordered hover peek (250ms dwell -> dots 160ms w/ 35ms stagger -> +120ms menu 180ms)
  // Ordered exit (400ms wait -> menu out 140ms -> dots out 220ms & peek close)
  const cancelPeekExit = useCallback(() => {
    if (peekLeaveTimerRef.current) { window.clearTimeout(peekLeaveTimerRef.current); peekLeaveTimerRef.current = null; }
    if (menuExitTimerRef.current) { window.clearTimeout(menuExitTimerRef.current); menuExitTimerRef.current = null; }
  }, []);

  const triggerPeekEnter = useCallback(() => {
    cancelPeekExit();
    setPanelState("peek");
    setDotsActive(true);
    if (!menuDelayTimerRef.current && !menuVisible) {
      menuDelayTimerRef.current = window.setTimeout(() => {
        menuDelayTimerRef.current = null;
        if (hoverStateRef.current.handle || hoverStateRef.current.menu) {
          setMenuMounted(true);
          window.requestAnimationFrame(() => {
            window.requestAnimationFrame(() => {
              setMenuVisible(true);
            });
          });
        }
      }, reducedMotion ? 0 : 120);
    }
  }, [cancelPeekExit, menuVisible, reducedMotion]);

  const schedulePeekExit = useCallback(() => {
    cancelPeekExit();
    peekLeaveTimerRef.current = window.setTimeout(() => {
      peekLeaveTimerRef.current = null;
      if (hoverStateRef.current.handle || hoverStateRef.current.menu) return;
      // Step 1: fade & slide menu out first in 140ms
      setMenuVisible(false);
      menuExitTimerRef.current = window.setTimeout(() => {
        menuExitTimerRef.current = null;
        if (hoverStateRef.current.handle || hoverStateRef.current.menu) return;
        setMenuMounted(false);
        // Step 2: dim dots in 220ms & close peek smoothly
        setDotsActive(false);
        setPanelState(isCurrentlySnoozed ? "hidden" : "handle");
      }, reducedMotion ? 60 : 140);
    }, SIDEPANEL_PEEK_LEAVE_MS);
  }, [cancelPeekExit, isCurrentlySnoozed, reducedMotion]);

  const handleHandleHover = useCallback((inside: boolean) => {
    hoverStateRef.current.handle = inside;
    if (panelState === "open" || isDragging) return;
    if (inside) {
      cancelPeekExit();
      if (panelState === "peek") {
        setDotsActive(true);
        if (menuMounted) setMenuVisible(true);
        return;
      }
      if (!dwellTimerRef.current && panelState === "handle") {
        dwellTimerRef.current = window.setTimeout(() => {
          dwellTimerRef.current = null;
          if (hoverStateRef.current.handle) {
            triggerPeekEnter();
          }
        }, SIDEPANEL_HOVER_DWELL_MS);
      }
    } else {
      if (dwellTimerRef.current) { window.clearTimeout(dwellTimerRef.current); dwellTimerRef.current = null; }
      if (menuDelayTimerRef.current && !hoverStateRef.current.menu) {
        window.clearTimeout(menuDelayTimerRef.current);
        menuDelayTimerRef.current = null;
      }
      if (panelState === "peek") {
        schedulePeekExit();
      }
    }
  }, [panelState, isDragging, cancelPeekExit, menuMounted, triggerPeekEnter, schedulePeekExit]);

  const handleMenuHover = useCallback((inside: boolean) => {
    hoverStateRef.current.menu = inside;
    if (inside) {
      cancelPeekExit();
      setMenuMounted(true);
      setMenuVisible(true);
      setDotsActive(true);
    } else {
      schedulePeekExit();
    }
  }, [cancelPeekExit, schedulePeekExit]);

  const handleOpenPanelPointer = useCallback((inside: boolean) => {
    hoverStateRef.current.panel = inside;
    if (panelState !== "open") return;
    if (inside) {
      if (openLeaveTimerRef.current) { window.clearTimeout(openLeaveTimerRef.current); openLeaveTimerRef.current = null; }
      return;
    }
    const busySubUi = Boolean(menuConvId || renamingId || confirmDeleteId || search.trim() || locked);
    if (busySubUi) return;
    if (openLeaveTimerRef.current) window.clearTimeout(openLeaveTimerRef.current);
    openLeaveTimerRef.current = window.setTimeout(() => {
      if (!hoverStateRef.current.panel && !locked) {
        void closePanel({ restoreExternalFocus: true });
      }
    }, SIDEPANEL_OPEN_LEAVE_MS);
  }, [panelState, menuConvId, renamingId, confirmDeleteId, search, locked, closePanel]);

  const handleHideFor = useCallback(async (choice: "10m" | "1h" | "forever") => {
    clearTimers();
    setDotsActive(false);
    setMenuVisible(false);
    setMenuMounted(false);
    setPanelState("hidden");
    const now = Date.now();
    if (choice === "forever") {
      setHideMode("hidden");
      setHiddenUntil("");
      await mondayApi.patchSettings({ side_panel_visibility: "hidden", side_panel_hidden_until: "" }).catch(() => {});
      desktop?.notifySidePanelHideSchedule?.({ visibility: "hidden", hiddenUntil: "", shortcut: shortcutLabel });
      return;
    }
    const deltaMs = choice === "1h" ? 3600_000 : 600_000;
    const untilIso = new Date(now + deltaMs).toISOString();
    setHideMode("show");
    setHiddenUntil(untilIso);
    await mondayApi.patchSettings({ side_panel_visibility: "show", side_panel_hidden_until: untilIso }).catch(() => {});
    desktop?.notifySidePanelHideSchedule?.({ visibility: "show", hiddenUntil: untilIso, shortcut: shortcutLabel });
  }, [desktop, shortcutLabel]);

  const handleShowAgain = useCallback(async () => {
    setHideMode("show");
    setHiddenUntil("");
    setOpenedWhileHidden(false);
    await mondayApi.patchSettings({ side_panel_visibility: "show", side_panel_hidden_until: "" }).catch(() => {});
    desktop?.notifySidePanelHideSchedule?.({ visibility: "show", hiddenUntil: "", shortcut: shortcutLabel });
  }, [desktop, shortcutLabel]);

  // Keyboard navigation when panel is open
  const onPanelKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Escape") {
      e.preventDefault();
      if (renamingId) { setRenamingId(null); return; }
      if (confirmDeleteId) { setConfirmDeleteId(null); return; }
      if (menuConvId) { setMenuConvId(null); return; }
      if (locked && !lockEscHint) {
        setLockEscHint(true);
        if (lockEscTimerRef.current) window.clearTimeout(lockEscTimerRef.current);
        lockEscTimerRef.current = window.setTimeout(() => setLockEscHint(false), 1800);
        return;
      }
      void closePanel({ restoreExternalFocus: true });
      return;
    }
    if (renamingId) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setSelectedIdx((i) => Math.min(Math.max(0, flatOrdered.length - 1), i + 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setSelectedIdx((i) => Math.max(0, i - 1));
    } else if (e.key === "Enter" && flatOrdered[selectedIdx]) {
      e.preventDefault();
      void activateConversation(flatOrdered[selectedIdx]);
    } else if (e.key === "Delete" && flatOrdered[selectedIdx] && document.activeElement !== searchRef.current) {
      e.preventDefault();
      setConfirmDeleteId(flatOrdered[selectedIdx].id);
    }
  };

  const commitRename = async (cid: string) => {
    const clean = renameDraft.trim();
    setRenamingId(null);
    if (!clean) return;
    try {
      await mondayApi.renameConversation(cid, clean);
      await loadConversations();
    } catch {
      // ignore error
    }
  };

  const confirmDelete = async (cid: string) => {
    setConfirmDeleteId(null);
    try {
      await mondayApi.deleteConversation(cid);
      await loadConversations();
    } catch {
      // ignore
    }
  };

  const estimatedRowsH = Math.min(480, 148 + flatOrdered.length * 38 + grouped.length * 22 + (!tipsDismissed ? 86 : 0));

  return (
    <SidePanelShell
      state={panelState}
      canvasHeight={canvasHeight}
      handleCenterY={handleCenterY}
      openHeight={Math.max(300, estimatedRowsH)}
      reducedMotion={reducedMotion}
      shortcutLabel={shortcutLabel}
      dotsActive={dotsActive}
      menuMounted={menuMounted}
      menuVisible={menuVisible}
      isDraggingHandle={isDragging}
      onStartDrag={startDrag}
      onHandleHover={handleHandleHover}
      onMenuHover={handleMenuHover}
      onHandleClick={() => {
        if (!justDraggedRef.current) void openPanel({ focusSearch: true });
      }}
      onHideFor={handleHideFor}
      onInteractiveChange={(inside) => { desktop?.setSidePanelInteractive?.(inside); }}
    >
      <div
        style={{ display: "flex", flexDirection: "column", gap: 10, height: "100%", minHeight: 0 }}
        onMouseEnter={() => handleOpenPanelPointer(true)}
        onMouseLeave={() => handleOpenPanelPointer(false)}
        onKeyDown={onPanelKeyDown}
      >
        <div className="sp-top-bar">
          <div className="sp-search-wrap">
            <Search size={13} style={{ color: "var(--notch-text-faint)", flexShrink: 0 }} />
            <input
              ref={searchRef}
              className="sp-search-input"
              aria-label="Search conversations"
              placeholder="Search"
              value={search}
              onChange={(e) => { setSearch(e.target.value); setSelectedIdx(0); }}
            />
            {search && (
              <button
                type="button"
                aria-label="Clear search"
                onClick={() => { setSearch(""); setSelectedIdx(0); searchRef.current?.focus(); }}
                style={{ border: 0, background: "transparent", color: "var(--notch-text-muted)", cursor: "pointer", padding: 0, display: "inline-flex" }}
              >
                <X size={12} />
              </button>
            )}
          </div>
          <button
            type="button"
            className="sp-icon-btn"
            aria-label="New chat"
            title="New chat"
            onClick={async () => {
              const created = await mondayApi.createNewConversation("New Chat");
              await loadConversations();
              await activateConversation(created);
            }}
          >
            <Plus size={14} />
          </button>
          <button
            type="button"
            className={`sp-icon-btn ${locked ? "is-locked" : ""}`}
            aria-label={locked ? "Unlock side panel" : "Lock side panel open"}
            aria-pressed={locked}
            title={locked ? "Locked open (click to unlock)" : "Lock open"}
            onClick={async () => {
              const next = !locked;
              setLocked(next);
              setLockEscHint(false);
              await mondayApi.patchSettings({ side_panel_locked: next }).catch(() => {});
            }}
          >
            {locked ? <Lock size={13} /> : <LockOpen size={13} />}
          </button>
        </div>

        {lockEscHint && (
          <div style={{ fontSize: 11, color: "var(--accent-text)", padding: "2px 6px" }}>
            Panel locked — press Esc again to close
          </div>
        )}

        <div className="sp-list-scroll" role="listbox" aria-label="Conversation history">
          {grouped.map((grp) => (
            <div key={grp.key}>
              <div className="sp-group-label">{grp.label}</div>
              {grp.items.map((c) => {
                const idx = flatOrdered.indexOf(c);
                const isSelected = idx === selectedIdx || c.id === activeConversationId;
                const isRenaming = renamingId === c.id;
                const isConfirmDel = confirmDeleteId === c.id;
                return (
                  <div
                    key={c.id}
                    role="option"
                    aria-selected={isSelected}
                    className={`sp-conv-row ${isSelected ? "is-selected" : ""}`}
                    onMouseEnter={() => setSelectedIdx(idx)}
                    onClick={() => {
                      if (!isRenaming && !isConfirmDel && menuConvId !== c.id) {
                        void activateConversation(c);
                      }
                    }}
                  >
                    <MiniStaticOrb active={c.id === activeConversationId || idx === selectedIdx} />
                    {isRenaming ? (
                      <input
                        ref={renameInputRef}
                        className="sp-search-input"
                        aria-label="Rename conversation"
                        value={renameDraft}
                        onClick={(e) => e.stopPropagation()}
                        onChange={(e) => setRenameDraft(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === "Enter") { e.preventDefault(); void commitRename(c.id); }
                          else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); setRenamingId(null); }
                        }}
                        onBlur={() => void commitRename(c.id)}
                        style={{ background: "var(--notch)", borderRadius: 8, padding: "2px 6px" }}
                      />
                    ) : isConfirmDel ? (
                      <div style={{ flex: 1, display: "flex", alignItems: "center", justifyContent: "space-between", gap: 6 }} onClick={(e) => e.stopPropagation()}>
                        <span style={{ fontSize: 11.5, color: "var(--danger-text)" }}>Delete chat?</span>
                        <div style={{ display: "flex", gap: 4 }}>
                          <button type="button" className="sp-mini-pill" style={{ color: "var(--danger-text)", borderColor: "var(--danger)" }} onClick={() => void confirmDelete(c.id)}>Delete</button>
                          <button type="button" className="sp-mini-pill" onClick={() => setConfirmDeleteId(null)}>Cancel</button>
                        </div>
                      </div>
                    ) : (
                      <>
                        <span className="sp-conv-title">{c.title || "Untitled Chat"}</span>
                        <button
                          type="button"
                          className="sp-row-dots"
                          aria-label={`Options for ${c.title || "chat"}`}
                          onClick={(e) => {
                            e.stopPropagation();
                            setMenuConvId(menuConvId === c.id ? null : c.id);
                          }}
                        >
                          <MoreHorizontal size={14} />
                        </button>
                      </>
                    )}

                    {menuConvId === c.id && (
                      <div className="sp-row-menu" role="menu" onClick={(e) => e.stopPropagation()}>
                        <button type="button" className="sp-menu-item" onClick={() => { setMenuConvId(null); void activateConversation(c); }}>Open</button>
                        <button
                          type="button"
                          className="sp-menu-item"
                          onClick={() => {
                            setMenuConvId(null);
                            setRenamingId(c.id);
                            setRenameDraft(String(c.title || ""));
                            window.setTimeout(() => renameInputRef.current?.focus(), 20);
                          }}
                        >
                          Rename
                        </button>
                        <button
                          type="button"
                          className="sp-menu-item is-danger"
                          onClick={() => {
                            setMenuConvId(null);
                            setConfirmDeleteId(c.id);
                          }}
                        >
                          Delete
                        </button>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          ))}

          {flatOrdered.length === 0 && (
            <div style={{ textAlign: "center", padding: "28px 12px", color: "var(--notch-text-faint)", fontSize: 12, display: "flex", flexDirection: "column", gap: 8, alignItems: "center" }}>
              <span>{search ? "No conversations match your search." : "No saved conversations yet."}</span>
              {!search && (
                <button
                  type="button"
                  className="sp-mini-pill"
                  onClick={async () => {
                    const created = await mondayApi.createNewConversation("New Chat");
                    await loadConversations();
                    await activateConversation(created);
                  }}
                >
                  Start a chat
                </button>
              )}
            </div>
          )}
        </div>

        {openedWhileHidden && (
          <div className="sp-tips-card" style={{ alignItems: "center" }}>
            <span>Side handle is hidden</span>
            <button type="button" className="sp-mini-pill" onClick={() => void handleShowAgain()}>
              Show the handle again
            </button>
          </div>
        )}

        {!tipsDismissed && (
          <div className="sp-tips-card" role="note" aria-label="Keyboard tips">
            <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 4, flexWrap: "wrap" }}>
                Hold <KeyChip label="Alt" /> to switch tabs
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: 4, flexWrap: "wrap" }}>
                {formatShortcutChips(shortcutLabel).map((chip, i) => (
                  <KeyChip key={`n:${i}:${chip}`} label={chip === "alt" ? "Alt" : chip === "shift" ? "Shift" : chip === "ctrl" ? "Ctrl" : chip} />
                ))}{" "}
                next
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: 4, flexWrap: "wrap" }}>
                {formatShortcutChips(`Shift+${shortcutLabel}`).map((chip, i) => (
                  <KeyChip key={`p:${i}:${chip}`} label={chip === "alt" ? "Alt" : chip === "shift" ? "Shift" : chip === "ctrl" ? "Ctrl" : chip} />
                ))}{" "}
                previous
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: 4, flexWrap: "wrap" }}>
                Release <KeyChip label="Alt" /> to open
              </div>
            </div>
            <button
              type="button"
              aria-label="Dismiss tips"
              onClick={async () => {
                setTipsDismissed(true);
                await mondayApi.patchSettings({ side_panel_tips_dismissed: true }).catch(() => {});
              }}
              style={{ border: 0, background: "transparent", color: "var(--notch-text-muted)", cursor: "pointer", padding: 2 }}
            >
              <X size={13} />
            </button>
          </div>
        )}
      </div>
    </SidePanelShell>
  );
};
