import { useFrame, useLoader } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";
import type { AvatarAnimationState } from "../types";

interface Capybara25DProps {
  animationState: AvatarAnimationState;
  sampleMouthEnergy: () => number;
}

const IMG_W = 864;
const IMG_H = 1152;
const PLANE_H = 2.88;
const PLANE_W = PLANE_H * (IMG_W / IMG_H); // 2.16

const pxToX = (px: number) => (px / IMG_W - 0.5) * PLANE_W;
const pxToY = (py: number) => (0.5 - py / IMG_H) * PLANE_H;
const pxToW = (pw: number) => (pw / IMG_W) * PLANE_W;
const pxToH = (ph: number) => (ph / IMG_H) * PLANE_H;

function smoothstep(edge0: number, edge1: number, x: number): number {
  const t = Math.max(0, Math.min(1, (x - edge0) / (edge1 - edge0)));
  return t * t * (3 - 2 * t);
}

export function Capybara25D({ animationState, sampleMouthEnergy }: Capybara25DProps) {
  const rootRef = useRef<THREE.Group>(null);
  const faceLayerRef = useRef<THREE.Group>(null);
  const meshRef = useRef<THREE.Mesh>(null);
  const leftLidRef = useRef<THREE.Mesh>(null);
  const rightLidRef = useRef<THREE.Mesh>(null);
  const mouthCavityRef = useRef<THREE.Group>(null);
  const chinRef = useRef<THREE.Mesh>(null);

  const blinkTimerRef = useRef(0);
  const smoothMouthRef = useRef(0);

  const [bodyTex, chinTex, leftLidTex, rightLidTex] = useLoader(THREE.TextureLoader, [
    "/assets/capybara-25d.png",
    "/assets/capybara-chin.png",
    "/assets/capybara-eyelid-l.png",
    "/assets/capybara-eyelid-r.png",
  ]);

  useMemo(() => {
    for (const tex of [bodyTex, chinTex, leftLidTex, rightLidTex]) {
      tex.colorSpace = THREE.SRGBColorSpace;
      tex.needsUpdate = true;
    }
  }, [bodyTex, chinTex, leftLidTex, rightLidTex]);

  const { geometry, basePositions, uvs } = useMemo(() => {
    const geo = new THREE.PlaneGeometry(PLANE_W, PLANE_H, 44, 56);
    const posAttr = geo.attributes.position as THREE.BufferAttribute;
    const uvAttr = geo.attributes.uv as THREE.BufferAttribute;
    const base = new Float32Array(posAttr.array.length);
    base.set(posAttr.array as Float32Array);
    const uvCopy = new Float32Array(uvAttr.array.length);
    uvCopy.set(uvAttr.array as Float32Array);
    return { geometry: geo, basePositions: base, uvs: uvCopy };
  }, []);

  const layout = useMemo(() => {
    return {
      leftEyeTopX: pxToX(338),
      leftEyeTopY: pxToY(273),
      leftEyeW: pxToW(72),
      leftEyeH: pxToH(68),

      rightEyeTopX: pxToX(530),
      rightEyeTopY: pxToY(273),
      rightEyeW: pxToW(72),
      rightEyeH: pxToH(68),

      mouthX: pxToX(432),
      mouthY: pxToY(450),
      mouthW: pxToW(98),
      mouthH: pxToH(40),

      chinX: pxToX(432),
      chinY: pxToY(476),
      chinW: pxToW(176),
      chinH: pxToH(60),
    };
  }, []);

  useFrame((state, delta) => {
    const t = state.clock.elapsedTime;
    const pointerX = state.pointer.x;
    const pointerY = state.pointer.y;

    const isHappy = animationState === "happy";
    const isListening = animationState === "listening";

    // 1. Blink timing (~3.5s cycle)
    blinkTimerRef.current += delta;
    const cycle = blinkTimerRef.current % 3.5;
    const blinkAmount = cycle > 3.34 ? Math.sin(((cycle - 3.34) / 0.16) * Math.PI) : 0;

    if (leftLidRef.current && rightLidRef.current) {
      const active = blinkAmount > 0.03;
      leftLidRef.current.visible = active;
      rightLidRef.current.visible = active;
      if (active) {
        const sy = Math.max(0.05, blinkAmount);
        leftLidRef.current.scale.set(1, sy, 1);
        rightLidRef.current.scale.set(1, sy, 1);
        // Anchor at top of eye so eyelid sweeps downward naturally
        leftLidRef.current.position.y = layout.leftEyeTopY - 0.25 - (layout.leftEyeH * sy) / 2;
        rightLidRef.current.position.y = layout.rightEyeTopY - 0.25 - (layout.rightEyeH * sy) / 2;
      }
    }

    // 2. Real-time Lip-Sync energy
    let targetMouth = sampleMouthEnergy();
    if (animationState === "talking" && targetMouth < 0.06) {
      targetMouth = 0.24 + 0.48 * Math.abs(Math.sin(t * 11.2) * Math.cos(t * 4.4));
    }
    smoothMouthRef.current = THREE.MathUtils.lerp(smoothMouthRef.current, targetMouth, Math.min(1, delta * 20));
    const mouthOpen = smoothMouthRef.current;
    const isTalking = animationState === "talking" || mouthOpen > 0.08;

    const jawDrop = mouthOpen * pxToH(34);
    if (chinRef.current) {
      chinRef.current.position.y = layout.chinY - 0.25 - jawDrop;
    }
    if (mouthCavityRef.current) {
      const openVisible = mouthOpen > 0.03;
      mouthCavityRef.current.visible = openVisible;
      if (openVisible) {
        mouthCavityRef.current.position.y = layout.mouthY - 0.25 - jawDrop * 0.42;
        mouthCavityRef.current.scale.set(0.75 + mouthOpen * 0.35, 0.22 + mouthOpen * 0.95, 1);
      }
    }

    // 3. Whole-character 2.5D parallax & happy bounce
    if (rootRef.current) {
      const targetBounce = isHappy ? Math.abs(Math.sin(t * 6.8)) * 0.085 : Math.sin(t * 1.9) * 0.008;
      rootRef.current.position.y = THREE.MathUtils.lerp(rootRef.current.position.y, 1.18 + targetBounce, delta * 8);
      rootRef.current.rotation.y = THREE.MathUtils.lerp(
        rootRef.current.rotation.y,
        pointerX * 0.16 + (isHappy ? Math.sin(t * 4.2) * 0.06 : 0),
        delta * 5
      );
      rootRef.current.rotation.x = THREE.MathUtils.lerp(rootRef.current.rotation.x, -pointerY * 0.07, delta * 5);
    }

    // 4. Head tilt & nod shared between upper-body vertices and face overlay group
    const headShiftX = isListening
      ? -0.024
      : isHappy
        ? Math.sin(t * 5.8) * 0.028
        : isTalking
          ? Math.sin(t * 3.1) * 0.012
          : Math.sin(t * 1.1) * 0.006;
    const headShiftY = isTalking
      ? Math.sin(t * 5.6) * 0.014
      : isHappy
        ? Math.abs(Math.sin(t * 6.8)) * 0.015
        : Math.sin(t * 2.1) * 0.006;
    const headTiltZ = isListening ? 0.055 : isHappy ? Math.sin(t * 5.8) * 0.035 : Math.sin(t * 1.05) * 0.01;

    if (faceLayerRef.current) {
      faceLayerRef.current.position.x = THREE.MathUtils.lerp(faceLayerRef.current.position.x, headShiftX, delta * 8);
      faceLayerRef.current.position.y = THREE.MathUtils.lerp(faceLayerRef.current.position.y, headShiftY, delta * 8);
      faceLayerRef.current.rotation.z = THREE.MathUtils.lerp(faceLayerRef.current.rotation.z, headTiltZ, delta * 8);
    }

    // 5. Live2D-style smooth vertex deformation (breathing, ears, arms, head sway)
    if (meshRef.current) {
      const posAttr = geometry.attributes.position as THREE.BufferAttribute;
      const arr = posAttr.array as Float32Array;

      const breath = Math.sin(t * 2.1) * 0.014;
      const armWaveL = isHappy
        ? Math.sin(t * 8.2) * 0.065 + 0.05
        : isTalking
          ? Math.sin(t * 4.8) * 0.028 + 0.015
          : Math.sin(t * 2.1) * 0.006;
      const armWaveR = isHappy
        ? -Math.sin(t * 8.2) * 0.065 + 0.05
        : isTalking
          ? Math.cos(t * 4.4) * 0.028 + 0.015
          : Math.sin(t * 2.1) * 0.006;
      const earLift = isListening || isHappy ? Math.sin(t * 7.5) * 0.014 + 0.01 : Math.sin(t * 1.7) * 0.004;

      for (let i = 0; i < posAttr.count; i++) {
        const i3 = i * 3;
        const i2 = i * 2;
        const bx = basePositions[i3];
        const by = basePositions[i3 + 1];
        const bz = basePositions[i3 + 2];
        const u = uvs[i2];
        const v = uvs[i2 + 1]; // 0 = bottom, 1 = top

        // Keep feet firmly planted on ground (v < 0.16)
        const footAnchor = smoothstep(0.14, 0.25, v);

        // Belly breathing expansion (center torso u ~ 0.5, v ~ 0.38)
        const bellyW =
          Math.exp(-Math.pow((u - 0.5) / 0.22, 2)) *
          Math.exp(-Math.pow((v - 0.39) / 0.16, 2));

        // Head & face weight (above collar v > 0.58)
        const headW = smoothstep(0.56, 0.7, v);

        // Left & right arm regions (outer edges in mid-torso)
        const leftArmW = (1 - smoothstep(0.22, 0.34, u)) * smoothstep(0.32, 0.42, v) * (1 - smoothstep(0.54, 0.62, v));
        const rightArmW = smoothstep(0.66, 0.78, u) * smoothstep(0.32, 0.42, v) * (1 - smoothstep(0.54, 0.62, v));

        // Ear tips (high left & right)
        const earW = smoothstep(0.75, 0.83, v) * (1 - Math.exp(-Math.pow((u - 0.5) / 0.12, 2)));

        // Subtle 2.5D Z-depth relief (max +0.035 at face center)
        const zDepth =
          (bellyW * 0.03 + Math.exp(-Math.pow((u - 0.5) / 0.22, 2)) * headW * 0.035) * footAnchor;

        // Rotate head slightly around neck pivot (by ~ 0.25)
        const rx = bx * Math.cos(headTiltZ * headW) - (by - 0.25) * Math.sin(headTiltZ * headW);
        const ry = bx * Math.sin(headTiltZ * headW) + (by - 0.25) * Math.cos(headTiltZ * headW) + 0.25;

        arr[i3] = rx + (bx * breath * bellyW * 1.4) + headShiftX * headW;
        arr[i3 + 1] =
          ry +
          (breath * 0.6 * footAnchor) +
          headShiftY * headW +
          leftArmW * armWaveL +
          rightArmW * armWaveR +
          earW * earLift;
        arr[i3 + 2] = bz + zDepth;
      }

      posAttr.needsUpdate = true;
    }
  });

  return (
    <group ref={rootRef} position={[0, 1.18, 0]}>
      {/* Base 2.5D Animated Mesh */}
      <mesh ref={meshRef} geometry={geometry}>
        <meshBasicMaterial map={bodyTex} transparent alphaTest={0.02} side={THREE.DoubleSide} />
      </mesh>

      {/* Facial animation overlays synced to the exact same neck pivot (0, 0.25, 0) */}
      <group position={[0, 0.25, 0]}>
        <group ref={faceLayerRef}>
          {/* Left & Right Blinked Eyelids */}
          <mesh
            ref={leftLidRef}
            visible={false}
            position={[layout.leftEyeTopX, layout.leftEyeTopY - 0.25 - layout.leftEyeH / 2, 0.052]}
          >
            <planeGeometry args={[layout.leftEyeW, layout.leftEyeH]} />
            <meshBasicMaterial map={leftLidTex} transparent />
          </mesh>

          <mesh
            ref={rightLidRef}
            visible={false}
            position={[layout.rightEyeTopX, layout.rightEyeTopY - 0.25 - layout.rightEyeH / 2, 0.052]}
          >
            <planeGeometry args={[layout.rightEyeW, layout.rightEyeH]} />
            <meshBasicMaterial map={rightLidTex} transparent />
          </mesh>

          {/* Mouth Interior Cavity + Tongue (exposed when chin drops during speech) */}
          <group ref={mouthCavityRef} visible={false} position={[layout.mouthX, layout.mouthY - 0.25, 0.048]}>
            <mesh scale={[1, 0.72, 1]}>
              <circleGeometry args={[layout.mouthW * 0.48, 28]} />
              <meshBasicMaterial color="#4a1d1b" />
            </mesh>
            <mesh position={[0, -layout.mouthH * 0.16, 0.002]} scale={[1.1, 0.55, 1]}>
              <circleGeometry args={[layout.mouthW * 0.28, 24]} />
              <meshBasicMaterial color="#d46a6e" />
            </mesh>
          </group>

          {/* Feathered Lower Lip & Chin Sprite (slides down smoothly with mouthEnergy) */}
          <mesh ref={chinRef} position={[layout.chinX, layout.chinY - 0.25, 0.056]}>
            <planeGeometry args={[layout.chinW, layout.chinH]} />
            <meshBasicMaterial map={chinTex} transparent />
          </mesh>
        </group>
      </group>
    </group>
  );
}
