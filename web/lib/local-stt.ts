/** On-device Whisper (works in Brave; no Google / OpenAI key required). */

type Transcriber = (
  audio: Float32Array,
  opts?: Record<string, unknown>,
) => Promise<{ text?: string } | string>;

let transcriberPromise: Promise<Transcriber> | null = null;

export const STT_SAMPLE_RATE = 16000;
/** How often live STT commits a slice into the text box. */
export const LIVE_CHUNK_SECONDS = 3.2;
export const LIVE_MIN_SECONDS = 0.7;
const MAX_SECONDS = 90;

/** Whisper often invents bracketed tags for silence / noise. */
const BRACKET_NOISE =
  /[[(]\s*(?:indistinct|inaudible|unintelligible|blank[_\s-]?audio|music|applause|laughter|silence|cough(?:ing)?|clicking|static|whispering|foreign|speaking\s+in\s+foreign\s+language)[^)\]]{0,20}[\])]/gi;
const FILLER_ONLY =
  /^(thank you\.?|thanks for watching\.?|thanks\.?|you\.?|bye\.?|okay\.?|ok\.?|hmm+\.?|uh+\.?|um+\.?)$/i;

async function getTranscriber(): Promise<Transcriber> {
  if (!transcriberPromise) {
    transcriberPromise = (async () => {
      const { pipeline, env } = await import("@xenova/transformers");
      env.allowLocalModels = false;
      env.useBrowserCache = true;

      // Quiet ONNX “Removing initializer…” spam in DevTools.
      try {
        const ort = await import("onnxruntime-web");
        ort.env.logLevel = "error";
      } catch {
        /* optional */
      }

      const pipe = await pipeline(
        "automatic-speech-recognition",
        "Xenova/whisper-tiny",
        { quantized: true },
      );
      return pipe as unknown as Transcriber;
    })();
  }
  return transcriberPromise;
}

/** Warm the model so the first live chunk is faster. */
export async function warmLocalStt(
  onStatus?: (msg: string) => void,
): Promise<void> {
  onStatus?.("Loading on-device speech model (first time may take a minute)…");
  await getTranscriber();
}

export function resampleTo16k(
  input: Float32Array,
  inputRate: number,
): Float32Array {
  if (!input.length) return input;
  if (Math.abs(inputRate - STT_SAMPLE_RATE) < 50) return input;
  const ratio = inputRate / STT_SAMPLE_RATE;
  const length = Math.max(1, Math.round(input.length / ratio));
  const out = new Float32Array(length);
  for (let i = 0; i < length; i += 1) {
    const src = i * ratio;
    const i0 = Math.floor(src);
    const i1 = Math.min(input.length - 1, i0 + 1);
    const t = src - i0;
    const a = input[i0] ?? 0;
    const b = input[i1] ?? 0;
    out[i] = a + (b - a) * t;
  }
  return out;
}

export function mergeFloat32(chunks: Float32Array[]): Float32Array {
  const total = chunks.reduce((n, c) => n + c.length, 0);
  const out = new Float32Array(total);
  let offset = 0;
  for (const c of chunks) {
    out.set(c, offset);
    offset += c.length;
  }
  return out;
}

/** Soft trim — keep quiet speech; only cut dead air at the ends. */
function trimSilence(samples: Float32Array, threshold = 0.01): Float32Array {
  let start = 0;
  let end = samples.length - 1;
  while (start < samples.length && Math.abs(samples[start] ?? 0) < threshold) {
    start += 1;
  }
  while (end > start && Math.abs(samples[end] ?? 0) < threshold) {
    end -= 1;
  }
  start = Math.max(0, start - Math.floor(STT_SAMPLE_RATE * 0.12));
  end = Math.min(samples.length - 1, end + Math.floor(STT_SAMPLE_RATE * 0.12));
  if (end <= start) return samples;
  return samples.slice(start, end + 1);
}

export function audioStats(samples: Float32Array): {
  seconds: number;
  rms: number;
} {
  if (!samples.length) return { seconds: 0, rms: 0 };
  let sum = 0;
  for (let i = 0; i < samples.length; i += 1) {
    const v = samples[i] ?? 0;
    sum += v * v;
  }
  return {
    seconds: samples.length / STT_SAMPLE_RATE,
    rms: Math.sqrt(sum / samples.length),
  };
}

export function cleanTranscript(raw: string): string {
  let text = raw.trim();
  if (!text) return "";
  text = text.replace(BRACKET_NOISE, " ");
  text = text.replace(/\s+/g, " ").trim();
  // Drop leftovers that are only punctuation / fillers
  if (!/[A-Za-z\u0600-\u06FF]/.test(text)) return "";
  // Tiny-model fluff on silence
  if (FILLER_ONLY.test(text)) return "";
  return text;
}

function normalizeResult(result: { text?: string } | string): string {
  const raw =
    typeof result === "string" ? result : String(result?.text ?? "");
  return cleanTranscript(raw);
}

function decodeOpts(language: "en" | "ar") {
  return {
    language: language === "ar" ? "arabic" : "english",
    task: "transcribe" as const,
    return_timestamps: false,
    temperature: 0,
    // Discourage inventing speech over noise
    no_repeat_ngram_size: 3,
  };
}

/** Fast path for short live slices (no long-audio chunking). */
export async function transcribeLiveChunk(
  pcm: Float32Array,
  language: "en" | "ar",
): Promise<string> {
  if (!pcm.length) return "";
  const stats = audioStats(pcm);
  // Quiet / near-silent slices → skip (avoids "(indistinct)" junk)
  if (stats.seconds < LIVE_MIN_SECONDS || stats.rms < 0.012) return "";

  const transcriber = await getTranscriber();
  const audio = trimSilence(pcm);
  if (audio.length < STT_SAMPLE_RATE * LIVE_MIN_SECONDS) return "";
  if (audioStats(audio).rms < 0.01) return "";

  const result = await transcriber(audio, decodeOpts(language));
  return normalizeResult(result);
}

export async function transcribePcm16k(
  pcm: Float32Array,
  language: "en" | "ar",
  onStatus?: (msg: string) => void,
): Promise<{ text: string; seconds: number; rms: number }> {
  onStatus?.("Loading on-device speech model (first time may take a minute)…");
  const transcriber = await getTranscriber();
  onStatus?.("Converting speech to text…");

  let audio = trimSilence(pcm);
  const maxSamples = STT_SAMPLE_RATE * MAX_SECONDS;
  if (audio.length > maxSamples) {
    audio = audio.slice(0, maxSamples);
  }

  const stats = audioStats(audio);
  if (stats.seconds < 0.35) {
    return { text: "", ...stats };
  }

  const result = await transcriber(audio, {
    ...decodeOpts(language),
    chunk_length_s: 20,
    stride_length_s: 3,
  });

  return { text: normalizeResult(result), ...stats };
}
