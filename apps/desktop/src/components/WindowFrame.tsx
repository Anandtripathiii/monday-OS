import type { PointerEventHandler } from "react";
import { Minus, Square, X } from "lucide-react";
import { getRendererBridge } from "../services/ipc";

export function WindowFrame({ onDrag }: { onDrag: PointerEventHandler<HTMLDivElement> }) {
  const desktop = getRendererBridge();
  return (
    <div className="app-titlebar" onPointerDown={onDrag}>
      <div className="window-actions">
        <button className="win-ctrl-btn" title="Minimize" aria-label="Minimize" onClick={() => desktop?.minimizeMainWindow?.()}>
          <Minus size={16} />
        </button>
        <button className="win-ctrl-btn" title="Maximize / Restore" aria-label="Maximize or restore"
          onClick={() => desktop?.toggleMaximizeMainWindow?.()}>
          <Square size={13} />
        </button>
        <button className="win-ctrl-btn close" title="Close" aria-label="Close" onClick={() => desktop?.closeMainWindow?.()}>
          <X size={16} />
        </button>
      </div>
    </div>
  );
}
