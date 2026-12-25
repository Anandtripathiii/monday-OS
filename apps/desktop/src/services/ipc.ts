interface RendererBridge {
  backendPort?: number;
  isHeadlessTest?: boolean;
  setNotchInteractive?: (inside: boolean) => Promise<void>;
  setNotchFocusable?: (focusable: boolean) => Promise<void>;
  setNotchHidden?: (hidden: boolean) => Promise<void>;
  setNotchBumpState?: (isBump: boolean) => Promise<void>;
  onNotchHotzone?: (cb: (inside: boolean, forceLeaveDom?: boolean) => void) => () => void;
  updateNotchContext?: (ctx: { fullscreen?: boolean; monitor?: { x: number; y: number; width: number; height: number } | null }) => Promise<void>;
  toggleNotch?: () => Promise<void>;
  onShortcutAction?: (cb: (payload: { action: string; [key: string]: unknown }) => void) => () => void;
  managedConnection?: (id: string, action: "link" | "status") => Promise<{ status?: string; message?: string }>;
  checkCodingCliAuth?: (id: "codex" | "claude_code") => Promise<"signed_in" | "unconfirmed" | "missing" | "unavailable">;
  checkCodingCli?: (id: "codex" | "claude_code") => Promise<"found" | "missing" | "unavailable">;
  getSidePanelExpanded?: () => Promise<boolean>;
  onSidePanelExpanded?: (callback: (expanded: boolean) => void) => () => void;
  saveFeedback?: (details: { kind: string; message: string }) => Promise<{ name: string }>;
  minimizeMainWindow?: () => Promise<void>;
  toggleMaximizeMainWindow?: () => Promise<boolean>;
  closeMainWindow?: () => Promise<void>;
  logRendererError?: (details: { area: string; message: string; stack: string }) => Promise<void>;
}

export function getRendererBridge(): RendererBridge | undefined {
  return (window as Window & { mondayDesktop?: RendererBridge }).mondayDesktop;
}

export function logRendererError(area: string, message: string, stack = "") {
  console.error(`[${area}]`, message);
  void getRendererBridge()?.logRendererError?.({ area, message, stack }).catch(() => {});
}
