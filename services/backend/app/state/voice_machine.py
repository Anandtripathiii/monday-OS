from __future__ import annotations

import time
from enum import Enum
from typing import Any

from app.core.events import EventBus


class VoiceState(str, Enum):
    DISABLED = "disabled"
    STANDBY = "standby"
    WAKE_WORD_DETECTED = "wake_word_detected"
    LISTENING = "listening"
    UNDERSTANDING = "understanding"
    SPEAKING = "speaking"
    RETURNING_TO_STANDBY = "returning_to_standby"


class VoiceStateMachine:
    """Manages MONDAY's voice interaction lifecycle and self-activation suppression."""

    def __init__(self, event_bus: EventBus, cooldown_seconds: float = 0.85) -> None:
        self._event_bus = event_bus
        self._state: VoiceState = VoiceState.STANDBY
        self._mic_muted: bool = False
        self._wake_enabled: bool = False
        self._last_speech_ended_monotonic: float = 0.0
        self._cooldown_seconds: float = cooldown_seconds
        self._active_conversation_id: str | None = None
        self._conversation_expires_at: float = 0.0
        self._last_transcript: str = ""

    @property
    def state(self) -> VoiceState:
        return self._state

    @property
    def mic_muted(self) -> bool:
        return self._mic_muted

    @property
    def wake_enabled(self) -> bool:
        return self._wake_enabled

    @property
    def is_self_echo_suppressed(self) -> bool:
        if self._state == VoiceState.SPEAKING:
            return True
        if self._last_speech_ended_monotonic > 0:
            elapsed = time.monotonic() - self._last_speech_ended_monotonic
            if elapsed < self._cooldown_seconds:
                return True
        return False

    @property
    def in_followup_window(self) -> bool:
        return self._active_conversation_id is not None and time.monotonic() < self._conversation_expires_at

    def snapshot(self) -> dict[str, Any]:
        return {
            "voice_state": self._state.value,
            "mic_muted": self._mic_muted,
            "wake_enabled": self._wake_enabled,
            "self_echo_suppressed": self.is_self_echo_suppressed,
            "in_followup_window": self.in_followup_window,
            "active_conversation_id": self._active_conversation_id,
            "last_transcript": self._last_transcript,
        }

    async def set_wake_enabled(self, enabled: bool) -> dict[str, Any]:
        self._wake_enabled = enabled
        if not enabled and self._state in (VoiceState.STANDBY, VoiceState.WAKE_WORD_DETECTED):
            await self.transition(VoiceState.DISABLED, reason="Background wake word disabled")
        elif enabled and not self._mic_muted and self._state == VoiceState.DISABLED:
            await self.transition(VoiceState.STANDBY, reason="Background wake word enabled")
        else:
            await self._event_bus.emit("voice_state_changed", self.snapshot())
        return self.snapshot()

    async def set_mic_muted(self, muted: bool) -> dict[str, Any]:
        self._mic_muted = muted
        if muted:
            await self.transition(VoiceState.DISABLED, reason="Microphone muted")
        elif self._wake_enabled:
            await self.transition(VoiceState.STANDBY, reason="Microphone unmuted")
        else:
            await self._event_bus.emit("voice_state_changed", self.snapshot())
        return self.snapshot()

    async def transition(
        self,
        target: VoiceState,
        *,
        reason: str = "",
        transcript: str | None = None,
        conversation_id: str | None = None,
        followup_timeout_sec: int = 25,
    ) -> dict[str, Any]:
        previous = self._state
        if previous == VoiceState.SPEAKING and target != VoiceState.SPEAKING:
            self._last_speech_ended_monotonic = time.monotonic()

        self._state = target
        if transcript is not None:
            self._last_transcript = transcript
        if conversation_id is not None:
            self._active_conversation_id = conversation_id
            self._conversation_expires_at = time.monotonic() + max(5, followup_timeout_sec)

        if target in (VoiceState.STANDBY, VoiceState.DISABLED):
            if target == VoiceState.DISABLED:
                self._active_conversation_id = None
                self._conversation_expires_at = 0.0

        snap = self.snapshot()
        snap["previous_state"] = previous.value
        snap["reason"] = reason
        await self._event_bus.emit("voice_state_changed", snap)
        return snap

    async def end_conversation_to_standby(self) -> dict[str, Any]:
        self._active_conversation_id = None
        self._conversation_expires_at = 0.0
        await self.transition(VoiceState.RETURNING_TO_STANDBY, reason="Conversation ended")
        next_state = VoiceState.STANDBY if (self._wake_enabled and not self._mic_muted) else VoiceState.DISABLED
        return await self.transition(next_state, reason="Returned to standby")
