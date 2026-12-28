import { useCallback, useEffect, useRef, useState } from "react";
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
  const analyserRef = useRef<AnalyserNode | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const freqBufferRef = useRef<Uint8Array<ArrayBuffer> | null>(null);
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

  /**
   * Ready for real cloud audio streams (Gemini Live / OpenAI Realtime / ElevenLabs):
   * attach any HTMLAudioElement so the 3D mouth follows real audio frequencies.
   */
  const attachAudioElement = useCallback((audioEl: HTMLAudioElement) => {
    if (!audioCtxRef.current) {
      audioCtxRef.current = new AudioContext();
    }
    const ctx = audioCtxRef.current;
    const source = ctx.createMediaElementSource(audioEl);
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 128;
    source.connect(analyser);
    analyser.connect(ctx.destination);
    analyserRef.current = analyser;
    freqBufferRef.current = new Uint8Array(analyser.frequencyBinCount) as Uint8Array<ArrayBuffer>;
  }, []);

  const sampleMouthEnergy = useCallback((): number => {
    if (analyserRef.current && freqBufferRef.current) {
      analyserRef.current.getByteFrequencyData(freqBufferRef.current);
      let sum = 0;
      const len = Math.min(20, freqBufferRef.current.length);
      for (let i = 0; i < len; i++) {
        sum += freqBufferRef.current[i];
      }
      const norm = sum / (len * 255);
      if (norm > 0.03) {
        mouthEnergyRef.current = Math.min(1, norm * 2.2);
      }
    }
    return mouthEnergyRef.current;
  }, []);

  const speak = useCallback(
    (text: string, targetPostState: AvatarAnimationState = "idle") => {
      stopSpeechPulse();
      if (typeof window === "undefined" || !("speechSynthesis" in window) || !voiceEnabled) {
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

      window.speechSynthesis.cancel();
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
      utterance.onerror = finish;
      window.speechSynthesis.speak(utterance);
    },
    [onStateChange, stopSpeechPulse, voiceEnabled]
  );

  /** Muting also stops whatever he is saying right now. */
  const changeVoice = useCallback(
    (enabled: boolean) => {
      setVoiceEnabled(enabled);
      if (!enabled && isSpeaking) window.speechSynthesis.cancel();
    },
    [isSpeaking]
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

    if ("speechSynthesis" in window) {
      window.speechSynthesis.cancel();
      stopSpeechPulse();
      setIsSpeaking(false);
    }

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
  }, [isListening, onStateChange, onTranscriptReady, stopSpeechPulse]);

  useEffect(() => {
    return () => {
      stopSpeechPulse();
      if ("speechSynthesis" in window) {
        window.speechSynthesis.cancel();
      }
      recognitionRef.current?.stop();
    };
  }, [stopSpeechPulse]);

  return {
    voiceEnabled,
    setVoiceEnabled: changeVoice,
    isSpeaking,
    isListening,
    micSupported,
    mouthEnergyRef,
    sampleMouthEnergy,
    attachAudioElement,
    speak,
    toggleListening,
  };
}
