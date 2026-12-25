import React, { useState } from "react";
import { Bell, Mic, ShieldCheck } from "lucide-react";

export const PhonePermissionsModal: React.FC<{ onDone: () => void }> = ({ onDone }) => {
  const [micState, setMicState] = useState<"pending" | "allowed" | "skipped">("pending");
  const [notifState, setNotifState] = useState<"pending" | "allowed" | "skipped">("pending");

  const askMic = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      stream.getTracks().forEach((t) => t.stop());
      setMicState("allowed");
    } catch {
      setMicState("skipped");
    }
  };

  const askNotif = async () => {
    try {
      if (typeof Notification !== "undefined" && Notification.requestPermission) {
        const res = await Notification.requestPermission();
        setNotifState(res === "granted" ? "allowed" : "skipped");
      } else {
        setNotifState("skipped");
      }
    } catch {
      setNotifState("skipped");
    }
  };

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label="Phone permissions">
      <div className="card" style={{ width: "min(400px, calc(100vw - 24px))", display: "flex", flexDirection: "column", gap: 14 }}>
        <div style={{ fontSize: 16, fontWeight: 700 }}>Phone Permissions</div>
        <div style={{ fontSize: 12.5, color: "var(--text-secondary)", lineHeight: 1.45 }}>
          Choose what MONDAY can use on your phone. Background wake-word listening stays off on your phone to save battery and RAM.
        </div>

        <div className="sub-tile" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <Mic size={16} />
            <div>
              <div style={{ fontSize: 13, fontWeight: 600 }}>Microphone (Tap-to-Speak)</div>
              <div style={{ fontSize: 11.5, color: "var(--text-secondary)" }}>Only active when you tap Mic in Dynamic Island</div>
            </div>
          </div>
          <button className={micState === "allowed" ? "btn btn-primary" : "btn"} onClick={() => void askMic()}>
            {micState === "allowed" ? "Allowed" : micState === "skipped" ? "Skipped" : "Allow"}
          </button>
        </div>

        <div className="sub-tile" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <Bell size={16} />
            <div>
              <div style={{ fontSize: 13, fontWeight: 600 }}>Notifications</div>
              <div style={{ fontSize: 11.5, color: "var(--text-secondary)" }}>Reminders and PC task alerts</div>
            </div>
          </div>
          <button className={notifState === "allowed" ? "btn btn-primary" : "btn"} onClick={() => void askNotif()}>
            {notifState === "allowed" ? "Allowed" : notifState === "skipped" ? "Skipped" : "Allow"}
          </button>
        </div>

        <div className="sub-tile" style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <ShieldCheck size={16} />
          <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>
            Risky PC actions (send, delete, shutdown) still require explicit Confirm on your phone or PC.
          </div>
        </div>

        <button
          className="btn btn-primary"
          onClick={() => {
            try {
              localStorage.setItem("monday_phone_perms_done", "1");
            } catch {
              // ignore
            }
            onDone();
          }}
        >
          Continue to MONDAY
        </button>
      </div>
    </div>
  );
};
