import { mondayApi } from "./api";

export class LocalVoiceBridge {
  private stream: MediaStream | null = null;
  private audioCtx: AudioContext | null = null;
  private analyser: AnalyserNode | null = null;
  private dataArray: Uint8Array<ArrayBuffer> | null = null;
  private recognition: any = null;
  private isSpeaking = false;
  private lastSpeechEnd = 0;

  async requestMicrophone(): Promise<boolean> {
    if (!navigator.mediaDevices?.getUserMedia) return false;
    try {
      this.stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });
      this.audioCtx = new AudioContext();
      const source = this.audioCtx.createMediaStreamSource(this.stream);
      this.analyser = this.audioCtx.createAnalyser();
      this.analyser.fftSize = 64;
      source.connect(this.analyser);
      this.dataArray = new Uint8Array(this.analyser.frequencyBinCount);
      return true;
    } catch {
      return false;
    }
  }

  stopMicrophone(): void {
    if (this.recognition) {
      try {
        this.recognition.stop();
      } catch {
        // ignore
      }
      this.recognition = null;
    }
    if (this.stream) {
      this.stream.getTracks().forEach((t) => t.stop());
      this.stream = null;
    }
    if (this.audioCtx) {
      this.audioCtx.close().catch(() => {});
      this.audioCtx = null;
    }
    this.analyser = null;
    this.dataArray = null;
  }

  getWaveformBars(count = 20): number[] {
    if (!this.analyser || !this.dataArray) {
      return new Array(count).fill(0.08);
    }
    this.analyser.getByteFrequencyData(this.dataArray);
    const out: number[] = [];
    const step = Math.max(1, Math.floor(this.dataArray.length / count));
    for (let i = 0; i < count; i++) {
      const val = this.dataArray[Math.min(this.dataArray.length - 1, i * step)] / 255;
      out.push(Math.max(0.08, val));
    }
    return out;
  }

  speakText(text: string, rate = 1.0, onEnd?: () => void): void {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) {
      onEnd?.();
      return;
    }
    try {
      window.speechSynthesis.cancel();
      const utter = new SpeechSynthesisUtterance(text);
      utter.rate = Math.max(0.6, Math.min(1.6, rate));
      this.isSpeaking = true;
      utter.onend = () => {
        this.isSpeaking = false;
        this.lastSpeechEnd = Date.now();
        onEnd?.();
      };
      utter.onerror = () => {
        this.isSpeaking = false;
        this.lastSpeechEnd = Date.now();
        onEnd?.();
      };
      window.speechSynthesis.speak(utter);
    } catch {
      this.isSpeaking = false;
      onEnd?.();
    }
  }

  stopSpeaking(): void {
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    this.isSpeaking = false;
  }

  startSpeechListener(
    lang: string,
    onResult: (transcript: string, isFinal: boolean) => void,
    onError?: (err: string) => void
  ): boolean {
    const SpeechRec = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SpeechRec) return false;
    try {
      if (this.recognition) {
        this.recognition.stop();
      }
      const rec = new SpeechRec();
      rec.continuous = true;
      rec.interimResults = true;
      rec.lang = lang === "hi" ? "hi-IN" : "en-IN";
      rec.onresult = (event: any) => {
        // Prevent self-activation from MONDAY's own TTS voice
        if (this.isSpeaking || Date.now() - this.lastSpeechEnd < 900) {
          return;
        }
        const idx = event.results.length - 1;
        const transcript = event.results[idx][0].transcript.trim();
        const isFinal = event.results[idx].isFinal;
        if (transcript) {
          onResult(transcript, isFinal);
        }
      };
      rec.onerror = (e: any) => onError?.(e.error || "speech_error");
      rec.start();
      this.recognition = rec;
      return true;
    } catch {
      return false;
    }
  }

  async handleLiveTranscript(
    transcript: string,
    voiceState: string,
    wakeEnabled: boolean,
    conversationId?: string | null
  ): Promise<void> {
    const cleaned = transcript.replace(/[^\p{L}\p{N}]/gu, "").trim();
    if (!cleaned || /^(hmm|uh|um|ah|er|mm|mhm|huh)$/i.test(cleaned)) {
      return;
    }
    if (voiceState === "standby" && wakeEnabled) {
      const probe = await mondayApi.probeWakeWord(transcript, true);
      if (probe.triggered) {
        // Check if command followed wake word in same utterance (e.g. "Hey Monday create an Excel sheet")
        const lower = transcript.toLowerCase();
        const phrase = String(probe.matched_phrase || "hey monday");
        const remainder = lower.replace(phrase, "").trim();
        if (remainder.length > 3) {
          await mondayApi.sendCommand(transcript, "voice", conversationId);
        }
      }
      return;
    }
    if (voiceState === "listening") {
      await mondayApi.sendCommand(transcript, "voice", conversationId);
    }
  }
}
