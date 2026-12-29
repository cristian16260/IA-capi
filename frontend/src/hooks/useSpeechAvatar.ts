import { useCallback, useEffect, useRef, useState } from "react";
import { playPcmStream, unlockAudio, type PcmPlayback } from "../audio/pcmPlayer";
import type { AvatarAnimationState } from "../types";

interface SpeechRecognitionInstance {
  lang: string;
  interimResults: boolean;
  maxAlternatives: number;
  start: () => void;
  stop: () => void;
  onresult: ((event: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
}

declare global {
  interface Window {
    SpeechRecognition?: new () => SpeechRecognitionInstance;
    webkitSpeechRecognition?: new () => SpeechRecognitionInstance;
  }
}

export function useSpeechAvatar(
  onStateChange: (state: AvatarAnimationState) => void,
  onTranscriptReady: (text: string) => void
) {
  const [voiceEnabled, setVoiceEnabled] = useState(true);
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [isListening, setIsListening] = useState(false);

  // Ref read at 60 FPS inside Three.js useFrame without causing React re-renders
  const mouthEnergyRef = useRef(0);
  const playbackRef = useRef<PcmPlayback | null>(null);
  const requestRef = useRef<AbortController | null>(null);
  const speechPulseTimerRef = useRef<number | null>(null);
  const silentTimerRef = useRef<number | null>(null);
  const recognitionRef = useRef<SpeechRecognitionInstance | null>(null);

  const micSupported =
    typeof window !== "undefined" &&
    Boolean(window.SpeechRecognition || window.webkitSpeechRecognition);

  const stopSpeechPulse = useCallback(() => {
    if (silentTimerRef.current !== null) {
      window.clearTimeout(silentTimerRef.current);
      silentTimerRef.current = null;
    }
    if (speechPulseTimerRef.current !== null) {
      window.clearInterval(speechPulseTimerRef.current);
      speechPulseTimerRef.current = null;
    }
    mouthEnergyRef.current = 0;
  }, []);

  /** Silences everything: the natural voice, one still loading, and the browser voice. */
  const stopVoice = useCallback(() => {
    requestRef.current?.abort();
    requestRef.current = null;
    playbackRef.current?.stop();
    playbackRef.current = null;
    if ("speechSynthesis" in window) window.speechSynthesis.cancel();
    stopSpeechPulse();
    setIsSpeaking(false);
  }, [stopSpeechPulse]);

  // The first tap or key press unlocks sound for the rest of the visit
  useEffect(() => {
    const unlock = () => void unlockAudio();
    window.addEventListener("pointerdown", unlock, { once: true });
    window.addEventListener("keydown", unlock, { once: true });
    return () => {
      window.removeEventListener("pointerdown", unlock);
      window.removeEventListener("keydown", unlock);
    };
  }, []);

  const sampleMouthEnergy = useCallback(
    (): number => playbackRef.current?.level() ?? mouthEnergyRef.current,
    []
  );

  const speakWithBrowser = useCallback(
    (text: string, targetPostState: AvatarAnimationState = "idle") => {
      if (!("speechSynthesis" in window) || !voiceEnabled) {
        // Muted: act the line out for about as long as it takes to read, then settle
        if (targetPostState === "happy") {
          onStateChange("happy");
          return;
        }
        let beat = 0;
        onStateChange("talking");
        speechPulseTimerRef.current = window.setInterval(() => {
          beat += 0.55;
          mouthEnergyRef.current = 0.2 + 0.55 * Math.abs(Math.sin(beat) * Math.cos(beat * 0.43));
        }, 45);
        silentTimerRef.current = window.setTimeout(() => {
          stopSpeechPulse();
          onStateChange("idle");
        }, Math.min(6000, 900 + text.length * 35));
        return;
      }

      const utterance = new SpeechSynthesisUtterance(text);
      utterance.lang = "es-ES";
      utterance.rate = 1.03;
      utterance.pitch = 1.08;

      const voices = window.speechSynthesis.getVoices();
      const spanishVoice =
        voices.find((v) => v.lang.toLowerCase().startsWith("es-419")) ||
        voices.find((v) => v.lang.toLowerCase().startsWith("es-mx")) ||
        voices.find((v) => v.lang.toLowerCase().startsWith("es"));
      if (spanishVoice) {
        utterance.voice = spanishVoice;
      }

      let phase = 0;
      utterance.onstart = () => {
        setIsSpeaking(true);
        onStateChange("talking");
        speechPulseTimerRef.current = window.setInterval(() => {
          phase += 0.55;
          // Natural syllable-like modulation for lip-sync
          mouthEnergyRef.current = 0.25 + 0.65 * Math.abs(Math.sin(phase) * Math.cos(phase * 0.43));
        }, 45);
      };

      utterance.onboundary = () => {
        mouthEnergyRef.current = 0.92;
      };

      const finish = () => {
        stopSpeechPulse();
        setIsSpeaking(false);
        onStateChange(targetPostState === "happy" ? "happy" : "idle");
      };

      utterance.onend = finish;
      utterance.onerror = (event) => {
        // Cancelled on purpose: whoever cancelled already set the next state
        if (event.error !== "canceled" && event.error !== "interrupted") finish();
      };
      window.speechSynthesis.speak(utterance);
    },
    [onStateChange, stopSpeechPulse, voiceEnabled]
  );

  /** Uses Capi's natural voice when the server offers one, else the browser's. */
  const speak = useCallback(
    async (text: string, targetPostState: AvatarAnimationState = "idle", speechId?: string | null) => {
      stopVoice();
      if (!speechId || !voiceEnabled) {
        speakWithBrowser(text, targetPostState);
        return;
      }
      const request = new AbortController();
      requestRef.current = request;
      try {
        const playback = await playPcmStream(`/api/speech/${speechId}`, request.signal, () => {
          playbackRef.current = null;
          setIsSpeaking(false);
          onStateChange(targetPostState === "happy" ? "happy" : "idle");
        });
        if (request.signal.aborted) {
          playback.stop();
          return;
        }
        playbackRef.current = playback;
        setIsSpeaking(true);
        onStateChange("talking");
      } catch (err) {
        if (request.signal.aborted) return;
        console.warn("Voz natural no disponible, uso la del navegador", err);
        speakWithBrowser(text, targetPostState);
      }
    },
    [onStateChange, speakWithBrowser, stopVoice, voiceEnabled]
  );

  /** Muting also stops whatever he is saying right now. */
  const changeVoice = useCallback(
    (enabled: boolean) => {
      setVoiceEnabled(enabled);
      if (enabled) return;
      stopVoice();
      if (isSpeaking) onStateChange("idle");
    },
    [isSpeaking, onStateChange, stopVoice]
  );

  const toggleListening = useCallback(() => {
    const RecCtor = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!RecCtor) return;

    if (isListening && recognitionRef.current) {
      recognitionRef.current.stop();
      setIsListening(false);
      onStateChange("idle");
      return;
    }

    stopVoice();

    const rec = new RecCtor();
    rec.lang = "es-ES";
    rec.interimResults = false;
    rec.maxAlternatives = 1;

    rec.onresult = (event) => {
      const transcript = event.results?.[0]?.[0]?.transcript?.trim();
      setIsListening(false);
      onStateChange("idle");
      if (transcript) {
        onTranscriptReady(transcript);
      }
    };

    rec.onerror = () => {
      setIsListening(false);
      onStateChange("idle");
    };

    rec.onend = () => {
      setIsListening(false);
    };

    recognitionRef.current = rec;
    setIsListening(true);
    onStateChange("listening");
    rec.start();
  }, [isListening, onStateChange, onTranscriptReady, stopVoice]);

  useEffect(() => {
    return () => {
      stopVoice();
      recognitionRef.current?.stop();
    };
  }, [stopVoice]);

  return {
    voiceEnabled,
    setVoiceEnabled: changeVoice,
    isSpeaking,
    isListening,
    micSupported,
    sampleMouthEnergy,
    speak,
    toggleListening,
  };
}
