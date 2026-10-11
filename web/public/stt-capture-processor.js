/** AudioWorklet: forwards mic PCM to the main thread for live STT. */
class SttCaptureProcessor extends AudioWorkletProcessor {
  process(inputs) {
    const input = inputs[0]?.[0];
    if (input && input.length) {
      // Copy — the buffer is reused by the audio thread.
      this.port.postMessage(input.slice(0));
    }
    return true;
  }
}

registerProcessor("stt-capture-processor", SttCaptureProcessor);
