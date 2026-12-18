import React, { useState } from "react";
import { Maximize2, Mic, MicOff, Pause, Send, Square } from "lucide-react";
import { mondayApi, TaskItem, VoiceSnapshot } from "../services/api";
import { VoiceVisualizer } from "./VoiceVisualizer";

interface Props {
  voice: VoiceSnapshot;
  audioLevel: number;
  speakingLevel: number;
  activeTask: TaskItem | undefined;
  lastReply: string;
}

export const CompactAssistant: React.FC<Props> = ({
  voice,
  audioLevel,
  speakingLevel,
  activeTask,
  lastReply,
}) => {
  const [input, setInput] = useState("");

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim()) return;
    const cmd = input;
    setInput("");
    await mondayApi.sendCommand(cmd, "text", voice.active_conversation_id);
  };

  return (
    <div
      className="glass-panel glass-elevated dialog-enter"
      style={{
        height: "100vh",
        borderRadius: 14,
        padding: 14,
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between",
        gap: 8,
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <span style={{ fontWeight: 600, fontSize: 13, letterSpacing: "0.06em", color: "var(--text)" }}>
          MONDAY
        </span>
        <div style={{ display: "flex", gap: 6 }}>
          <button
            className="btn"
            style={{ padding: "5px 8px" }}
            onClick={() => mondayApi.setVoiceState(voice.mic_muted ? "unmute" : "mute")}
            title={voice.mic_muted ? "Unmute Mic" : "Mute Mic"}
          >
            {voice.mic_muted ? <MicOff size={14} /> : <Mic size={14} />}
          </button>
          <button
            className="btn"
            style={{ padding: "5px 8px" }}
            onClick={() => (window as any).mondayDesktop?.openWorkspace()}
            title="Expand Workspace"
          >
            <Maximize2 size={14} />
          </button>
        </div>
      </div>

      <VoiceVisualizer voiceState={voice.voice_state} audioLevel={audioLevel} speakingLevel={speakingLevel} compact />

      {activeTask ? (
        <div className="sub-tile" style={{ fontSize: 12 }}>
          <div style={{ fontWeight: 600 }}>{activeTask.raw_command}</div>
          <div style={{ color: "var(--text-secondary)", marginTop: 2 }}>
            {activeTask.state} • {activeTask.current_step_label}
          </div>
          <div style={{ display: "flex", gap: 6, marginTop: 6 }}>
            <button className="btn" style={{ padding: "3px 8px", fontSize: 11 }} onClick={() => mondayApi.pauseTask(activeTask.id)}>
              <Pause size={12} /> Pause
            </button>
            <button className="btn btn-danger" style={{ padding: "3px 8px", fontSize: 11 }} onClick={() => mondayApi.cancelTask(activeTask.id)}>
              <Square size={12} /> Cancel
            </button>
          </div>
        </div>
      ) : (
        <div style={{ fontSize: 12.5, color: "var(--text-secondary)", textAlign: "center", padding: "2px 6px", overflow: "hidden", textOverflow: "ellipsis" }}>
          {lastReply || "Just ask. Consider it done."}
        </div>
      )}

      <form onSubmit={submit} style={{ display: "flex", gap: 6 }}>
        <input
          className="input"
          style={{ padding: "7px 10px", fontSize: 12.5 }}
          placeholder="Ask Monday..."
          value={input}
          onChange={(e) => setInput(e.target.value)}
        />
        <button className="btn btn-primary" type="submit" style={{ padding: "7px 10px" }}>
          <Send size={13} />
        </button>
      </form>
    </div>
  );
};
