import { useEffect, useMemo, useRef } from "react";
import type { AvatarAnimationState } from "../types";

/**
 * Capi in 2D: a layered vector puppet (no images, no WebGL).
 *
 * The drawing uses the 864x1152 frame of the original illustration. Every frame, one loop
 * writes transforms and a few paths straight to the DOM, so React never re-renders.
 * Depth is faked by sliding each facial layer a different distance when the head turns.
 */

interface Capybara2DProps {
  animationState: AvatarAnimationState;
  sampleMouthEnergy: () => number;
  onCelebrationEnd?: () => void;
}

type Pose = "greeting" | AvatarAnimationState;
type Pt = [number, number];

const CX = 432;
const GREETING_S = 3;
const CELEBRATION_S = 6;

const SHOULDER_X = 150;
const SHOULDER_Y = 572;
const UPPER = 104;
const FORE = 92;

const FACE: Record<Pose, { smile: number; low: number; brow: number; tilt: number; open: number }> = {
  idle: { smile: 0.25, low: 0, brow: 0, tilt: 0, open: 0 },
  listening: { smile: 0.4, low: 0, brow: 0.9, tilt: 6, open: 0 },
  talking: { smile: 0.35, low: 0, brow: 0.3, tilt: 0, open: 0 },
  happy: { smile: 1, low: 0.42, brow: 0.8, tilt: 0, open: 0.75 },
  greeting: { smile: 0.9, low: 0.15, brow: 0.7, tilt: 4, open: 0.55 },
};

const damp = (a: number, b: number, k: number, dt: number) => a + (b - a) * (1 - Math.exp(-k * dt));
const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));
const n1 = (v: number) => v.toFixed(1);

/** Arm angles in degrees: 0 hangs down, 90 points outwards, 180 points up. */
function armPose(pose: Pose, side: 1 | -1, t: number): [upper: number, fore: number, wrist: number] {
  const breathe = Math.sin(t * 2.1) * 1.5;
  const rest: [number, number, number] = [31 + breathe, 12 + breathe, 0];
  switch (pose) {
    case "listening":
      return side > 0 ? [66, 168 + Math.sin(t * 2) * 2, -8] : rest;
    case "talking": {
      const k = 0.5 + 0.5 * Math.sin(t * 1.9 + (side > 0 ? 2.4 : 0));
      return [36 + 20 * k, 28 + 78 * k, 14 * Math.sin(t * 3.8 + side) + 12 * k];
    }
    case "happy":
      return [122 + 6 * Math.sin(t * 9), 160 + 13 * Math.sin(t * 9 + side), 10 * Math.sin(t * 9)];
    case "greeting":
      return side > 0 ? [104, 166 + 17 * Math.sin(t * 8.5), 12 * Math.sin(t * 8.5 - 0.6)] : rest;
    default:
      return rest;
  }
}

/** Tapered tube along shoulder-elbow-wrist; the curve keeps the elbow soft, like cloth. */
function tube(s: Pt, e: Pt, w: Pt, radius: (u: number) => number, shift = 0) {
  const left: string[] = [];
  const right: string[] = [];
  // Pull the control point past the elbow so the curve really passes near it
  const c: Pt = [e[0] * 1.6 - (s[0] + w[0]) * 0.3, e[1] * 1.6 - (s[1] + w[1]) * 0.3];
  const steps = 18;
  for (let i = 0; i <= steps; i++) {
    const u = i / steps;
    const v = 1 - u;
    const x = v * v * s[0] + 2 * v * u * c[0] + u * u * w[0];
    const y = v * v * s[1] + 2 * v * u * c[1] + u * u * w[1];
    const dx = 2 * v * (c[0] - s[0]) + 2 * u * (w[0] - c[0]);
    const dy = 2 * v * (c[1] - s[1]) + 2 * u * (w[1] - c[1]);
    const len = Math.hypot(dx, dy) || 1;
    const [nx, ny] = [-dy / len, dx / len];
    const r = radius(u);
    left.push(`${n1(x + nx * (r + shift))} ${n1(y + ny * (r + shift))}`);
    right.unshift(`${n1(x - nx * (r - shift))} ${n1(y - ny * (r - shift))}`);
  }
  return `M${left.join("L")}L${right.join("L")}Z`;
}

const sleeveRadius = (u: number) => 56 - 18 * u;

/** Mouth paths, relative to the muzzle. The upper lip wraps both lobes; the jaw drops. */
function mouth(open: number, smile: number, round: number, wide: number) {
  const w = 88 * (1 + 0.07 * smile + 0.1 * wide - 0.3 * round);
  const cy = 12 - 13 * smile + 10 * round;
  const lobe = 36 * (1 - 0.15 * round);
  const upper =
    `C${n1(-w * 0.9)} ${n1(cy + 34)} ${n1(-lobe - 26)} 55 ${n1(-lobe)} 55` +
    `C${n1(-lobe + 18)} 55 -6 50 0 42C6 50 ${n1(lobe - 18)} 55 ${n1(lobe)} 55` +
    `C${n1(lobe + 26)} 55 ${n1(w * 0.9)} ${n1(cy + 34)} ${n1(w)} ${n1(cy)}`;
  const start = `M${n1(-w)} ${n1(cy)}`;
  const jaw = 55 + open * 66;
  const lower = (extra: number) =>
    `C${n1(w * 0.92)} ${n1(cy + 30 + open * 34 + extra)} ${n1(w * 0.55)} ${n1(jaw + extra)} 0 ${n1(jaw + extra)}` +
    `C${n1(-w * 0.55)} ${n1(jaw + extra)} ${n1(-w * 0.92)} ${n1(cy + 30 + open * 34 + extra)} ${n1(-w)} ${n1(cy)}Z`;
  return { line: start + upper, inside: start + upper + lower(0), chin: start + upper + lower(30), jaw };
}

const HEAD =
  "M432 196C505 196 549 226 567 278C583 322 624 352 624 414C624 492 545 536 432 536" +
  "C319 536 240 492 240 414C240 352 281 322 297 278C315 226 359 196 432 196Z";

/** Deterministic short hairs: some follow the outline, the rest texture the head. */
function buildFur() {
  let seed = 7;
  const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
  const curves: [Pt, Pt, Pt, Pt][] = [
    [[432, 196], [505, 196], [549, 226], [567, 278]],
    [[567, 278], [583, 322], [624, 352], [624, 414]],
    [[624, 414], [624, 492], [545, 536], [432, 536]],
  ];
  let edge = "";
  for (const [a, b, c, d] of curves) {
    for (let i = 0; i < 44; i++) {
      const u = (i + rnd()) / 44;
      const v = 1 - u;
      const at = (k: 0 | 1) =>
        v * v * v * a[k] + 3 * v * v * u * b[k] + 3 * v * u * u * c[k] + u * u * u * d[k];
      const [x, y] = [at(0), at(1)];
      const out = Math.atan2(y - 380, x - CX) + 0.95;
      const len = 4 + rnd() * 6;
      for (const s of [1, -1]) {
        const px = CX + s * (x - CX) - s * Math.cos(out) * 5;
        const ex = s * Math.cos(out) * len;
        const ey = Math.sin(out) * len;
        edge += `M${n1(px)} ${n1(y - Math.sin(out) * 5)}q${n1(ex * 0.7)} ${n1(ey * 0.4)} ${n1(ex)} ${n1(ey)}`;
      }
    }
  }
  const inner = ["", ""];
  for (let i = 0; i < 620; i++) {
    const a = rnd() * Math.PI * 2;
    const r = Math.sqrt(rnd());
    const x = CX + Math.cos(a) * r * 178;
    const y = 384 + Math.sin(a) * r * 146;
    const face = Math.hypot((x - CX) / 104, (y - 398) / 92) < 1;
    const eyes = Math.hypot((Math.abs(x - CX) - 94) / 44, (y - 306) / 48) < 1;
    if (face || eyes || (y < 330 && Math.abs(x - CX) > 128)) continue;
    const dir = Math.atan2(y - 300, (x - CX) * 1.3) * 0.5 + (x < CX ? Math.PI * 0.42 : Math.PI * 0.08);
    const len = 8 + rnd() * 9;
    inner[i % 2] += `M${n1(x)} ${n1(y)}q${n1(Math.cos(dir) * len * 0.6)} ${n1(Math.sin(dir) * len * 0.4)} ${n1(Math.cos(dir) * len)} ${n1(Math.sin(dir) * len)}`;
  }
  return { edge, dark: inner[0], light: inner[1] };
}

const VEST =
  "M284 496C262 516 256 560 250 604C238 672 202 724 194 806C250 818 330 822 392 848L432 822L472 848" +
  "C534 822 614 818 670 806C662 724 626 672 614 604C608 560 602 516 580 496L432 654Z";

function Hand() {
  return (
    <g>
      <path
        d="M-24 -6C-34 16 -36 34 -31 48C-30 66 -14 68 -11 54C-9 72 9 73 11 54C15 68 31 64 30 47C34 32 32 12 24 -6Z"
        fill="url(#c2-paw)"
      />
      <path d="M-24 6C-44 10 -52 26 -46 37C-38 46 -28 36 -22 26Z" fill="#94603c" />
      <path d="M-11 54V40M11 54V40" stroke="#6b4028" strokeWidth="3" strokeLinecap="round" fill="none" />
      {/* Cuff */}
      <rect x="-37" y="-27" width="74" height="31" rx="11" fill="url(#c2-cuff)" />
      <path d="M-35 -23Q0 -16 35 -23" stroke="#c9cedb" strokeWidth="2.5" fill="none" />
      <circle cx="24" cy="-9" r="3.6" fill="#24304a" />
    </g>
  );
}

function Eye({ side }: { side: "L" | "R" }) {
  const x = side === "L" ? CX - 94 : CX + 94;
  return (
    <g transform={`translate(${x} 306)`}>
      <ellipse rx="33" ry="38" fill="#8a552e" opacity="0.35" />
      <g clipPath="url(#c2-eye)">
        <ellipse rx="28" ry="33" fill="url(#c2-sclera)" />
        <g data-p={`iris${side}`}>
          <circle r="23" fill="#2c150b" />
          <circle r="20.5" fill="url(#c2-iris)" />
          <circle r="13.5" fill="#120a08" />
          <path d="M-13 9A16 16 0 0 0 13 9A22 22 0 0 1 -13 9Z" fill="#d18a4c" opacity="0.65" />
        </g>
        <ellipse cx="8" cy="-11" rx="7.5" ry="8.5" fill="#fff" />
        <circle cx="-9" cy="11" r="3.6" fill="#fff" opacity="0.85" />
        <path d="M-32 -40H32V-20Q0 -34 -32 -20Z" fill="#3a1d10" opacity="0.22" />
        <g data-p={`lidU${side}`}>
          <path d="M-36 -86H36V-6Q0 12 -36 -6Z" fill="#c98b50" />
          <path d="M-36 -6Q0 12 36 -6" stroke="#4a2715" strokeWidth="5" fill="none" />
        </g>
        <g data-p={`lidD${side}`}>
          <path d="M-36 78H36V6Q0 -10 -36 6Z" fill="#cd9156" />
          <path d="M-36 6Q0 -10 36 6" stroke="#7a4826" strokeWidth="3" fill="none" />
        </g>
      </g>
      <path d="M-28 -10C-24 -42 24 -42 28 -10" stroke="#4a2715" strokeWidth="5.5" strokeLinecap="round" fill="none" />
    </g>
  );
}

function Defs() {
  return (
    <defs>
      <radialGradient id="c2-fur" cx="0.42" cy="0.3" r="0.78">
        <stop offset="0" stopColor="#e3a869" />
        <stop offset="0.55" stopColor="#cb8b4f" />
        <stop offset="1" stopColor="#a0652f" />
      </radialGradient>
      <radialGradient id="c2-muzzle" cx="0.5" cy="0.45" r="0.5">
        <stop offset="0" stopColor="#efbf87" />
        <stop offset="0.65" stopColor="#e3ab70" stopOpacity="0.85" />
        <stop offset="1" stopColor="#d49458" stopOpacity="0" />
      </radialGradient>
      <radialGradient id="c2-bridge">
        <stop offset="0" stopColor="#8f6350" stopOpacity="0.75" />
        <stop offset="1" stopColor="#8f6350" stopOpacity="0" />
      </radialGradient>
      <radialGradient id="c2-blush">
        <stop offset="0" stopColor="#ea6f5c" stopOpacity="0.55" />
        <stop offset="1" stopColor="#ea6f5c" stopOpacity="0" />
      </radialGradient>
      <radialGradient id="c2-shade">
        <stop offset="0" stopColor="#3b1f10" stopOpacity="0.5" />
        <stop offset="1" stopColor="#3b1f10" stopOpacity="0" />
      </radialGradient>
      <radialGradient id="c2-shine">
        <stop offset="0" stopColor="#fff" stopOpacity="0.6" />
        <stop offset="1" stopColor="#fff" stopOpacity="0" />
      </radialGradient>
      <linearGradient id="c2-nose" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stopColor="#a07a69" />
        <stop offset="1" stopColor="#6d4a3e" />
      </linearGradient>
      <radialGradient id="c2-ear" cx="0.5" cy="0.6" r="0.6">
        <stop offset="0" stopColor="#a85c4a" />
        <stop offset="1" stopColor="#cc8468" />
      </radialGradient>
      <radialGradient id="c2-iris" cx="0.5" cy="0.75" r="0.7">
        <stop offset="0" stopColor="#a8622f" />
        <stop offset="1" stopColor="#4d2614" />
      </radialGradient>
      <linearGradient id="c2-sclera" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stopColor="#e6e0da" />
        <stop offset="0.45" stopColor="#ffffff" />
      </linearGradient>
      <linearGradient id="c2-paw" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stopColor="#a86f45" />
        <stop offset="1" stopColor="#84502f" />
      </linearGradient>
      <linearGradient id="c2-cuff" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0" stopColor="#e2e5ee" />
        <stop offset="0.45" stopColor="#ffffff" />
        <stop offset="1" stopColor="#dfe3ec" />
      </linearGradient>
      <linearGradient id="c2-vest" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0" stopColor="#1a2540" />
        <stop offset="0.3" stopColor="#34486f" />
        <stop offset="0.55" stopColor="#2c3e62" />
        <stop offset="1" stopColor="#172138" />
      </linearGradient>
      <linearGradient id="c2-vestDown" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0.45" stopColor="#0d1426" stopOpacity="0" />
        <stop offset="1" stopColor="#0d1426" stopOpacity="0.38" />
      </linearGradient>
      <linearGradient id="c2-pants" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stopColor="#131c31" />
        <stop offset="1" stopColor="#27354f" />
      </linearGradient>
      <linearGradient id="c2-tie" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0" stopColor="#2a3858" />
        <stop offset="0.5" stopColor="#1c2742" />
        <stop offset="1" stopColor="#111a2e" />
      </linearGradient>
      <linearGradient id="c2-podium" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0" stopColor="#e9dcc8" />
        <stop offset="0.4" stopColor="#fbf4e8" />
        <stop offset="1" stopColor="#dccbb2" />
      </linearGradient>
      <pattern id="c2-twill" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(38)">
        <path d="M0 0V7" stroke="#fff" strokeWidth="2" opacity="0.055" />
      </pattern>
      <clipPath id="c2-eye">
        <ellipse rx="28" ry="33" />
      </clipPath>
      <clipPath id="c2-head">
        <path d={HEAD} />
      </clipPath>
      <clipPath id="c2-mouth">
        <path data-p="mouthClip" />
      </clipPath>
    </defs>
  );
}

export function Capybara2D({ animationState, sampleMouthEnergy, onCelebrationEnd }: Capybara2DProps) {
  const svgRef = useRef<SVGSVGElement>(null);
  const fur = useMemo(buildFur, []);
  const props = useRef({ animationState, sampleMouthEnergy, onCelebrationEnd });
  props.current = { animationState, sampleMouthEnergy, onCelebrationEnd };

  useEffect(() => {
    const svg = svgRef.current;
    if (!svg) return;
    const parts: Record<string, SVGElement> = {};
    svg.querySelectorAll<SVGElement>("[data-p]").forEach((el) => (parts[el.dataset.p as string] = el));
    const move = (name: string, value: string) => parts[name].setAttribute("transform", value);
    const draw = (name: string, d: string) => parts[name].setAttribute("d", d);

    // Until the cursor moves, look straight at the customer
    const pointer = { x: 0, y: 0 };
    const onMove = (e: PointerEvent) => {
      const box = svg.getBoundingClientRect();
      pointer.x = clamp((e.clientX - box.left - box.width / 2) / (window.innerWidth * 0.5), -1, 1);
      pointer.y = clamp((e.clientY - box.top - box.height * 0.3) / (window.innerHeight * 0.6), -1, 1);
    };
    window.addEventListener("pointermove", onMove);

    const f = { ...FACE.idle, mouth: 0, x: 0, y: 0, ex: 0, ey: 0, hop: 0, sway: 0, lean: 0 };
    const spring = { ear: 0, earV: 0, tie: 0, tieV: 0 };
    const arms = { L: [31, 12, 0], R: [31, 12, 0] };
    let last = performance.now();
    let t = 0;
    let stateAt = 0;
    let state = props.current.animationState;
    let greeted = state !== "idle";
    let nextBlink = 1.8;
    let blinkAt = -1;
    let nextGlance = 3.5;
    const glance = { x: 0, y: 0 };
    let prevHeadX = 0;
    let frame = 0;

    const tick = (now: number) => {
      frame = requestAnimationFrame(tick);
      const raw = (now - last) / 1000;
      const dt = Math.min(raw, 0.05);
      last = now;
      t += dt;

      if (props.current.animationState !== state) {
        state = props.current.animationState;
        stateAt = t;
        greeted = true;
      }
      if (!greeted && t > GREETING_S) greeted = true;
      if (state === "happy" && t - stateAt > CELEBRATION_S) {
        stateAt = t; // wait for the parent to answer instead of calling every frame
        props.current.onCelebrationEnd?.();
      }
      const pose: Pose = greeted ? state : "greeting";
      const face = FACE[pose];
      const happy = pose === "happy";

      // Expression and lip-sync
      f.smile = damp(f.smile, face.smile, 8, dt);
      f.low = damp(f.low, face.low, 10, dt);
      f.open = damp(f.open, face.open, 9, dt);
      f.tilt = damp(f.tilt, face.tilt + (happy ? 5 * Math.sin(t * 4.5) : 1.2 * Math.sin(t * 0.9)), 6, dt);
      f.mouth = damp(f.mouth, pose === "talking" ? props.current.sampleMouthEnergy() : 0, 22, dt);
      f.brow = damp(f.brow, face.brow + f.mouth * 0.4 * Math.max(0, Math.sin(t * 2.3)), 8, dt);
      const vowel = Math.sin(t * 7.3) * 0.6 + Math.sin(t * 4.1 + 1.3) * 0.4;
      const open = Math.max(f.open, f.mouth * 0.85);
      const m = mouth(open, f.smile * (1 - 0.4 * f.mouth), Math.max(0, vowel) * f.mouth, Math.max(0, -vowel) * f.mouth);
      draw("mouthLine", m.line);
      draw("mouthIn", m.inside);
      draw("mouthClip", m.inside);
      draw("chin", m.chin);
      const mouthOn = open > 0.03 ? "1" : "0";
      parts.mouthOpen.setAttribute("opacity", mouthOn);
      move("tongue", `translate(0 ${n1(m.jaw + 6)})`);

      // Blinking, irregular and sometimes double
      if (raw > 0.5) nextBlink = t + 1;
      if (t > nextBlink) {
        blinkAt = t;
        nextBlink = t + (Math.random() < 0.18 ? 0.28 : 2.2 + Math.random() * 3.2);
      }
      const b = (t - blinkAt) / 0.18;
      const blink = blinkAt > 0 && b < 1 ? Math.sin(Math.PI * b) : 0;

      // Gaze: eyes first, head after
      if (t > nextGlance) {
        const rest = Math.random() < 0.5;
        glance.x = rest ? 0 : (Math.random() - 0.5) * 0.8;
        glance.y = rest ? 0 : (Math.random() - 0.5) * 0.4;
        nextGlance = t + 1.2 + Math.random() * 2.8;
      }
      const follow = happy ? 0.25 : 1;
      f.x = damp(f.x, pointer.x * follow, 4, dt);
      f.y = damp(f.y, pointer.y * follow, 4, dt);
      f.ex = damp(f.ex, clamp(pointer.x * 1.3 * follow + glance.x, -1, 1), 16, dt);
      f.ey = damp(f.ey, clamp(pointer.y * 1.2 * follow + glance.y, -1, 1), 16, dt);
      for (const side of ["L", "R"]) {
        move(`iris${side}`, `translate(${n1(f.ex * 7)} ${n1(f.ey * 7)})`);
        // Lid edges: open sits just above the iris, closed meets the lower lid
        const up = -34 + 46 * blink + 5 * Math.max(0, f.ey) * (1 - blink);
        move(`lidU${side}`, `translate(0 ${n1(up)})`);
        move(`lidD${side}`, `translate(0 ${n1(38 - 26 * Math.max(blink, f.low))})`);
      }
      move("browL", `translate(0 ${n1(-9 * f.brow + 3 * blink)}) rotate(${n1(-4 * f.brow)} 338 248)`);
      move("browR", `translate(0 ${n1(-9 * f.brow + 3 * blink)}) rotate(${n1(4 * f.brow)} 526 248)`);

      // Body: breathing, weight shift and squash-and-stretch hops
      const breath = Math.sin(t * 2.1);
      const u = ((t - stateAt) * 1.05) % 1;
      const air = clamp((u - 0.2) / 0.6, 0, 1);
      f.hop = damp(f.hop, happy ? 4 * air * (1 - air) : 0, happy ? 40 : 10, dt);
      const crouch = happy ? Math.max(0, 1 - f.hop * 3.2) : 0;
      f.lean = damp(f.lean, pose === "greeting" ? -2 : pose === "listening" ? 2 : 0, 5, dt);
      f.sway = f.lean + 0.7 * Math.sin(t * 1.05) + (pose === "talking" ? 0.9 * Math.sin(t * 1.9) : 0);
      const sy = 1 - 0.045 * crouch * (happy ? 1 : 0) + 0.03 * f.hop;
      move("all", `translate(${CX} ${n1(985 - 92 * f.hop)}) scale(${(1 / Math.sqrt(sy)).toFixed(4)} ${sy.toFixed(4)}) translate(${-CX} -985)`);
      parts.shadow.setAttribute("rx", n1(250 - 90 * f.hop));
      parts.shadow.setAttribute("opacity", (0.9 - 0.5 * f.hop).toFixed(2));
      move("upper", `rotate(${f.sway.toFixed(2)} ${CX} 860)`);
      move("torso", `translate(${CX} 840) scale(${(1 + 0.008 * breath).toFixed(4)} ${(1 + 0.012 * breath).toFixed(4)}) translate(${-CX} -840)`);

      // Head and its depth layers
      const nod = pose === "talking" ? 5 * Math.sin(t * 5.7) : pose === "listening" ? 5 * Math.max(0, Math.sin(t * 2.6)) : 0;
      const headX = f.x * 13;
      const headY = f.y * 6 + nod - 3.2 * breath + 7 * crouch;
      move("head", `translate(${n1(headX)} ${n1(headY)}) rotate(${(f.tilt + f.x * 2).toFixed(2)} ${CX} 520)`);
      move("muzzle", `translate(${n1(f.x * 17)} ${n1(f.y * 12)})`);
      move("eyes", `translate(${n1(f.x * 10)} ${n1(f.y * 7)})`);
      move("cheeks", `translate(${n1(f.x * 8)} ${n1(f.y * 5 - 5 * f.smile)})`);

      // Ears and tie lag behind the head on springs
      const push = (headX - prevHeadX) * 1.6 + f.tilt * 0.4;
      prevHeadX = headX;
      spring.earV += ((push + f.hop * 14 - spring.ear) * 160 - spring.earV * 13) * dt;
      spring.ear += spring.earV * dt;
      spring.tieV += ((-f.sway * 1.5 - f.x * 1.5 - spring.tie) * 90 - spring.tieV * 7) * dt;
      spring.tie += spring.tieV * dt;
      const perk = pose === "listening" ? 7 : 0;
      move("earL", `translate(${n1(-f.x * 5)} ${n1(-f.y * 4)}) rotate(${n1(spring.ear + perk)} 326 262)`);
      move("earR", `translate(${n1(-f.x * 5)} ${n1(-f.y * 4)}) rotate(${n1(spring.ear - perk)} 538 262)`);
      move("tie", `rotate(${n1(spring.tie)} ${CX} 556)`);

      // Arms
      for (const [tag, s] of [["L", -1], ["R", 1]] as const) {
        const target = armPose(pose, s, t);
        const a = arms[tag];
        for (let i = 0; i < 3; i++) a[i] = damp(a[i], target[i], 9, dt);
        const [a1, a2] = [(a[0] * Math.PI) / 180, (a[1] * Math.PI) / 180];
        const sh: Pt = [CX + s * SHOULDER_X, SHOULDER_Y - 4 * breath];
        const el: Pt = [sh[0] + s * Math.sin(a1) * UPPER, sh[1] + Math.cos(a1) * UPPER];
        const wr: Pt = [el[0] + s * Math.sin(a2) * FORE, el[1] + Math.cos(a2) * FORE];
        draw(`sleeve${tag}`, tube(sh, el, wr, sleeveRadius));
        // Shade on the side away from the light
        draw(`sleeveShade${tag}`, tube(sh, el, wr, (k) => sleeveRadius(k) * 0.34, -s * 22));
        const [mx, my] = [el[0], el[1]];
        draw(
          `fold${tag}`,
          `M${n1(mx - 20)} ${n1(my - 10)}q18 11 36 3M${n1(mx - 16)} ${n1(my + 9)}q15 8 31 1`
        );
        move(`hand${tag}`, `translate(${n1(wr[0])} ${n1(wr[1])}) rotate(${n1(-s * (a[1] + a[2]))}) scale(${-s} 1)`);
      }
    };
    frame = requestAnimationFrame(tick);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("pointermove", onMove);
    };
  }, []);

  const arm = (tag: "L" | "R") => (
    <g key={tag}>
      <g data-p={`hand${tag}`}>
        <Hand />
      </g>
      <path data-p={`sleeve${tag}`} fill="#f7f8fb" stroke="#cfd5e2" strokeWidth="2.5" />
      <path data-p={`sleeveShade${tag}`} fill="#b9c2d6" opacity="0.32" />
      <path data-p={`fold${tag}`} stroke="#b4bdd0" strokeWidth="3.5" strokeLinecap="round" fill="none" />
    </g>
  );

  return (
    <svg
      ref={svgRef}
      viewBox="0 60 864 1092"
      width="100%"
      height="100%"
      role="img"
      aria-label="Capi, el capibara vendedor"
      style={{ display: "block" }}
    >
      <Defs />

      {/* Podium */}
      <path d="M92 1030A340 62 0 0 0 772 1030V1052A340 62 0 0 1 92 1052Z" fill="#d9c6aa" />
      <ellipse cx={CX} cy="1030" rx="340" ry="62" fill="#ecdfca" />
      <path d="M142 992A290 52 0 0 0 722 992V1026A290 52 0 0 1 142 1026Z" fill="url(#c2-podium)" />
      <ellipse cx={CX} cy="992" rx="290" ry="52" fill="#fdf8ef" />
      <ellipse data-p="shadow" cx={CX} cy="996" rx="205" ry="26" fill="url(#c2-shade)" />

      <g data-p="all">
        {/* Feet and trousers stay planted while the upper body moves */}
        {[-1, 1].map((s) => (
          <g key={s} transform={`translate(${CX + s * 112} 0) scale(${s} 1)`}>
            <path
              d="M-46 938C-56 962 -58 984 -50 992C-44 1002 -26 1002 -20 993C-12 1004 8 1004 15 993C22 1002 42 1002 50 990C56 978 50 954 42 938Z"
              fill="url(#c2-paw)"
            />
            <path d="M-20 993V978M15 993V978" stroke="#6b4028" strokeWidth="3.5" strokeLinecap="round" />
          </g>
        ))}
        <path
          d="M206 776C196 836 232 884 250 938H386C394 916 408 904 432 904C456 904 470 916 478 938H614C632 884 668 836 658 776Z"
          fill="url(#c2-pants)"
        />
        <path d="M318 850V926M546 850V926" stroke="#3b4c6c" strokeWidth="3" opacity="0.7" />
        <rect x="244" y="926" width="146" height="25" rx="10" fill="#2f3f5e" />
        <rect x="474" y="926" width="146" height="25" rx="10" fill="#2f3f5e" />

        <g data-p="upper">
          {arm("L")}
          {arm("R")}

          <g data-p="torso">
            {/* Shirt */}
            <path d="M300 490H564L520 640L432 690L344 640Z" fill="#f4f6fa" />
            <path d="M344 520L432 690L520 520Z" fill="#c4ccdb" opacity="0.4" />
            <g data-p="tie">
              <path d="M412 584L452 584L470 680L432 740L394 680Z" fill="url(#c2-tie)" />
              <path d="M404 640L462 612M399 668L467 636M398 694L468 662" stroke="#52668f" strokeWidth="5" opacity="0.5" />
              <path d="M396 546H468L455 590H409Z" fill="url(#c2-tie)" stroke="#111a2e" strokeWidth="2" strokeLinejoin="round" />
              <path d="M410 553L420 584" stroke="#5d7099" strokeWidth="4" strokeLinecap="round" opacity="0.6" />
            </g>

            {/* Closed waistcoat */}
            <path d={VEST} fill="url(#c2-vest)" />
            <path d={VEST} fill="url(#c2-twill)" />
            <path d={VEST} fill="url(#c2-vestDown)" />
            <path d="M296 502L432 660L568 502" stroke="#4c6190" strokeWidth="3" fill="none" opacity="0.75" />
            <path
              d="M204 797C262 806 334 812 392 836L432 811L472 836C530 812 602 806 660 797"
              stroke="#4c6190"
              strokeWidth="2.5"
              strokeDasharray="7 5"
              fill="none"
              opacity="0.6"
            />
            <path d="M444 646V814" stroke="#111a2e" strokeWidth="3.5" opacity="0.8" />
            <path d="M334 636C328 690 330 726 336 762M530 636C536 690 534 726 528 762" stroke="#131c33" strokeWidth="3" fill="none" opacity="0.55" />
            {[676, 718, 760, 802].map((y) => (
              <g key={y} transform={`translate(432 ${y})`}>
                <circle cy="2" r="9.5" fill="#0c1222" opacity="0.6" />
                <circle r="9" fill="#1a233a" stroke="#5a6d96" strokeWidth="1.8" />
                <path d="M-2.6 -2.6h.1M2.6 -2.6h.1M-2.6 2.6h.1M2.6 2.6h.1" stroke="#8b9cc0" strokeWidth="2.6" strokeLinecap="round" />
              </g>
            ))}
            {[-1, 1].map((s) => (
              <g key={s} transform={`translate(${CX + s * 128} 758) rotate(${-s * 6})`}>
                <rect x="-40" y="-7" width="80" height="15" rx="5" fill="#2b3c60" stroke="#141d34" strokeWidth="2.5" />
                <path d="M-36 -4H36" stroke="#5a6f9e" strokeWidth="2" opacity="0.6" />
              </g>
            ))}
            {/* Breast pocket with handkerchief */}
            <g transform="translate(548 636) rotate(-6)">
              <path d="M-26 -4L-18 -25L-6 -11L4 -28L15 -11L25 -19L27 -4Z" fill="#fff" stroke="#d3d9e5" strokeWidth="1.5" strokeLinejoin="round" />
              <rect x="-31" y="-7" width="62" height="14" rx="4" fill="#2b3c60" stroke="#141d34" strokeWidth="2.5" />
            </g>

            {/* Collar */}
            <path d="M272 474C300 530 356 542 420 546L374 606L266 512Z" fill="#fff" stroke="#d3d9e5" strokeWidth="2.5" strokeLinejoin="round" />
            <path d="M592 474C564 530 508 542 444 546L490 606L598 512Z" fill="#f1f3f8" stroke="#cdd4e1" strokeWidth="2.5" strokeLinejoin="round" />
            <ellipse cx={CX} cy="520" rx="152" ry="38" fill="url(#c2-shade)" />
          </g>

          <g data-p="head">
            {[
              ["earL", 1],
              ["earR", -1],
            ].map(([name, s]) => (
              <g key={name} data-p={name}>
                <g transform={s === 1 ? undefined : "translate(864 0) scale(-1 1)"}>
                  <path d="M296 268C268 246 270 190 306 184C338 180 358 214 352 244Z" fill="#bd7f45" />
                  <path d="M303 252C284 236 288 202 309 200C330 199 340 222 336 240Z" fill="url(#c2-ear)" />
                </g>
              </g>
            ))}
            <path d={fur.edge} stroke="#b87a42" strokeWidth="3.2" strokeLinecap="round" fill="none" />
            <path d={HEAD} fill="url(#c2-fur)" />
            <g clipPath="url(#c2-head)">
              <ellipse cx={CX} cy="560" rx="200" ry="62" fill="url(#c2-shade)" opacity="0.75" />
              <path d={fur.dark} stroke="#8f5729" strokeWidth="1.9" strokeLinecap="round" fill="none" opacity="0.32" />
              <path d={fur.light} stroke="#f6cd98" strokeWidth="1.9" strokeLinecap="round" fill="none" opacity="0.4" />
            </g>

            <g data-p="cheeks">
              <ellipse cx="292" cy="386" rx="48" ry="36" fill="url(#c2-blush)" />
              <ellipse cx="572" cy="386" rx="48" ry="36" fill="url(#c2-blush)" />
            </g>

            <g data-p="eyes">
              <Eye side="L" />
              <Eye side="R" />
              <path data-p="browL" d="M308 254C318 236 342 232 362 242" stroke="#5d351d" strokeWidth="12" strokeLinecap="round" fill="none" />
              <path data-p="browR" d="M556 254C546 236 522 232 502 242" stroke="#5d351d" strokeWidth="12" strokeLinecap="round" fill="none" />
            </g>

            <g data-p="muzzle">
              <ellipse cx={CX} cy="318" rx="66" ry="56" fill="url(#c2-bridge)" />
              <ellipse cx={CX} cy="414" rx="128" ry="92" fill="url(#c2-muzzle)" />
              <g transform={`translate(${CX} 398)`}>
                <g data-p="mouthOpen">
                  <path data-p="chin" fill="#d99c60" />
                  <path data-p="mouthIn" fill="#4b161a" />
                  <g clipPath="url(#c2-mouth)">
                    <g data-p="tongue">
                      <ellipse rx="46" ry="30" fill="#dd6d70" />
                      <path d="M0 -24V4" stroke="#b94e55" strokeWidth="3.5" strokeLinecap="round" />
                    </g>
                    <path d="M-19 34H-1.5V66Q-1.5 71 -7 71H-14Q-19 71 -19 66ZM1.5 34H19V66Q19 71 14 71H7Q1.5 71 1.5 66Z" fill="#fffaf0" />
                  </g>
                </g>
                <path data-p="mouthLine" stroke="#5f321c" strokeWidth="5.5" strokeLinecap="round" strokeLinejoin="round" fill="none" />
                <path d="M0 -16V42" stroke="#7a472a" strokeWidth="4.5" strokeLinecap="round" />
                {[-1, 1].map((s) => (
                  <path
                    key={s}
                    d={`M${s * 40} 20h.1M${s * 56} 10h.1M${s * 54} 28h.1`}
                    stroke="#9a6237"
                    strokeWidth="5"
                    strokeLinecap="round"
                    opacity="0.7"
                  />
                ))}
              </g>
              <path
                d="M432 306C470 306 496 324 494 349C492 372 466 386 432 386C398 386 372 372 370 349C368 324 394 306 432 306Z"
                fill="url(#c2-nose)"
              />
              <path d="M392 352C396 341 412 343 413 353C413 364 396 366 392 352ZM472 352C468 341 452 343 451 353C451 364 468 366 472 352Z" fill="#2f1a15" />
              <ellipse cx="418" cy="324" rx="34" ry="13" fill="url(#c2-shine)" />
            </g>
          </g>
        </g>
      </g>
    </svg>
  );
}
