"use client";

import { useEffect, useRef, useState } from "react";
import {
  LIVE_CHUNK_SECONDS,
  LIVE_MIN_SECONDS,
  resampleTo16k,
  STT_SAMPLE_RATE,
  transcribeLiveChunk,
  warmLocalStt,
} from "@/lib/local-stt";

const LANGS = [
  { value: "en", label: "EN" },
  { value: "ar", label: "AR" },
] as const;

type Mode = "idle" | "starting" | "listening";

const MAX_RECORD_SEC = 90;
const CHUNK_SAMPLES = Math.round(STT_SAMPLE_RATE * LIVE_CHUNK_SECONDS);
const MIN_SAMPLES = Math.round(STT_SAMPLE_RATE * LIVE_MIN_SECONDS);

export function DreamNarrativeField({
  value,
  onChange,
  disabled,
  required,
  placeholder,
}: {
  value: string;
  onChange: (next: string) => void;
  disabled?: boolean;
  required?: boolean;
  placeholder?: string;
}) {
  const [lang, setLang] = useState<(typeof LANGS)[number]["value"]>("en");
  const [mode, setMode] = useState<Mode>("idle");
  const [hint, setHint] = useState<string | null>(null);

  const valueRef = useRef(value);
  const langRef = useRef(lang);
  const listeningRef = useRef(false);
  const busyRef = useRef(false);
  const processedRef = useRef(0);
  const pcmChunksRef = useRef<Float32Array[]>([]);
  const pcmTotalRef = useRef(0);

  const audioCtxRef = useRef<AudioContext | null>(null);
  const sourceRef = useRef<MediaStreamAudioSourceNode | null>(null);
  const workletRef = useRef<AudioWorkletNode | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const maxTimerRef = useRef<number | null>(null);
  const tickTimerRef = useRef<number | null>(null);
  const startedAtRef = useRef(0);
  const gotSpeechRef = useRef(false);

  useEffect(() => {
    valueRef.current = value;
  }, [value]);

  useEffect(() => {
    langRef.current = lang;
  }, [lang]);

  function clearTimers() {
    if (maxTimerRef.current != null) {
      window.clearTimeout(maxTimerRef.current);
      maxTimerRef.current = null;
    }
    if (tickTimerRef.current != null) {
      window.clearInterval(tickTimerRef.current);
      tickTimerRef.current = null;
    }
  }

  function teardownCapture() {
    try {
      workletRef.current?.port.close();
    } catch {
      /* ignore */
    }
    try {
      workletRef.current?.disconnect();
    } catch {
      /* ignore */
    }
    try {
      sourceRef.current?.disconnect();
    } catch {
      /* ignore */
    }
    workletRef.current = null;
    sourceRef.current = null;
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    const ctx = audioCtxRef.current;
    audioCtxRef.current = null;
    if (ctx && ctx.state !== "closed") {
      void ctx.close().catch(() => undefined);
    }
  }

  useEffect(() => {
    return () => {
      listeningRef.current = false;
      clearTimers();
      teardownCapture();
    };
  }, []);

  function appendText(piece: string) {
    const cleaned = piece.trim();
    if (!cleaned) return;
    gotSpeechRef.current = true;
    const prefix = valueRef.current.trim() ? `${valueRef.current.trim()} ` : "";
    const next = `${prefix}${cleaned}`;
    valueRef.current = next;
    onChange(next);
  }

  function pcmSlice(start: number, end: number): Float32Array {
    const from = Math.max(0, start);
    const to = Math.max(from, end);
    const out = new Float32Array(to - from);
    let write = 0;
    let cursor = 0;
    for (const chunk of pcmChunksRef.current) {
      const chunkStart = cursor;
      const chunkEnd = cursor + chunk.length;
      if (chunkEnd <= from) {
        cursor = chunkEnd;
        continue;
      }
      if (chunkStart >= to) break;
      const copyFrom = Math.max(from, chunkStart) - chunkStart;
      const copyTo = Math.min(to, chunkEnd) - chunkStart;
      out.set(chunk.subarray(copyFrom, copyTo), write);
      write += copyTo - copyFrom;
      cursor = chunkEnd;
    }
    return write === out.length ? out : out.subarray(0, write);
  }

  function finishIdle() {
    if (listeningRef.current || busyRef.current) return;
    if (!gotSpeechRef.current) {
      setHint(
        "No words detected — speak clearly while the mic is on, or type instead.",
      );
    } else {
      setHint(null);
    }
    setMode("idle");
  }

  async function pumpTranscripts() {
    if (busyRef.current) return;
    busyRef.current = true;
    try {
      while (true) {
        const total = pcmTotalRef.current;
        const processed = processedRef.current;
        const available = total - processed;
        const listening = listeningRef.current;

        if (listening && available < CHUNK_SAMPLES) break;
        if (!listening && available < MIN_SAMPLES) {
          processedRef.current = total;
          break;
        }

        const take = listening
          ? CHUNK_SAMPLES
          : Math.min(available, STT_SAMPLE_RATE * 20);
        const start = processed;
        const end = start + take;
        processedRef.current = end;

        const slice = pcmSlice(start, end);
        try {
          const text = await transcribeLiveChunk(slice, langRef.current);
          if (text) appendText(text);
        } catch (err) {
          if (!listeningRef.current) {
            setHint(
              err instanceof Error
                ? `Could not transcribe: ${err.message.slice(0, 140)}`
                : "Could not convert speech to text. You can type instead.",
            );
          }
          break;
        }

        if (!listeningRef.current && processedRef.current >= pcmTotalRef.current) {
          break;
        }
      }
    } finally {
      busyRef.current = false;
      if (
        listeningRef.current &&
        pcmTotalRef.current - processedRef.current >= CHUNK_SAMPLES
      ) {
        void pumpTranscripts();
      } else if (!listeningRef.current) {
        finishIdle();
      }
    }
  }

  function pushPcm(nativeChunk: Float32Array, sampleRate: number) {
    const pcm16k = resampleTo16k(nativeChunk, sampleRate);
    if (!pcm16k.length) return;
    pcmChunksRef.current.push(pcm16k);
    pcmTotalRef.current += pcm16k.length;
    if (
      listeningRef.current &&
      pcmTotalRef.current - processedRef.current >= CHUNK_SAMPLES
    ) {
      void pumpTranscripts();
    }
  }

  async function startListening() {
    setMode("starting");
    setHint("Preparing microphone and speech model…");
    gotSpeechRef.current = false;
    processedRef.current = 0;
    pcmChunksRef.current = [];
    pcmTotalRef.current = 0;

    try {
      // Open mic immediately so speech during model warm-up is still captured.
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          channelCount: 1,
        },
      });
      streamRef.current = stream;

      const Ctx =
        window.AudioContext ||
        (window as unknown as { webkitAudioContext: typeof AudioContext })
          .webkitAudioContext;
      const ctx = new Ctx();
      audioCtxRef.current = ctx;
      if (ctx.state === "suspended") {
        await ctx.resume();
      }

      await ctx.audioWorklet.addModule("/stt-capture-processor.js");
      const source = ctx.createMediaStreamSource(stream);
      sourceRef.current = source;
      const worklet = new AudioWorkletNode(ctx, "stt-capture-processor");
      workletRef.current = worklet;
      worklet.port.onmessage = (ev: MessageEvent<Float32Array>) => {
        if (!listeningRef.current) return;
        const data = ev.data;
        if (data?.length) pushPcm(data, ctx.sampleRate);
      };
      source.connect(worklet);
      // Worklet has no audible output; keep graph alive with a muted gain.
      const gain = ctx.createGain();
      gain.gain.value = 0;
      worklet.connect(gain);
      gain.connect(ctx.destination);

      listeningRef.current = true;
      startedAtRef.current = Date.now();
      setMode("listening");
      setHint("Listening… loading model, then text will appear as you speak.");

      void warmLocalStt((msg) => {
        if (listeningRef.current) setHint(msg);
      }).then(() => {
        if (listeningRef.current) {
          setHint("Listening… text appears as you speak. Tap mic to stop.");
          void pumpTranscripts();
        }
      });

      tickTimerRef.current = window.setInterval(() => {
        if (!listeningRef.current) return;
        const sec = Math.floor((Date.now() - startedAtRef.current) / 1000);
        setHint(
          `Listening… ${sec}s — text updates while you speak. Tap mic to stop.`,
        );
      }, 1200);

      maxTimerRef.current = window.setTimeout(() => {
        setHint("Max length reached — finishing…");
        stopListening();
      }, MAX_RECORD_SEC * 1000);
    } catch {
      listeningRef.current = false;
      clearTimers();
      teardownCapture();
      setMode("idle");
      setHint("Microphone permission denied or unavailable.");
    }
  }

  function stopListening() {
    if (!listeningRef.current) return;
    listeningRef.current = false;
    clearTimers();
    teardownCapture();
    setHint("Finishing last words…");
    void pumpTranscripts();
  }

  function toggleMic() {
    if (disabled || mode === "starting") return;
    if (mode === "listening" || listeningRef.current) {
      stopListening();
      return;
    }
    void startListening();
  }

  const live = mode === "listening";
  const busy = mode === "starting";

  return (
    <div className="narrative-field">
      <textarea
        className="narrative-textarea"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        required={required}
        disabled={disabled}
        placeholder={placeholder ?? "I saw…"}
        rows={8}
      />
      <div className="narrative-toolbar">
        <select
          className="narrative-lang"
          value={lang}
          onChange={(e) =>
            setLang(e.target.value as (typeof LANGS)[number]["value"])
          }
          disabled={disabled || live || busy}
          aria-label="Speech language"
          title="Speech language"
        >
          {LANGS.map((l) => (
            <option key={l.value} value={l.value}>
              {l.label}
            </option>
          ))}
        </select>
        <button
          type="button"
          className={`narrative-mic ${live ? "narrative-mic-live" : ""} ${
            busy ? "narrative-mic-busy" : ""
          }`}
          onClick={toggleMic}
          disabled={disabled || busy}
          aria-pressed={live}
          aria-label={live ? "Stop listening" : "Start dictation"}
          title={
            live
              ? "Stop listening"
              : "Dictate into this text box (live transcription)"
          }
        >
          <MicIcon />
        </button>
      </div>
      {live || busy || hint ? (
        <p className={`narrative-hint ${live ? "narrative-hint-live" : ""}`}>
          {hint || (live ? "Listening…" : null)}
        </p>
      ) : (
        <p className="muted narrative-hint">
          Tap mic and speak — text appears here as you talk. Tap again to stop.
          First use downloads a small on-device speech model.
        </p>
      )}
    </div>
  );
}

function MicIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">
      <path
        fill="currentColor"
        d="M12 14a3 3 0 0 0 3-3V6a3 3 0 0 0-6 0v5a3 3 0 0 0 3 3zm5-3a5 5 0 0 1-10 0H5a7 7 0 0 0 6 6.92V21h2v-3.08A7 7 0 0 0 19 11h-2z"
      />
    </svg>
  );
}
