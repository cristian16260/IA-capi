import { useAnimations, useGLTF } from "@react-three/drei";
import { useFrame } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import type { AvatarAnimationState } from "../types";

interface CapybaraGlbProps {
  animationState: AvatarAnimationState;
  sampleMouthEnergy: () => number;
}

const STATE_TO_CLIP: Record<AvatarAnimationState, string> = {
  idle: "Idle",
  listening: "Listening",
  talking: "Talking",
  happy: "Happy",
};

export function CapybaraGlb({ animationState, sampleMouthEnergy }: CapybaraGlbProps) {
  const groupRef = useRef<THREE.Group>(null);
  const { scene, animations } = useGLTF("/models/capybara.glb");
  const { actions } = useAnimations(animations, scene);

  const blinkTimerRef = useRef(0);
  const smoothMouthRef = useRef(0);
  const currentActionRef = useRef<string | null>(null);

  const rigRefs = useMemo(() => {
    const morphMeshes: THREE.Mesh[] = [];
    scene.traverse((obj) => {
      if (obj instanceof THREE.Mesh) {
        obj.castShadow = true;
        obj.receiveShadow = true;
        if (obj.morphTargetDictionary && obj.morphTargetInfluences) {
          morphMeshes.push(obj);
        }
      }
    });
    return { morphMeshes };
  }, [scene]);

  // Smooth cross-fade between Blender animation clips (explicitly reset weight & enabled!)
  useEffect(() => {
    const targetName = STATE_TO_CLIP[animationState] || "Idle";
    const nextAction = actions[targetName] || actions["Idle"];
    if (!nextAction) return;

    if (currentActionRef.current && currentActionRef.current !== targetName) {
      const prev = actions[currentActionRef.current];
      prev?.fadeOut(0.18);
    }

    nextAction.enabled = true;
    nextAction.reset();
    nextAction.setEffectiveTimeScale(1);
    nextAction.setEffectiveWeight(1);
    nextAction.fadeIn(0.18).play();
    currentActionRef.current = targetName;
  }, [actions, animationState]);

  useFrame((state, delta) => {
    const t = state.clock.elapsedTime;

    // 1. Automatic blinking via Blender "eyeBlink" Shape Key
    blinkTimerRef.current += delta;
    const cycle = blinkTimerRef.current % 3.5;
    const blinkVal = cycle > 3.34 ? Math.sin(((cycle - 3.34) / 0.16) * Math.PI) : 0;

    // 2. Real-time Lip-Sync energy for Blender "mouthOpen" & "mouthO" Shape Keys
    let targetMouth = sampleMouthEnergy();
    if (animationState === "talking" && targetMouth < 0.06) {
      targetMouth = 0.28 + 0.52 * Math.abs(Math.sin(t * 11.2) * Math.cos(t * 4.5));
    }
    smoothMouthRef.current = THREE.MathUtils.lerp(
      smoothMouthRef.current,
      targetMouth,
      Math.min(1, delta * 20)
    );
    const mouthOpen = smoothMouthRef.current;
    const mouthO = mouthOpen > 0.15 ? Math.max(0, Math.sin(t * 6.5)) * 0.35 * mouthOpen : 0;
    const mouthSmile = animationState === "happy" ? 0.9 : animationState === "idle" ? 0.25 : 0.1;

    for (const mesh of rigRefs.morphMeshes) {
      const dict = mesh.morphTargetDictionary;
      const infl = mesh.morphTargetInfluences;
      if (!dict || !infl) continue;

      if (dict["mouthOpen"] !== undefined) infl[dict["mouthOpen"]] = mouthOpen;
      if (dict["mouthO"] !== undefined) infl[dict["mouthO"]] = mouthO;
      if (dict["mouthSmile"] !== undefined) infl[dict["mouthSmile"]] = mouthSmile;
      if (dict["eyeBlink"] !== undefined) infl[dict["eyeBlink"]] = blinkVal;
    }

    if (groupRef.current) {
      groupRef.current.rotation.y = THREE.MathUtils.lerp(
        groupRef.current.rotation.y,
        state.pointer.x * 0.16,
        delta * 4
      );
    }
  });

  return (
    <group ref={groupRef} position={[0, 0.04, 0]}>
      <primitive object={scene} />
    </group>
  );
}

useGLTF.preload("/models/capybara.glb");
