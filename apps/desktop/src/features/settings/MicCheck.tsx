import { useEffect, useRef, useState } from "react";

function explainMicError(error: unknown) {
  if (error instanceof DOMException) {
    if (error.name === "NotAllowedError") return "Microphone access was blocked. Check Windows microphone privacy settings.";
    if (error.name === "NotFoundError" || error.name === "OverconstrainedError") return "This input device is no longer available.";
    if (error.name === "NotReadableError") return "Windows could not open the microphone. Check whether another app is using it exclusively.";
  }
  return error instanceof Error ? error.message : "Could not start a microphone check.";
}

export function MicCheck() {
  const [devices, setDevices] = useState<MediaDeviceInfo[]>([]);
  const [deviceId, setDeviceId] = useState("");
  const [level, setLevel] = useState(0);
  const [sampleRate, setSampleRate] = useState<number | null>(null);
  const [btWarning, setBtWarning] = useState("");
  const [recording, setRecording] = useState(false);
  const [status, setStatus] = useState("");
  const [audioUrl, setAudioUrl] = useState("");
  const active = useRef(true);
  const stream = useRef<MediaStream | null>(null);
  const context = useRef<AudioContext | null>(null);
  const timer = useRef<number | null>(null);
  const url = useRef("");

  function release() {
    if (timer.current !== null) window.clearInterval(timer.current);
    timer.current = null;
    stream.current?.getTracks().forEach((track) => track.stop());
    stream.current = null;
    void context.current?.close().catch(() => {});
    context.current = null;
  }

  useEffect(() => {
    active.current = true;
    const media = navigator.mediaDevices;
    if (!media) {
      setStatus("Microphone access is unavailable in this window.");
      return;
    }
    const scan = () => media.enumerateDevices().then((list) => {
      if (active.current) setDevices(list.filter((device) => device.kind === "audioinput"));
    }).catch((error: unknown) => {
      if (active.current) setStatus(explainMicError(error));
    });
    void scan();
    media.addEventListener("devicechange", scan);
    return () => {
      active.current = false;
      media.removeEventListener("devicechange", scan);
      release();
      if (url.current) URL.revokeObjectURL(url.current);
    };
  }, []);

  async function record() {
    if (recording || !navigator.mediaDevices) return;
    setRecording(true);
    setStatus("Opening microphone…");
    setLevel(0);
    try {
      const input = await navigator.mediaDevices.getUserMedia({
        audio: deviceId ? { deviceId: { exact: deviceId } } : true,
      });
      if (!active.current) {
        input.getTracks().forEach((track) => track.stop());
        return;
      }
      stream.current = input;
      void navigator.mediaDevices.enumerateDevices().then((list) => {
        if (active.current) setDevices(list.filter((device) => device.kind === "audioinput"));
      }).catch(() => {});
      const audio = new AudioContext();
      context.current = audio;
      setSampleRate(audio.sampleRate);
      const selDev = devices.find((d) => d.deviceId === deviceId) || devices[0];
      const lbl = String(selDev?.label || "");
      if (/hands[- ]?free|hfp|ag audio/i.test(lbl) || (audio.sampleRate <= 16000 && /airpods|buds|bluetooth|headset/i.test(lbl))) {
        setBtWarning("Bluetooth Hands-Free mode detected (lower voice quality). Switch to your built-in Microphone Array if recognition sounds muffled.");
      } else {
        setBtWarning("");
      }
      const analyser = audio.createAnalyser();
      audio.createMediaStreamSource(input).connect(analyser);
      const samples = new Float32Array(analyser.fftSize);
      const recorder = new MediaRecorder(input);
      const buffers: Blob[] = [];
      recorder.ondataavailable = (event) => { if (event.data.size) buffers.push(event.data); };
      recorder.onstop = () => {
        release();
        if (!active.current) return;
        if (buffers.length > 0) {
          if (url.current) URL.revokeObjectURL(url.current);
          url.current = URL.createObjectURL(new Blob(buffers, { type: recorder.mimeType }));
          setAudioUrl(url.current);
          setStatus("Recording ready for local playback.");
        } else {
          setStatus("The microphone did not return any audio.");
        }
        setLevel(0);
        setRecording(false);
      };
      recorder.onerror = () => {
        release();
        if (active.current) {
          setStatus("Recording failed. Check the microphone and try again.");
          setRecording(false);
        }
      };
      recorder.start();
      const started = performance.now();
      setStatus("Recording for three seconds…");
      timer.current = window.setInterval(() => {
        analyser.getFloatTimeDomainData(samples);
        let square = 0;
        for (const value of samples) square += value * value;
        setLevel(Math.min(1, Math.sqrt(square / samples.length) * 4));
        if (performance.now() - started >= 3000 && recorder.state === "recording") recorder.stop();
      }, 50);
    } catch (error) {
      release();
      if (active.current) {
        setStatus(explainMicError(error));
        setRecording(false);
      }
    }
  }

  return (
    <section className="card support-stack" aria-label="Mic Check">
      <h3>Mic Check</h3>
      <label>Test input<select className="input" value={deviceId} disabled={recording} onChange={(event) => setDeviceId(event.target.value)}>
        <option value="">System default microphone</option>
        {devices.filter((device) => device.deviceId && device.deviceId !== "default").map((device, index) =>
          <option value={device.deviceId} key={device.deviceId}>{device.label || `Microphone ${index + 1}`}</option>)}
      </select></label>
      <meter min={0} max={1} value={level} aria-label="Microphone level" />
      <button className="btn" type="button" onClick={record} disabled={recording}>Record 3 seconds</button>
      {status && <p role="status">{status}</p>}
      {audioUrl && <audio controls src={audioUrl} aria-label="Play microphone recording" />}
    </section>
  );
}
