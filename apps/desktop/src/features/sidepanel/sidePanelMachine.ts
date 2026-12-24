export type SidePanelState = "hidden" | "handle" | "peek" | "open";

export const SIDEPANEL_CANVAS_WIDTH = 340;
export const SIDEPANEL_HANDLE_WIDTH = 10;
export const SIDEPANEL_HANDLE_HEIGHT = 72;
export const SIDEPANEL_PEEK_WIDTH = 16;
export const SIDEPANEL_PEEK_HEIGHT = 82;
export const SIDEPANEL_OPEN_WIDTH = 290;
export const SIDEPANEL_MAX_RADIUS = 28;
export const SIDEPANEL_EAR_MAX = 10;
export const SIDEPANEL_EDGE_MARGIN = 10;
export const SIDEPANEL_HOVER_DWELL_MS = 250;
export const SIDEPANEL_PEEK_LEAVE_MS = 400;
export const SIDEPANEL_OPEN_LEAVE_MS = 700;

export function buildSidePanelPath(
  w: number,
  h: number,
  centerY: number,
  canvasH: number,
): string {
  const safeW = Math.max(4, w);
  const safeCanvasH = Math.max(SIDEPANEL_HANDLE_HEIGHT + 24, canvasH);
  const maxH = Math.max(SIDEPANEL_HANDLE_HEIGHT, safeCanvasH - SIDEPANEL_EDGE_MARGIN * 2);
  const safeH = Math.max(16, Math.min(maxH, h));

  const ear = Math.max(2, Math.min(SIDEPANEL_EAR_MAX, safeW * 0.28, safeH * 0.14));
  const r = Math.min(SIDEPANEL_MAX_RADIUS, safeW * 0.48, safeH * 0.36);

  const minTop = SIDEPANEL_EDGE_MARGIN + ear;
  const maxTop = Math.max(minTop, safeCanvasH - SIDEPANEL_EDGE_MARGIN - ear - safeH);
  const yT = Math.max(minTop, Math.min(maxTop, centerY - safeH / 2));
  const yB = yT + safeH;

  return [
    `M 0 ${(yT - ear).toFixed(2)}`,
    `C 0 ${(yT - ear * 0.45).toFixed(2)} ${(ear * 0.45).toFixed(2)} ${yT.toFixed(2)} ${ear.toFixed(2)} ${yT.toFixed(2)}`,
    `L ${(safeW - r).toFixed(2)} ${yT.toFixed(2)}`,
    `C ${(safeW - r * 0.45).toFixed(2)} ${yT.toFixed(2)} ${safeW.toFixed(2)} ${(yT + r * 0.45).toFixed(2)} ${safeW.toFixed(2)} ${(yT + r).toFixed(2)}`,
    `L ${safeW.toFixed(2)} ${(yB - r).toFixed(2)}`,
    `C ${safeW.toFixed(2)} ${(yB - r * 0.45).toFixed(2)} ${(safeW - r * 0.45).toFixed(2)} ${yB.toFixed(2)} ${(safeW - r).toFixed(2)} ${yB.toFixed(2)}`,
    `L ${ear.toFixed(2)} ${yB.toFixed(2)}`,
    `C ${(ear * 0.45).toFixed(2)} ${yB.toFixed(2)} 0 ${(yB + ear * 0.45).toFixed(2)} 0 ${(yB + ear).toFixed(2)}`,
    "Z",
  ].join(" ");
}

export function clampHandleCenterY(centerY: number, canvasH: number): number {
  const half = SIDEPANEL_HANDLE_HEIGHT / 2;
  const minY = SIDEPANEL_EDGE_MARGIN + half;
  const maxY = Math.max(minY, canvasH - SIDEPANEL_EDGE_MARGIN - half);
  return Math.max(minY, Math.min(maxY, Math.round(centerY)));
}

export interface SessionGroup<T> {
  key: string;
  label: string;
  items: T[];
}

export function formatSessionTimestamp(iso: string, nowDate: Date = new Date()): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "Recent";
  const startOfToday = new Date(nowDate.getFullYear(), nowDate.getMonth(), nowDate.getDate()).getTime();
  const startOfItemDay = new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const diffDays = Math.round((startOfToday - startOfItemDay) / 86400000);
  const timeStr = d.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit", hour12: true });
  if (diffDays === 0) return `Today, ${timeStr}`;
  if (diffDays === 1) return `Yesterday, ${timeStr}`;
  const dayStr = d.toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" });
  return `${dayStr}, ${timeStr}`;
}

export function groupConversationsBySession<T extends { id: string; updated_at?: string; created_at?: string }>(
  conversations: T[],
  gapMs: number = 3 * 60 * 60 * 1000,
): Array<SessionGroup<T>> {
  const sorted = [...conversations].sort((a, b) => {
    const ta = new Date(a.updated_at || a.created_at || 0).getTime();
    const tb = new Date(b.updated_at || b.created_at || 0).getTime();
    return tb - ta;
  });
  const now = new Date();
  const groups: Array<SessionGroup<T> & { _anchorTs: number }> = [];
  for (const item of sorted) {
    const iso = String(item.updated_at || item.created_at || "");
    const ts = new Date(iso).getTime() || 0;
    const last = groups[groups.length - 1];
    if (!last || Math.abs(last._anchorTs - ts) >= gapMs) {
      groups.push({
        key: `${item.id}_${ts}`,
        label: formatSessionTimestamp(iso, now),
        items: [item],
        _anchorTs: ts,
      });
    } else {
      last.items.push(item);
      last._anchorTs = ts;
    }
  }
  return groups.map(({ _anchorTs: _ignore, ...rest }) => rest);
}
