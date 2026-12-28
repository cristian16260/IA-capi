import { useAnimations, useGLTF } from "@react-three/drei";
import { useFrame } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import type { AvatarAnimationState } from "../types";
import { addFur, weave } from "./capiMaterials";

interface CapybaraGlbProps {
  animationState: AvatarAnimationState;
  sampleMouthEnergy: () => number;
  onCelebrationEnd?: () => void;
}

const MODEL_URL = "/models/capybara.glb";
const FADE = 0.35;
const CELEBRATION_LOOPS = 3;

/** Fur is drawn in layers over the head; phones and tablets get fewer. */
const FUR_LAYERS =
  typeof window !== "undefined" && window.matchMedia("(pointer: coarse)").matches ? 6 : 14;
const CLOTH: Record<string, number> = { ChalecoAzul: 0.32, Corbata: 0.14, CamisaBlanca: 0.07 };

const STATE_TO_CLIP: Record<AvatarAnimationState, string> = {
  idle: "Idle",
  listening: "Listening",
  talking: "Talking",
  happy: "Happy",
};

/** Bones driven live from this component; their (constant) clip tracks are dropped. */
const LIVE_BONE = /^(Head|Eye|LidU|LidD|Brow)[LR]?\./;

/** Resting face per state. smile/low/brow go 0..1, tilt is in radians. */
const EXPRESSIONS: Record<
  AvatarAnimationState,
  { smile: number; low: number; brow: number; tilt: number; open: number }
> = {
  idle: { smile: 0.25, low: 0, brow: 0, tilt: 0, open: 0 },
  listening: { smile: 0.35, low: 0, brow: 0.85, tilt: 0.12, open: 0 },
  talking: { smile: 0.3, low: 0, brow: 0.3, tilt: 0, open: 0 },
  happy: { smile: 1, low: 0.45, brow: 0.7, tilt: 0.05, open: 0.6 },
};

const LID_UP_OPEN = 0.88;
const LID_DOWN_OPEN = 0.62;

interface LiveBone {
  bone: THREE.Bone;
  restLocal: THREE.Quaternion;
  restModel: THREE.Quaternion;
  restModelInv: THREE.Quaternion;
  restPos: THREE.Vector3;
  parentInv: THREE.Quaternion;
}

const _euler = new THREE.Euler();
const _quat = new THREE.Quaternion();
const _vec = new THREE.Vector3();

/** Rotates a bone from its rest pose using model-space axes (x right, y up, z to camera). */
function pose(live: LiveBone | undefined, rx: number, ry = 0, rz = 0) {
  if (!live) return;
  _quat.setFromEuler(_euler.set(rx, ry, rz));
  live.bone.quaternion
    .copy(live.restLocal)
    .multiply(live.restModelInv)
    .multiply(_quat)
    .multiply(live.restModel);
}

function lift(live: LiveBone | undefined, dy: number) {
  if (!live) return;
  live.bone.position.copy(live.restPos).add(_vec.set(0, dy, 0).applyQuaternion(live.parentInv));
}

/** Rest pose comes from the bind matrices, so it stays right when the cached scene is reused. */
function collectLiveBones(skeleton: THREE.Skeleton) {
  const rest = new Map<THREE.Object3D, THREE.Matrix4>();
  skeleton.bones.forEach((b, i) => rest.set(b, skeleton.boneInverses[i].clone().invert()));
  const out: Record<string, LiveBone> = {};
  for (const [obj, matrix] of rest) {
    if (!LIVE_BONE.test(`${obj.name}.`)) continue;
    const parent = (obj.parent && rest.get(obj.parent)) || new THREE.Matrix4();
    const local = parent.clone().invert().multiply(matrix);
    const restModel = new THREE.Quaternion().setFromRotationMatrix(matrix);
    out[obj.name] = {
      bone: obj as THREE.Bone,
      restModel,
      restModelInv: restModel.clone().invert(),
      restLocal: new THREE.Quaternion().setFromRotationMatrix(local),
      restPos: new THREE.Vector3().setFromMatrixPosition(local),
      parentInv: new THREE.Quaternion().setFromRotationMatrix(parent).invert(),
    };
  }
  return out;
}

export function CapybaraGlb({ animationState, sampleMouthEnergy, onCelebrationEnd }: CapybaraGlbProps) {
  const { scene, animations } = useGLTF(MODEL_URL);

  const clips = useMemo(
    () =>
      animations.map(
        (clip) =>
          new THREE.AnimationClip(
            clip.name,
            clip.duration,
            clip.tracks.filter((t) => !LIVE_BONE.test(t.name))
          )
      ),
    [animations]
  );
  const { actions, mixer } = useAnimations(clips, scene);

  const { morphMeshes, bones } = useMemo(() => {
    const morphs: THREE.Mesh[] = [];
    let skeleton: THREE.Skeleton | null = null;
    scene.traverse((obj) => {
      if (!(obj instanceof THREE.Mesh) || obj.name.startsWith("Pelo")) return;
      obj.castShadow = true;
      obj.receiveShadow = true;
      obj.frustumCulled = false; // the bind-pose bounds do not follow jumps or raised arms
      if (obj.morphTargetDictionary) morphs.push(obj);
      if (obj instanceof THREE.SkinnedMesh) skeleton = obj.skeleton;
    });
    // The GLB scene is cached between mounts, so the surface detail is only added once
    if (!scene.userData.detailed) {
      scene.userData.detailed = true;
      const head = scene.getObjectByName("Cabeza");
      if (head instanceof THREE.SkinnedMesh) addFur(head, FUR_LAYERS);
      const seen = new Set<THREE.Material>();
      scene.traverse((obj) => {
        if (!(obj instanceof THREE.Mesh)) return;
        const mat = obj.material as THREE.MeshStandardMaterial;
        if (seen.has(mat) || !(mat.name in CLOTH)) return;
        seen.add(mat);
        weave(mat, CLOTH[mat.name]);
      });
    }
    return { morphMeshes: morphs, bones: skeleton ? collectLiveBones(skeleton) : {} };
  }, [scene]);

  const currentRef = useRef<THREE.AnimationAction | null>(null);
  const greetedRef = useRef(false);
  // Until the cursor moves he looks straight at the customer (offsets cancel out below)
  const pointerRef = useRef({ x: -0.45, y: 0.1 });
  const faceRef = useRef({
    ...EXPRESSIONS.idle,
    mouth: 0,
    lookX: 0,
    lookY: 0,
    nextBlink: 2,
    blinkStart: -1,
    nextGlance: 4,
    glanceX: 0,
    glanceY: 0,
  });

  // Follow the cursor over the whole page, so Capi also looks at the chat and the ticket
  useEffect(() => {
    const onMove = (e: PointerEvent) => {
      pointerRef.current.x = (e.clientX / window.innerWidth) * 2 - 1;
      pointerRef.current.y = 1 - (e.clientY / window.innerHeight) * 2;
    };
    window.addEventListener("pointermove", onMove);
    return () => window.removeEventListener("pointermove", onMove);
  }, []);

  useEffect(() => {
    const play = (name: string, loops = Infinity) => {
      const next = actions[name];
      if (!next || next === currentRef.current) return;
      next.reset();
      next.setLoop(loops === Infinity ? THREE.LoopRepeat : loops === 1 ? THREE.LoopOnce : THREE.LoopRepeat, loops);
      next.clampWhenFinished = loops !== Infinity;
      next.setEffectiveWeight(1).play();
      if (currentRef.current) next.crossFadeFrom(currentRef.current, FADE, false);
      currentRef.current = next;
    };

    if (animationState === "idle" && !greetedRef.current) {
      play("Greeting", 1);
    } else {
      play(STATE_TO_CLIP[animationState], animationState === "happy" ? CELEBRATION_LOOPS : Infinity);
    }

    const onFinished = (e: { action: THREE.AnimationAction }) => {
      if (e.action !== currentRef.current) return;
      const finished = e.action.getClip().name;
      greetedRef.current = true;
      play("Idle");
      if (finished === "Happy") onCelebrationEnd?.();
    };
    mixer.addEventListener("finished", onFinished);
    return () => mixer.removeEventListener("finished", onFinished);
  }, [actions, animationState, mixer, onCelebrationEnd]);

  useEffect(
    () => () => {
      currentRef.current = null;
    },
    [actions]
  );

  useFrame((state, rawDelta) => {
    const delta = Math.min(rawDelta, 0.1);
    const t = state.clock.elapsedTime;
    const f = faceRef.current;
    const damp = THREE.MathUtils.damp;
    const greeting = currentRef.current?.getClip().name === "Greeting";
    const target = greeting ? { ...EXPRESSIONS.happy, low: 0.2, open: 0.45 } : EXPRESSIONS[animationState];

    // 1. Expression
    f.smile = damp(f.smile, target.smile, 7, delta);
    f.low = damp(f.low, target.low, 9, delta);
    f.tilt = damp(f.tilt, target.tilt, 7, delta);
    f.open = damp(f.open, target.open, 8, delta);

    // 2. Lip-sync: energy opens the jaw, a slower wander alternates between "O" and "E" shapes
    const energy = animationState === "talking" ? sampleMouthEnergy() : 0;
    f.mouth = damp(f.mouth, energy, 22, delta);
    f.brow = damp(f.brow, target.brow + f.mouth * 0.35 * Math.max(0, Math.sin(t * 2.3)), 8, delta);
    const vowel = Math.sin(t * 7.3) * 0.6 + Math.sin(t * 4.1 + 1.3) * 0.4;
    const influences: Record<string, number> = {
      mouthOpen: Math.min(1, Math.max(f.open, f.mouth * 0.8)),
      mouthO: Math.max(0, vowel) * f.mouth * 0.9,
      mouthWide: Math.max(0, -vowel) * f.mouth * 0.8,
      mouthSmile: f.smile * (1 - 0.5 * f.mouth),
    };
    for (const mesh of morphMeshes) {
      for (const [name, index] of Object.entries(mesh.morphTargetDictionary ?? {})) {
        if (mesh.morphTargetInfluences) mesh.morphTargetInfluences[index] = influences[name] ?? 0;
      }
    }

    // 3. Blinking at irregular intervals, sometimes twice in a row
    if (rawDelta > 0.5) f.nextBlink = t + 1; // tab was asleep: do not wake up mid-blink
    if (t > f.nextBlink) {
      f.blinkStart = t;
      f.nextBlink = t + (Math.random() < 0.18 ? 0.28 : 2.2 + Math.random() * 3.2);
    }
    const blinkT = (t - f.blinkStart) / 0.17;
    const blink = f.blinkStart > 0 && blinkT < 1 ? Math.sin(Math.PI * blinkT) ** 0.7 : 0;

    // 4. Gaze: eyes lead, head follows; small glances keep him alive when the cursor rests
    if (t > f.nextGlance) {
      const resting = Math.random() < 0.55;
      f.glanceX = resting ? 0 : (Math.random() - 0.5) * 0.5;
      f.glanceY = resting ? 0 : (Math.random() - 0.5) * 0.25;
      f.nextGlance = t + 1.2 + Math.random() * 2.8;
    }
    const attention = animationState === "happy" ? 0.3 : 1;
    const wantX = THREE.MathUtils.clamp(pointerRef.current.x + 0.45, -1, 1) * attention;
    const wantY = THREE.MathUtils.clamp(pointerRef.current.y - 0.1, -1, 1) * attention;
    f.lookX = damp(f.lookX, wantX, 4, delta);
    f.lookY = damp(f.lookY, wantY, 4, delta);
    pose(bones.Head, -f.lookY * 0.12, f.lookX * 0.26, 0);
    const eyeYaw = THREE.MathUtils.clamp((wantX - f.lookX * 0.5) * 0.24 + f.glanceX * 0.3, -0.26, 0.26);
    const eyePitch = THREE.MathUtils.clamp(-(wantY - f.lookY * 0.5) * 0.18 - f.glanceY * 0.3, -0.16, 0.16);
    for (const [tag, side] of [
      ["L", -1],
      ["R", 1],
    ] as const) {
      const eye = bones[`Eye${tag}`];
      if (eye) {
        const prev = eye.bone.userData as { yaw?: number; pitch?: number };
        prev.yaw = damp(prev.yaw ?? 0, eyeYaw, 18, delta);
        prev.pitch = damp(prev.pitch ?? 0, eyePitch, 18, delta);
        pose(eye, prev.pitch, prev.yaw);
        const lidFollow = Math.max(0, prev.pitch) * 0.4;
        pose(bones[`LidU${tag}`], -(LID_UP_OPEN - lidFollow) * (1 - blink));
      }
      pose(bones[`LidD${tag}`], LID_DOWN_OPEN * (1 - Math.max(blink, f.low)));
      pose(bones[`Brow${tag}`], 0, 0, side * f.tilt * -1);
      lift(bones[`Brow${tag}`], f.brow * 0.022 - blink * 0.006);
    }
  });

  // Suspense hides the cached scene while the 2.5D textures load; `visible` restores it on remount
  return <primitive object={scene} visible />;
}

useGLTF.preload(MODEL_URL);
