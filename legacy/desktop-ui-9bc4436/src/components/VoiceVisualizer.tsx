import React from "react";
import { RealAudioWaveform } from "./GlassUI";

interface Props {
  voiceState: string;
  audioLevel?: number;
  speakingLevel?: number;
  compact?: boolean;
}

const STATE_LABELS: Record<string, string> = {
  disabled: "Microphone Disabled",
  standby: "Standby — Say 'Monday'",
  wake_word_detected: "Wake Word Detected",
  listening: "Listening...",
  understanding: "Thinking...",
  speaking: "Speaking...",
  returning_to_standby: "Returning to standby...",
};

export const VoiceVisualizer: React.FC<Props> = ({
  voiceState,
  audioLevel = 0,
  speakingLevel = 0,
  compact = false,
}) => {
  const isSpeaking = voiceState === "speaking";
  const isListening = voiceState === "listening" || voiceState === "wake_word_detected";
  const isThinking = voiceState === "understanding";

  const mode = isSpeaking ? "speaking" : isListening ? "listening" : isThinking ? "thinking" : "idle";
  const liveLevel = isSpeaking ? speakingLevel : isListening ? audioLevel : 0;

  return (
    <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: compact ? 6 : 8 }}>
      <RealAudioWaveform
        active={isSpeaking || isListening || isThinking}
        level={liveLevel}
        mode={mode}
        bars={18}
        height={compact ? 30 : 42}
      />
      <div style={{ fontSize: compact ? 11.5 : 13, fontWeight: 500, color: "var(--text-secondary)" }}>
        {STATE_LABELS[voiceState] || voiceState}
      </div>
    </div>
  );
};
