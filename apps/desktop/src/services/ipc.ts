interface RendererBridge {
  backendPort?: number;
  logRendererError?: (details: { area: string; message: string; stack: string }) => Promise<void>;
}

export function getRendererBridge(): RendererBridge | undefined {
  return (window as Window & { mondayDesktop?: RendererBridge }).mondayDesktop;
}

export function logRendererError(area: string, message: string, stack = "") {
  console.error(`[${area}]`, message);
  void getRendererBridge()?.logRendererError?.({ area, message, stack }).catch(() => {});
}
