const SAMPLE_RATE = 24000;

export interface PcmPlayback {
  /** Loudness right now, 0 to 1, taken from the sound that is actually playing. */
  level: () => number;
  stop: () => void;
}

let sharedContext: AudioContext | null = null;

/** Browsers only allow sound after a click or key press, so call this from one. */
export function unlockAudio() {
  sharedContext ??= new AudioContext({ sampleRate: SAMPLE_RATE });
  if (sharedContext.state === "suspended") void sharedContext.resume();
  return sharedContext;
}

/**
 * Plays a 16-bit mono PCM stream while it is still downloading.
 * Rejects if no sound could start, so the caller can use another voice.
 */
export async function playPcmStream(url: string, signal: AbortSignal, onEnd: () => void): Promise<PcmPlayback> {
  const ctx = unlockAudio();
  const res = await fetch(url, { signal });
  if (!res.ok || !res.body) throw new Error(`speech ${res.status}`);
  if (ctx.state !== "running") {
    await Promise.race([ctx.resume(), new Promise((r) => setTimeout(r, 300))]);
    // TypeScript assumes the state cannot change while waiting
    if ((ctx.state as AudioContextState) !== "running") {
      void res.body.cancel();
      throw new Error("audio blocked");
    }
  }

  const analyser = ctx.createAnalyser();
  analyser.fftSize = 512;
  analyser.connect(ctx.destination);
  const wave = new Float32Array(analyser.fftSize);
  const playing = new Set<AudioBufferSourceNode>();
  const reader = res.body.getReader();
  let nextStart = 0;
  let downloaded = false;
  let stopped = false;
  let leftover = new Uint8Array(0);

  const finishIfDone = () => {
    if (downloaded && playing.size === 0 && !stopped) {
      stopped = true;
      analyser.disconnect();
      onEnd();
    }
  };

  const schedule = (bytes: Uint8Array) => {
    // Network chunks can split a sample in half: keep the odd byte for the next one
    const joined = new Uint8Array(leftover.length + bytes.length);
    joined.set(leftover);
    joined.set(bytes, leftover.length);
    const count = joined.length >> 1;
    leftover = joined.slice(count * 2);
    if (count === 0) return;

    const view = new DataView(joined.buffer);
    const buffer = ctx.createBuffer(1, count, SAMPLE_RATE);
    const samples = buffer.getChannelData(0);
    for (let i = 0; i < count; i++) samples[i] = view.getInt16(i * 2, true) / 32768;

    const source = ctx.createBufferSource();
    source.buffer = buffer;
    source.connect(analyser);
    source.onended = () => {
      playing.delete(source);
      finishIfDone();
    };
    playing.add(source);
    nextStart = Math.max(nextStart, ctx.currentTime + 0.08);
    source.start(nextStart);
    nextStart += buffer.duration;
  };

  const stop = () => {
    if (stopped) return;
    stopped = true;
    void reader.cancel().catch(() => undefined);
    playing.forEach((source) => source.stop());
    analyser.disconnect();
  };

  const first = await reader.read();
  if (first.done) throw new Error("empty speech");
  schedule(first.value);

  void (async () => {
    try {
      for (;;) {
        const { done, value } = await reader.read();
        if (done || stopped) break;
        schedule(value);
      }
    } catch {
      // Connection lost midway: let what already arrived finish playing
    }
    downloaded = true;
    finishIfDone();
  })();

  return {
    stop,
    level: () => {
      analyser.getFloatTimeDomainData(wave);
      let sum = 0;
      for (const v of wave) sum += v * v;
      return Math.min(1, Math.max(0, Math.sqrt(sum / wave.length) - 0.01) * 3);
    },
  };
}
