import React, { useEffect, useState } from "react";
import { Check, ExternalLink, RefreshCw, X } from "lucide-react";
import { mondayApi } from "../../services/api";

export interface GoogleSignInStatusPayload {
  state: "missing_setup" | "ready" | "waiting" | "success" | "error";
  code?: string;
  error?: string;
  configured: boolean;
  client_id?: string;
  has_client_secret?: boolean;
  signed_in: boolean;
  profile: {
    sub: string;
    name: string;
    email: string;
    has_avatar: boolean;
    signed_in_at: string;
  } | null;
  logs?: Array<{ ts: string; level: string; message: string }>;
}

/**
 * Official Google 4-color "G" mark per Google Identity branding guidelines.
 * Colors and geometry are preserved verbatim in both light and dark themes.
 */
export const GoogleGLogo: React.FC<{ size?: number }> = ({ size = 18 }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true" style={{ flexShrink: 0, display: "block" }}>
    <path
      fill="var(--gsi-blue)"
      d="M23.745 12.27c0-.7-.06-1.4-.19-2.07H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-9.17Z"
    />
    <path
      fill="var(--gsi-green)"
      d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.88-3.05c-1.08.72-2.45 1.16-4.05 1.16-3.12 0-5.77-2.11-6.72-4.96H1.29v3.14C3.26 21.3 7.31 24 12 24Z"
    />
    <path
      fill="var(--gsi-yellow)"
      d="M5.28 14.24c-.24-.72-.38-1.49-.38-2.24s.14-1.52.38-2.24V6.62H1.29C.47 8.24 0 10.06 0 12s.47 3.76 1.29 5.38l3.99-3.14Z"
    />
    <path
      fill="var(--gsi-red)"
      d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.31 0 3.26 2.7 1.29 6.62l3.99 3.14c.95-2.85 3.6-4.96 6.72-4.96Z"
    />
  </svg>
);

export const GoogleSignInButton: React.FC<{
  onClick: () => void;
  disabled?: boolean;
  themeVariant?: "light" | "dark" | "auto";
  label?: string;
}> = ({ onClick, disabled = false, themeVariant = "auto", label = "Sign in with Google" }) => {
  const [resolvedDark, setResolvedDark] = useState(() =>
    typeof document !== "undefined" ? document.documentElement.getAttribute("data-theme") !== "light" : true
  );

  useEffect(() => {
    if (themeVariant === "light") {
      setResolvedDark(false);
      return;
    }
    if (themeVariant === "dark") {
      setResolvedDark(true);
      return;
    }
    const update = () => {
      setResolvedDark(document.documentElement.getAttribute("data-theme") !== "light");
    };
    update();
    const obs = new MutationObserver(update);
    obs.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    return () => obs.disconnect();
  }, [themeVariant]);

  const bg = resolvedDark ? "var(--gsi-dark-bg)" : "var(--gsi-bg)";
  const fg = resolvedDark ? "var(--gsi-dark-text)" : "var(--gsi-text)";
  const border = resolvedDark ? "var(--gsi-dark-border)" : "var(--gsi-border)";

  return (
    <button
      type="button"
      className="google-signin-btn"
      data-google-theme={resolvedDark ? "dark" : "light"}
      disabled={disabled}
      onClick={onClick}
      style={{
        display: "inline-flex",
        alignItems: "center",
        justifyContent: "center",
        gap: 10,
        height: 40,
        padding: "0 18px 0 14px",
        borderRadius: 20,
        backgroundColor: bg,
        color: fg,
        border: `1px solid ${border}`,
        fontFamily: '"Roboto", "Inter", "Segoe UI Variable Text", system-ui, sans-serif',
        fontSize: 14,
        fontWeight: 500,
        letterSpacing: "0.25px",
        cursor: disabled ? "wait" : "pointer",
        opacity: disabled ? 0.65 : 1,
        transition: "border-color 120ms ease",
      }}
    >
      <GoogleGLogo size={18} />
      <span>{label}</span>
    </button>
  );
};

export const GoogleSignInControl: React.FC<{
  onOpenSetup?: () => void;
  onSignedIn?: (status: GoogleSignInStatusPayload) => Promise<void> | void;
  themeVariant?: "light" | "dark" | "auto";
}> = ({ onOpenSetup, onSignedIn, themeVariant = "auto" }) => {
  const [status, setStatus] = useState<GoogleSignInStatusPayload | null>(null);
  const [busy, setBusy] = useState(false);

  const loadStatus = async () => {
    try {
      const s = (await mondayApi.googleSignInStatus()) as GoogleSignInStatusPayload;
      setStatus(s);
      if (s.signed_in && s.state === "success") {
        await onSignedIn?.(s);
      }
      return s;
    } catch {
      return null;
    }
  };

  useEffect(() => {
    void loadStatus();
  }, []);

  useEffect(() => {
    if (status?.state !== "waiting") return;
    const id = window.setInterval(() => {
      void loadStatus();
    }, 1000);
    return () => window.clearInterval(id);
  }, [status?.state]);

  const handleStart = async () => {
    setBusy(true);
    try {
      await mondayApi.startGoogleSignIn();
      await loadStatus();
    } catch (err) {
      setStatus((prev) => ({
        state: "error",
        configured: prev?.configured ?? true,
        signed_in: false,
        profile: null,
        error: err instanceof Error ? err.message : "Could not start Google sign-in.",
      }));
    } finally {
      setBusy(false);
    }
  };

  if (!status || status.state === "missing_setup" || !status.configured) {
    return (
      <div className="sub-tile" data-google-state="missing_setup" style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
        <div>
          <div style={{ fontSize: 13, fontWeight: 600 }}>Google sign-in is not set up yet</div>
          <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>
            Add your Google Desktop OAuth Client ID and Secret before signing in.
          </div>
        </div>
        <button type="button" className="btn btn-primary" onClick={onOpenSetup}>
          Set up Google sign-in
        </button>
      </div>
    );
  }

  if (status.state === "waiting") {
    return (
      <div className="sub-tile" data-google-state="waiting" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13, fontWeight: 600 }}>
          <RefreshCw size={14} /> Complete sign-in in your browser
        </div>
        <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>
          Approve your Google account in the browser window that opened (2-minute timeout).
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <button
            type="button"
            className="btn"
            onClick={() => void mondayApi.reopenGoogleSignIn()}
          >
            <ExternalLink size={13} /> Reopen browser
          </button>
          <button
            type="button"
            className="btn"
            onClick={async () => {
              await mondayApi.cancelGoogleSignIn();
              await loadStatus();
            }}
          >
            <X size={13} /> Cancel
          </button>
        </div>
      </div>
    );
  }

  if (status.state === "error") {
    return (
      <div className="sub-tile" data-google-state="error" style={{ display: "flex", flexDirection: "column", gap: 8, borderColor: "var(--danger)" }}>
        <div role="alert" style={{ fontSize: 12.5, color: "var(--danger-text)", fontWeight: 500 }}>
          {status.error || "Google sign-in could not be completed."}
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <button type="button" className="btn btn-primary" disabled={busy} onClick={() => void handleStart()}>
            Try again
          </button>
          {onOpenSetup && (
            <button type="button" className="btn" onClick={onOpenSetup}>
              Check setup
            </button>
          )}
        </div>
      </div>
    );
  }

  if (status.signed_in && status.profile) {
    return (
      <div className="sub-tile" data-google-state="success" style={{ display: "flex", alignItems: "center", gap: 12 }}>
        {status.profile.has_avatar ? (
          <img
            src={mondayApi.accountAvatarUrl(status.profile.signed_in_at)}
            alt={status.profile.name}
            width={36}
            height={36}
            style={{ borderRadius: "50%", objectFit: "cover", flexShrink: 0 }}
          />
        ) : (
          <div style={{ width: 36, height: 36, borderRadius: "50%", background: "var(--hover)", display: "grid", placeItems: "center", fontWeight: 600 }}>
            {status.profile.name.slice(0, 1).toUpperCase() || "G"}
          </div>
        )}
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ fontSize: 13.5, fontWeight: 600, display: "flex", alignItems: "center", gap: 6 }}>
            <Check size={14} color="var(--success)" /> {status.profile.name}
          </div>
          <div style={{ fontSize: 12, color: "var(--text-secondary)", overflow: "hidden", textOverflow: "ellipsis" }}>
            {status.profile.email}
          </div>
        </div>
      </div>
    );
  }

  return (
    <div data-google-state="ready" style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
      <GoogleSignInButton onClick={() => void handleStart()} disabled={busy} themeVariant={themeVariant} />
      {onOpenSetup && (
        <button type="button" className="btn" style={{ fontSize: 12 }} onClick={onOpenSetup}>
          Setup steps
        </button>
      )}
    </div>
  );
};
