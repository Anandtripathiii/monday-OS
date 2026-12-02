import asyncio
import numpy as np
import pytest

from app.core.events import EventBus
from app.state.voice_machine import VoiceState, VoiceStateMachine
from app.voice.wake_word import LocalWakeWordEngine


def test_wake_word_activation_and_false_positive_rejection():
    bus = EventBus()
    vm = VoiceStateMachine(bus, cooldown_seconds=0.5)
    asyncio.run(vm.set_wake_enabled(True))
    engine = LocalWakeWordEngine(vm, wake_word="Hey Monday", sensitivity=0.65)

    # 1. Exact wake phrase triggers
    res = engine.score_transcript_fragment("Hey Monday", vad_speech=True)
    assert res.triggered is True
    assert res.matched_phrase == "hey monday"

    # 2. Ordinary conversation does NOT trigger
    chat = engine.score_transcript_fragment("So I told him the meeting is tomorrow", vad_speech=True)
    assert chat.triggered is False

    # 3. Silent / low-energy ambient PCM rejected by VAD
    silence = np.zeros(1600, dtype=np.int16).tobytes()
    pcm_res = engine.process_pcm_frame(silence, transcript_hint="Hey Monday")
    assert pcm_res.vad_speech is False
    assert pcm_res.triggered is False

    # 4. Phonetic / Whisper variations trigger cleanly
    assert engine.score_transcript_fragment("Okay Monday", vad_speech=True).triggered is True
    assert engine.score_transcript_fragment("Hi Monday open chrome", vad_speech=True).triggered is True

    # 5. Echo vs barge-in filter
    from app.voice.windows_voice_daemon import _is_mostly_echo
    assert _is_mostly_echo("it is three fifteen am on thursday", "It is three fifteen AM on Thursday December third.") is True
    assert _is_mostly_echo("monday stop that", "It is three fifteen AM on Thursday.") is False
    assert _is_mostly_echo("open brave instead", "It is three fifteen AM on Thursday.") is False


def test_self_echo_suppression_and_mic_mute():
    async def _run():
        bus = EventBus()
        vm = VoiceStateMachine(bus, cooldown_seconds=1.0)
        await vm.set_wake_enabled(True)
        engine = LocalWakeWordEngine(vm)

        # While MONDAY is speaking, Hey Monday must NOT self-activate
        await vm.transition(VoiceState.SPEAKING, reason="TTS active")
        during_speech = engine.score_transcript_fragment("Hey Monday", vad_speech=True)
        assert during_speech.triggered is False
        assert during_speech.suppressed_reason == "self_echo_suppressed"

        # Immediately after speaking ends, cooldown prevents echo loop
        await vm.transition(VoiceState.STANDBY, reason="TTS ended")
        during_cooldown = engine.score_transcript_fragment("Hey Monday", vad_speech=True)
        assert during_cooldown.triggered is False
        assert during_cooldown.suppressed_reason == "self_echo_suppressed"

        # Mic mute disables activation
        await vm.set_mic_muted(True)
        assert vm.state == VoiceState.DISABLED
        muted_res = engine.score_transcript_fragment("Hey Monday", vad_speech=True)
        assert muted_res.triggered is False
        assert muted_res.suppressed_reason == "mic_muted"

        # Return to standby cleanly when unmuted
        await vm.set_mic_muted(False)
        assert vm.state == VoiceState.STANDBY

    asyncio.run(_run())
