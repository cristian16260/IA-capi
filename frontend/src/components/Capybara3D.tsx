import { useFrame } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";
import type { AvatarAnimationState } from "../types";

interface Capybara3DProps {
  animationState: AvatarAnimationState;
  sampleMouthEnergy: () => number;
}

const PALETTE = {
  furMain: "#c48855",
  furDark: "#8c5b36",
  bellyCream: "#e9cca9",
  snoutMid: "#d9b084",
  noseBrown: "#7b5640",
  blush: "#ea8d87",
  vestNavy: "#273d5e",
  shirtWhite: "#f4f6f9",
  eyeBlack: "#1a110d",
  eyeWhite: "#ffffff",
  mouthInner: "#632624",
  tongue: "#d86b6f",
  smileLine: "#5e3d2b",
};

const TORSO_HEIGHT = 1.14;
const TORSO_SCALE_X = 1.04;
const TORSO_SCALE_Z = 0.88;

/**
 * Smooth plump pear-shaped body radius r(t) for t in [0, 1] (bottom to neck).
 * Peak belly radius ~0.56, tapering cleanly to neck ~0.30.
 */
function bodyRadiusAt(t: number): number {
  const clamped = Math.max(0.001, Math.min(0.999, t));
  const arc = Math.sin(Math.pow(clamped, 0.84) * Math.PI);
  const bellyPlump = 0.32 + 0.17 * Math.exp(-Math.pow((clamped - 0.38) / 0.34, 2));
  const neckBlend = clamped > 0.72 ? 1 - ((clamped - 0.72) / 0.28) * 0.32 : 1;
  return Math.max(0.02, arc * bellyPlump * neckBlend + (clamped > 0.86 ? (clamped - 0.86) * 1.1 : 0));
}

function createTorsoGeometry(): THREE.BufferGeometry {
  const pts: THREE.Vector2[] = [];
  const steps = 32;
  pts.push(new THREE.Vector2(0.001, -TORSO_HEIGHT * 0.5));
  for (let i = 1; i < steps; i++) {
    const t = i / steps;
    const r = bodyRadiusAt(t);
    const y = (t - 0.5) * TORSO_HEIGHT;
    pts.push(new THREE.Vector2(r, y));
  }
  pts.push(new THREE.Vector2(0.28, TORSO_HEIGHT * 0.5));
  pts.push(new THREE.Vector2(0.001, TORSO_HEIGHT * 0.5));

  const geo = new THREE.LatheGeometry(pts, 44);
  geo.scale(TORSO_SCALE_X, 1.0, TORSO_SCALE_Z);
  geo.computeVertexNormals();
  return geo;
}

/**
 * Builds the cream belly patch hugging the exact torso profile (+0.012 outward) so there is zero clipping.
 */
function createBellyPatchGeometry(): THREE.BufferGeometry {
  const geo = new THREE.BufferGeometry();
  const ySteps = 22;
  const thetaSteps = 24;
  const tMin = 0.12;
  const tMax = 0.86;
  const positions: number[] = [];
  const indices: number[] = [];
  const cols = thetaSteps + 1;

  for (let iy = 0; iy <= ySteps; iy++) {
    const s = iy / ySteps;
    const t = tMin + s * (tMax - tMin);
    const y = (t - 0.5) * TORSO_HEIGHT;
    const halfAngle = 0.74 * Math.sin(s * Math.PI);
    const r = bodyRadiusAt(t) + 0.012;

    for (let it = 0; it <= thetaSteps; it++) {
      const u = it / thetaSteps;
      const angle = -halfAngle + u * (halfAngle * 2);
      const x = Math.sin(angle) * r * TORSO_SCALE_X;
      const z = Math.cos(angle) * r * TORSO_SCALE_Z;
      positions.push(x, y, z);
    }
  }

  for (let iy = 0; iy < ySteps; iy++) {
    for (let it = 0; it < thetaSteps; it++) {
      const a = iy * cols + it;
      const b = a + 1;
      const c = a + cols;
      const d = c + 1;
      indices.push(a, b, c, b, d, c);
    }
  }

  geo.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
  geo.setIndex(indices);
  geo.computeVertexNormals();
  return geo;
}

/**
 * Builds a tailored vest shell completely OUTSIDE the torso (+0.014 inner, +0.042 outer)
 * with zero z-fighting and a clean V-neck front opening.
 */
function createTailoredVestGeometry(): THREE.BufferGeometry {
  const geo = new THREE.BufferGeometry();
  const ySteps = 24;
  const thetaSteps = 40;
  const tMin = 0.28;
  const tMax = 0.92;
  const positions: number[] = [];
  const indices: number[] = [];

  const frontGapAt = (s: number): number => 0.72 + Math.pow(s, 1.3) * 0.18;
  const ringCols = thetaSteps + 1;
  const layerVerts = (ySteps + 1) * ringCols;

  for (let layer = 0; layer < 2; layer++) {
    const offset = layer === 0 ? 0.042 : 0.014;
    for (let iy = 0; iy <= ySteps; iy++) {
      const s = iy / ySteps;
      const t = tMin + s * (tMax - tMin);
      const y = (t - 0.5) * TORSO_HEIGHT;
      const rBase = bodyRadiusAt(t) + offset;
      const gap = frontGapAt(s);
      const startAngle = gap;
      const endAngle = Math.PI * 2 - gap;

      for (let it = 0; it <= thetaSteps; it++) {
        const u = it / thetaSteps;
        const angle = startAngle + u * (endAngle - startAngle);
        const x = Math.sin(angle) * rBase * TORSO_SCALE_X;
        const z = Math.cos(angle) * rBase * TORSO_SCALE_Z;
        positions.push(x, y, z);
      }
    }
  }

  for (let iy = 0; iy < ySteps; iy++) {
    for (let it = 0; it < thetaSteps; it++) {
      const a = iy * ringCols + it;
      const b = a + 1;
      const c = a + ringCols;
      const d = c + 1;
      indices.push(a, c, b, b, c, d);
    }
  }

  for (let iy = 0; iy < ySteps; iy++) {
    for (let it = 0; it < thetaSteps; it++) {
      const a = layerVerts + iy * ringCols + it;
      const b = a + 1;
      const c = a + ringCols;
      const d = c + 1;
      indices.push(a, b, c, b, d, c);
    }
  }

  for (let iy = 0; iy < ySteps; iy++) {
    const o0 = iy * ringCols;
    const o1 = (iy + 1) * ringCols;
    const i0 = layerVerts + o0;
    const i1 = layerVerts + o1;
    indices.push(o0, i0, o1, o1, i0, i1);

    const ro0 = iy * ringCols + thetaSteps;
    const ro1 = (iy + 1) * ringCols + thetaSteps;
    const ri0 = layerVerts + ro0;
    const ri1 = layerVerts + ro1;
    indices.push(ro0, ro1, ri0, ro1, ri1, ri0);
  }

  for (let it = 0; it < thetaSteps; it++) {
    const bo0 = it;
    const bo1 = it + 1;
    const bi0 = layerVerts + bo0;
    const bi1 = layerVerts + bo1;
    indices.push(bo0, bo1, bi0, bo1, bi1, bi0);

    const to0 = ySteps * ringCols + it;
    const to1 = to0 + 1;
    const ti0 = layerVerts + to0;
    const ti1 = layerVerts + to1;
    indices.push(to0, ti0, to1, to1, ti0, ti1);
  }

  geo.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
  geo.setIndex(indices);
  geo.computeVertexNormals();
  return geo;
}

/**
 * Builds an organic capybara head with flatter brow, plump cheeks, and subtle snout projection.
 */
function createCapybaraHeadGeometry(): THREE.BufferGeometry {
  const R = 0.48;
  const geo = new THREE.SphereGeometry(R, 48, 36);
  const pos = geo.attributes.position;
  const v = new THREE.Vector3();

  for (let i = 0; i < pos.count; i++) {
    v.fromBufferAttribute(pos, i);
    const nx = v.x / R;
    const ny = v.y / R;
    const nz = v.z / R;

    if (ny > 0.25) {
      v.y -= (ny - 0.25) * 0.075;
      v.x *= 1 - (ny - 0.25) * 0.12;
    } else {
      const lowerWeight = Math.max(0, -ny);
      v.x *= 1 + lowerWeight * 0.16;
    }

    if (nz > 0) {
      const snoutMask = Math.exp(-Math.pow((ny + 0.08) / 0.56, 2)) * Math.exp(-Math.pow(nx / 0.56, 2));
      v.z += snoutMask * nz * 0.14;
    }

    if (nz < 0) {
      v.z *= 0.9;
    }

    v.x *= 1.05;
    v.y *= 0.93;
    pos.setXYZ(i, v.x, v.y, v.z);
  }

  geo.computeVertexNormals();
  return geo;
}

function createTieGeometry(): THREE.BufferGeometry {
  const shape = new THREE.Shape();
  shape.moveTo(-0.04, 0);
  shape.lineTo(0.04, 0);
  shape.lineTo(0.065, -0.25);
  shape.lineTo(0, -0.33);
  shape.lineTo(-0.065, -0.25);
  shape.closePath();

  const geo = new THREE.ExtrudeGeometry(shape, {
    depth: 0.02,
    bevelEnabled: true,
    bevelThickness: 0.01,
    bevelSize: 0.009,
    bevelSegments: 3,
  });
  geo.computeVertexNormals();
  return geo;
}

function createSmileGeometry(): THREE.BufferGeometry {
  const curve = new THREE.CatmullRomCurve3([
    new THREE.Vector3(-0.115, 0.036, -0.025),
    new THREE.Vector3(-0.055, -0.012, 0.024),
    new THREE.Vector3(0, 0.014, 0.034),
    new THREE.Vector3(0.055, -0.012, 0.024),
    new THREE.Vector3(0.115, 0.036, -0.025),
  ]);
  return new THREE.TubeGeometry(curve, 24, 0.0085, 8, false);
}

export function Capybara3D({ animationState, sampleMouthEnergy }: Capybara3DProps) {
  const rootRef = useRef<THREE.Group>(null);
  const bodyGroupRef = useRef<THREE.Group>(null);
  const headGroupRef = useRef<THREE.Group>(null);
  const jawRef = useRef<THREE.Group>(null);
  const smileRef = useRef<THREE.Mesh>(null);
  const mouthCavityRef = useRef<THREE.Mesh>(null);
  const leftArmRef = useRef<THREE.Group>(null);
  const rightArmRef = useRef<THREE.Group>(null);
  const leftEarRef = useRef<THREE.Group>(null);
  const rightEarRef = useRef<THREE.Group>(null);
  const leftEyelidRef = useRef<THREE.Group>(null);
  const rightEyelidRef = useRef<THREE.Group>(null);

  const blinkTimerRef = useRef(0);
  const smoothMouthRef = useRef(0);

  const geometries = useMemo(
    () => ({
      torso: createTorsoGeometry(),
      belly: createBellyPatchGeometry(),
      vest: createTailoredVestGeometry(),
      head: createCapybaraHeadGeometry(),
      tie: createTieGeometry(),
      smile: createSmileGeometry(),
    }),
    []
  );

  const materials = useMemo(
    () => ({
      fur: new THREE.MeshPhysicalMaterial({
        color: PALETTE.furMain,
        roughness: 0.82,
        metalness: 0,
        sheen: 0.45,
        sheenRoughness: 0.75,
        sheenColor: new THREE.Color("#f0caa3"),
      }),
      furDark: new THREE.MeshPhysicalMaterial({
        color: PALETTE.furDark,
        roughness: 0.84,
        metalness: 0,
      }),
      belly: new THREE.MeshPhysicalMaterial({
        color: PALETTE.bellyCream,
        roughness: 0.86,
        metalness: 0,
        sheen: 0.3,
        sheenColor: new THREE.Color("#fff3e2"),
      }),
      snoutMid: new THREE.MeshPhysicalMaterial({
        color: PALETTE.snoutMid,
        roughness: 0.82,
        metalness: 0,
      }),
      nose: new THREE.MeshPhysicalMaterial({
        color: PALETTE.noseBrown,
        roughness: 0.72,
        metalness: 0,
      }),
      blush: new THREE.MeshStandardMaterial({
        color: PALETTE.blush,
        roughness: 0.85,
        transparent: true,
        opacity: 0.45,
      }),
      vest: new THREE.MeshPhysicalMaterial({
        color: PALETTE.vestNavy,
        roughness: 0.88,
        metalness: 0,
        sheen: 0.25,
        sheenColor: new THREE.Color("#6383b3"),
      }),
      shirt: new THREE.MeshStandardMaterial({
        color: PALETTE.shirtWhite,
        roughness: 0.75,
        metalness: 0,
      }),
      eyeBlack: new THREE.MeshStandardMaterial({
        color: PALETTE.eyeBlack,
        roughness: 0.14,
        metalness: 0.12,
      }),
      eyeWhite: new THREE.MeshStandardMaterial({
        color: PALETTE.eyeWhite,
        roughness: 0.3,
      }),
      mouthInner: new THREE.MeshStandardMaterial({
        color: PALETTE.mouthInner,
        roughness: 0.85,
      }),
      tongue: new THREE.MeshStandardMaterial({
        color: PALETTE.tongue,
        roughness: 0.65,
      }),
      smile: new THREE.MeshStandardMaterial({
        color: PALETTE.smileLine,
        roughness: 0.8,
      }),
    }),
    []
  );

  useFrame((state, delta) => {
    const t = state.clock.elapsedTime;
    const pointerX = state.pointer.x;
    const pointerY = state.pointer.y;

    // 1. Clean rotational blink (eyelid hidden behind eye center when open)
    blinkTimerRef.current += delta;
    const cycle = blinkTimerRef.current % 3.6;
    const blinkAmount = cycle > 3.44 ? Math.sin(((cycle - 3.44) / 0.16) * Math.PI) : 0;
    const lidRotX = THREE.MathUtils.lerp(-Math.PI * 0.75, 0.04, blinkAmount);
    if (leftEyelidRef.current) leftEyelidRef.current.rotation.x = lidRotX;
    if (rightEyelidRef.current) rightEyelidRef.current.rotation.x = lidRotX;

    // 2. Smooth Lip-Sync energy
    let targetMouth = sampleMouthEnergy();
    if (animationState === "talking" && targetMouth < 0.06) {
      targetMouth = 0.22 + 0.45 * Math.abs(Math.sin(t * 11) * Math.cos(t * 4.3));
    }
    smoothMouthRef.current = THREE.MathUtils.lerp(smoothMouthRef.current, targetMouth, Math.min(1, delta * 18));
    const mouthOpen = smoothMouthRef.current;

    if (jawRef.current) {
      jawRef.current.rotation.x = mouthOpen * 0.42;
      jawRef.current.position.y = -0.185 - mouthOpen * 0.032;
    }
    if (mouthCavityRef.current) {
      const visible = mouthOpen > 0.04;
      mouthCavityRef.current.visible = visible;
      if (visible) {
        mouthCavityRef.current.scale.set(0.8 + mouthOpen * 0.3, 0.15 + mouthOpen * 0.95, 0.75);
      }
    }
    if (smileRef.current) {
      smileRef.current.scale.y = Math.max(0.25, 1 - mouthOpen * 0.75);
    }

    // 3. Body breathing & state transitions
    const isHappy = animationState === "happy";
    const isTalking = animationState === "talking" || mouthOpen > 0.09;
    const isListening = animationState === "listening";

    if (rootRef.current) {
      const targetBounce = isHappy ? Math.abs(Math.sin(t * 6.5)) * 0.11 : Math.sin(t * 2) * 0.012;
      rootRef.current.position.y = THREE.MathUtils.lerp(rootRef.current.position.y, targetBounce, delta * 8);
      rootRef.current.rotation.y = THREE.MathUtils.lerp(
        rootRef.current.rotation.y,
        pointerX * 0.18 + (isHappy ? Math.sin(t * 4) * 0.08 : Math.sin(t * 0.85) * 0.035),
        delta * 4
      );
    }

    if (bodyGroupRef.current) {
      const breath = 1 + Math.sin(t * 2.2) * 0.015;
      bodyGroupRef.current.scale.set(breath, 1 / Math.sqrt(breath), breath);
    }

    // 4. Head motion
    if (headGroupRef.current) {
      const targetHeadX = isListening
        ? -0.06
        : isTalking
          ? Math.sin(t * 5) * 0.045 - pointerY * 0.08
          : -pointerY * 0.09 + Math.sin(t * 1.4) * 0.02;
      const targetHeadZ = isListening
        ? 0.13
        : isHappy
          ? Math.sin(t * 5.8) * 0.065
          : Math.sin(t * 1.05) * 0.022;
      headGroupRef.current.rotation.x = THREE.MathUtils.lerp(headGroupRef.current.rotation.x, targetHeadX, delta * 6);
      headGroupRef.current.rotation.z = THREE.MathUtils.lerp(headGroupRef.current.rotation.z, targetHeadZ, delta * 6);
    }

    // 5. Ears subtle wiggle
    if (leftEarRef.current && rightEarRef.current) {
      const earWiggle = isListening || isHappy ? Math.sin(t * 7.5) * 0.11 : Math.sin(t * 1.6) * 0.025;
      leftEarRef.current.rotation.z = 0.42 + earWiggle;
      rightEarRef.current.rotation.z = -0.42 - earWiggle;
    }

    // 6. Arms relaxed posture & gestures (anchored cleanly into shoulders)
    if (leftArmRef.current && rightArmRef.current) {
      let leftTargetZ = -0.46 + Math.sin(t * 2) * 0.035;
      let rightTargetZ = 0.46 - Math.sin(t * 2) * 0.035;
      let leftTargetX = 0.06;
      let rightTargetX = 0.06;

      if (isTalking) {
        leftTargetZ = -0.52 + Math.sin(t * 4.6) * 0.14;
        rightTargetZ = 0.52 - Math.cos(t * 4.2) * 0.15;
        leftTargetX = -0.22 + Math.sin(t * 3.4) * 0.12;
        rightTargetX = -0.24 + Math.cos(t * 3.8) * 0.12;
      } else if (isHappy) {
        leftTargetZ = -1.1 + Math.sin(t * 8) * 0.24;
        rightTargetZ = 1.1 - Math.sin(t * 8) * 0.24;
        leftTargetX = -0.18;
        rightTargetX = -0.18;
      } else if (isListening) {
        leftTargetZ = -0.42;
        rightTargetZ = 0.42;
      }

      leftArmRef.current.rotation.z = THREE.MathUtils.lerp(leftArmRef.current.rotation.z, leftTargetZ, delta * 7);
      rightArmRef.current.rotation.z = THREE.MathUtils.lerp(rightArmRef.current.rotation.z, rightTargetZ, delta * 7);
      leftArmRef.current.rotation.x = THREE.MathUtils.lerp(leftArmRef.current.rotation.x, leftTargetX, delta * 7);
      rightArmRef.current.rotation.x = THREE.MathUtils.lerp(rightArmRef.current.rotation.x, rightTargetX, delta * 7);
    }
  });

  return (
    <group ref={rootRef} position={[0, 0, 0]}>
      {/* === LEGS & SOFT FEET === */}
      {([-0.23, 0.23] as const).map((xPos, idx) => (
        <group key={idx} position={[xPos, 0.14, 0.04]}>
          <mesh position={[0, 0.11, -0.02]} material={materials.fur} castShadow>
            <capsuleGeometry args={[0.125, 0.13, 12, 20]} />
          </mesh>
          <mesh position={[0, -0.06, 0.07]} scale={[1.02, 0.52, 1.38]} material={materials.furDark} castShadow>
            <sphereGeometry args={[0.12, 22, 16]} />
          </mesh>
        </group>
      ))}

      {/* === CHUBBY TORSO + CREAM BELLY PATCH + TAILORED VEST + TIE === */}
      <group ref={bodyGroupRef} position={[0, 0.78, 0]}>
        <mesh geometry={geometries.torso} material={materials.fur} castShadow receiveShadow />
        <mesh geometry={geometries.belly} material={materials.belly} receiveShadow />
        <mesh geometry={geometries.vest} material={materials.vest} castShadow receiveShadow />

        {/* Crisp white shirt collar hugging the neck */}
        <group position={[0, 0.46, 0.03]}>
          <mesh rotation={[Math.PI / 2 - 0.15, 0, 0]} scale={[1.0, 0.88, 0.72]} material={materials.shirt}>
            <torusGeometry args={[0.285, 0.048, 16, 36]} />
          </mesh>
          <mesh position={[-0.11, -0.045, 0.25]} rotation={[0.32, 0.24, -0.45]} material={materials.shirt}>
            <boxGeometry args={[0.14, 0.075, 0.03]} />
          </mesh>
          <mesh position={[0.11, -0.045, 0.25]} rotation={[0.32, -0.24, 0.45]} material={materials.shirt}>
            <boxGeometry args={[0.14, 0.075, 0.03]} />
          </mesh>
        </group>

        {/* Sleek Beveled Tie resting cleanly on the front belly */}
        <group position={[0, 0.43, 0.36]} rotation={[-0.36, 0, 0]}>
          <mesh scale={[1.05, 0.92, 0.78]} material={materials.vest}>
            <sphereGeometry args={[0.056, 18, 16]} />
          </mesh>
          <mesh position={[0, -0.01, 0.005]} geometry={geometries.tie} material={materials.vest} castShadow />
        </group>

        {/* Stubby Arms anchored cleanly into the shoulders */}
        <group ref={leftArmRef} position={[-0.36, 0.31, 0.04]}>
          <mesh position={[0, 0, 0]} scale={[1.05, 1.0, 0.95]} material={materials.fur} castShadow>
            <sphereGeometry args={[0.12, 18, 14]} />
          </mesh>
          <mesh position={[-0.03, -0.22, 0.02]} material={materials.fur} castShadow>
            <capsuleGeometry args={[0.112, 0.34, 14, 20]} />
          </mesh>
          <mesh position={[-0.03, -0.41, 0.04]} scale={[0.92, 0.98, 0.88]} material={materials.furDark}>
            <sphereGeometry args={[0.096, 16, 14]} />
          </mesh>
        </group>

        <group ref={rightArmRef} position={[0.36, 0.31, 0.04]}>
          <mesh position={[0, 0, 0]} scale={[1.05, 1.0, 0.95]} material={materials.fur} castShadow>
            <sphereGeometry args={[0.12, 18, 14]} />
          </mesh>
          <mesh position={[0.03, -0.22, 0.02]} material={materials.fur} castShadow>
            <capsuleGeometry args={[0.112, 0.34, 14, 20]} />
          </mesh>
          <mesh position={[0.03, -0.41, 0.04]} scale={[0.92, 0.98, 0.88]} material={materials.furDark}>
            <sphereGeometry args={[0.096, 16, 14]} />
          </mesh>
        </group>
      </group>

      {/* === SCULPTED CAPYBARA HEAD (SURFACE-VERIFIED COORDINATES) === */}
      <group ref={headGroupRef} position={[0, 1.62, 0.03]}>
        <mesh geometry={geometries.head} material={materials.fur} castShadow receiveShadow />

        {/* Subtle rosy cheeks seated cleanly on outer cheek surface */}
        <mesh position={[-0.38, -0.06, 0.31]} rotation={[0, -0.62, 0]} scale={[1.15, 0.82, 0.35]} material={materials.blush}>
          <sphereGeometry args={[0.088, 16, 14]} />
        </mesh>
        <mesh position={[0.38, -0.06, 0.31]} rotation={[0, 0.62, 0]} scale={[1.15, 0.82, 0.35]} material={materials.blush}>
          <sphereGeometry args={[0.088, 16, 14]} />
        </mesh>

        {/* Capybara Rounded Ears */}
        <group ref={leftEarRef} position={[-0.33, 0.34, -0.07]} rotation={[0.15, -0.2, 0.42]}>
          <mesh scale={[0.82, 1.05, 0.48]} material={materials.fur} castShadow>
            <sphereGeometry args={[0.112, 20, 16]} />
          </mesh>
          <mesh position={[0.008, -0.01, 0.035]} scale={[0.55, 0.7, 0.35]} material={materials.nose}>
            <sphereGeometry args={[0.092, 14, 12]} />
          </mesh>
        </group>

        <group ref={rightEarRef} position={[0.33, 0.34, -0.07]} rotation={[0.15, 0.2, -0.42]}>
          <mesh scale={[0.82, 1.05, 0.48]} material={materials.fur} castShadow>
            <sphereGeometry args={[0.112, 20, 16]} />
          </mesh>
          <mesh position={[-0.008, -0.01, 0.035]} scale={[0.55, 0.7, 0.35]} material={materials.nose}>
            <sphereGeometry args={[0.092, 14, 12]} />
          </mesh>
        </group>

        {/* Big Expressive Eyes placed clearly OUTSIDE head surface */}
        {([-0.2, 0.2] as const).map((eyeX, idx) => (
          <group key={idx} position={[eyeX, 0.1, 0.465]} rotation={[0, idx === 0 ? -0.16 : 0.16, 0]}>
            <mesh scale={[1.02, 1.08, 0.65]} material={materials.eyeWhite}>
              <sphereGeometry args={[0.086, 22, 18]} />
            </mesh>
            <mesh position={[0, 0, 0.022]} scale={[0.86, 0.92, 0.68]} material={materials.eyeBlack}>
              <sphereGeometry args={[0.078, 22, 18]} />
            </mesh>
            <mesh position={[0.022, 0.026, 0.068]} material={materials.eyeWhite}>
              <sphereGeometry args={[0.019, 12, 10]} />
            </mesh>
            <mesh position={[-0.016, -0.02, 0.068]} material={materials.eyeWhite}>
              <sphereGeometry args={[0.009, 10, 8]} />
            </mesh>

            {/* Half-sphere eyelid rotated back inside head when open */}
            <group ref={idx === 0 ? leftEyelidRef : rightEyelidRef} rotation={[-Math.PI * 0.75, 0, 0]}>
              <mesh scale={[1.08, 1.12, 0.72]} material={materials.fur}>
                <sphereGeometry args={[0.087, 20, 14, 0, Math.PI * 2, 0, Math.PI * 0.52]} />
              </mesh>
            </group>

            <mesh
              position={[0, 0.125, 0.005]}
              rotation={[0, 0, idx === 0 ? 0.15 : -0.15]}
              scale={[1.25, 0.3, 0.42]}
              material={materials.furDark}
            >
              <sphereGeometry args={[0.052, 14, 10]} />
            </mesh>
          </group>
        ))}

        {/* Wide Capybara Muzzle Pad, Nose & Smile seated proudly OUTSIDE head surface */}
        <group position={[0, -0.06, 0.53]}>
          <mesh position={[0, -0.015, 0.01]} scale={[1.38, 0.92, 0.85]} material={materials.snoutMid}>
            <sphereGeometry args={[0.165, 26, 20]} />
          </mesh>

          <mesh position={[0, 0.075, 0.115]} scale={[1.25, 0.72, 0.65]} material={materials.nose}>
            <sphereGeometry args={[0.102, 22, 18]} />
          </mesh>

          <mesh position={[-0.046, 0.065, 0.172]} rotation={[0, 0, 0.35]} scale={[0.9, 0.55, 0.45]} material={materials.eyeBlack}>
            <sphereGeometry args={[0.021, 12, 10]} />
          </mesh>
          <mesh position={[0.046, 0.065, 0.172]} rotation={[0, 0, -0.35]} scale={[0.9, 0.55, 0.45]} material={materials.eyeBlack}>
            <sphereGeometry args={[0.021, 12, 10]} />
          </mesh>

          <mesh ref={smileRef} position={[0, -0.072, 0.132]} geometry={geometries.smile} material={materials.smile} />
        </group>

        {/* Mouth cavity (hidden unless speaking) */}
        <mesh
          ref={mouthCavityRef}
          visible={false}
          position={[0, -0.165, 0.6]}
          scale={[0.8, 0.15, 0.55]}
          material={materials.mouthInner}
        >
          <sphereGeometry args={[0.09, 18, 14]} />
        </mesh>

        {/* Articulated Lower Jaw */}
        <group ref={jawRef} position={[0, -0.185, 0.54]}>
          <mesh scale={[1.05, 0.45, 0.78]} material={materials.snoutMid}>
            <sphereGeometry args={[0.125, 22, 16]} />
          </mesh>
          <mesh position={[0, 0.025, 0.04]} scale={[0.75, 0.28, 0.7]} material={materials.tongue}>
            <sphereGeometry args={[0.054, 14, 12]} />
          </mesh>
        </group>
      </group>
    </group>
  );
}
