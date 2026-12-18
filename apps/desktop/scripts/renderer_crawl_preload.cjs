function installRendererMock() {
  if (new URLSearchParams(location.search).has("reducedMotionFixture")) {
    const match = window.matchMedia.bind(window);
    window.matchMedia = (query) => query === "(prefers-reduced-motion: reduce)"
      ? { matches: true, addEventListener() {}, removeEventListener() {} }
      : match(query);
  }
  const emptyLists = new Set([
    "/tasks", "/permissions", "/permissions/requests", "/notes", "/reminders",
    "/devices", "/tools", "/audit", "/memory",
  ]);
  window.fetch = async (input, options) => {
    const url = new URL(input);
    const endpoint = url.pathname.replace(/^\/api\/v1/, "");
    const method = options?.method || "GET";
    let payload;
    if (endpoint === "/settings") {
      const settings = {
        onboarding_completed: 1, wake_enabled: 0, mic_muted: 1,
        dictation_cleanup_level: "light",
        ...JSON.parse(localStorage.getItem("mock-settings") || "{}"),
      };
      if (method === "PATCH") {
        Object.assign(settings, JSON.parse(options.body));
        localStorage.setItem("mock-settings", JSON.stringify(settings));
      }
      payload = settings;
    } else if (endpoint === "/calendar/google/connect" && method === "POST") {
      payload = { started: false, reason: "Fixture: Google account unavailable" };
    } else if (endpoint === "/voice/command" && method === "POST") {
      payload = { preview: {
        id: "fixture-preview", summary: "Fixture: review the command", raw_command: "fixture command",
      } };
    } else if (endpoint === "/agent/previews/fixture-preview/resolve" && method === "POST") {
      sessionStorage.setItem("fixture-preview-action", JSON.parse(options.body).action);
      payload = { status: "cancelled" };
    } else if (endpoint === "/state") {
      payload = { voice: { voice_state: "idle", mic_muted: true } };
    } else if (endpoint === "/files/workspace") {
      payload = { files: [], workspace_root: "" };
    } else if (emptyLists.has(endpoint) || endpoint === "/permissions/requests/pending") {
      payload = [];
    } else {
      return new Response("{}", { status: 501 });
    }
    return new Response(JSON.stringify(payload), {
      headers: { "Content-Type": "application/json" },
    });
  };
}

installRendererMock();