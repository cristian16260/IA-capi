import { ContactShadows, Environment, Lightformer, OrbitControls } from "@react-three/drei";
import { Canvas } from "@react-three/fiber";
import { Suspense } from "react";
import * as THREE from "three";
import type { AvatarAnimationState } from "../types";
import { CapybaraGlb } from "./CapybaraGlb";

interface Stage3DProps {
  animationState: AvatarAnimationState;
  sampleMouthEnergy: () => number;
  onCelebrationEnd?: () => void;
}

/** Three-point studio built from local softboxes: no HDR download, works offline. */
function StudioLights() {
  return (
    <>
      <directionalLight
        position={[-1.8, 3.4, 5]}
        intensity={1.0}
        color="#fffaf3"
        castShadow
        shadow-mapSize={[2048, 2048]}
        shadow-bias={-0.0004}
        shadow-normalBias={0.02}
        shadow-radius={12}
        shadow-intensity={0.55}
        shadow-camera-left={-1.4}
        shadow-camera-right={1.4}
        shadow-camera-top={2.2}
        shadow-camera-bottom={-1.2}
      />
      <directionalLight position={[3.2, 2.6, -3]} intensity={1.3} color="#fff0dc" />
      <Environment resolution={256} environmentIntensity={1.05}>
        <color attach="background" args={["#cfd0d4"]} />
        <Lightformer form="rect" intensity={3.2} color="#fff6ea" position={[-3, 3, 4]} scale={[3, 3, 1]} />
        <Lightformer form="rect" intensity={1.3} color="#dfeaff" position={[4, 1.5, 3]} scale={[2.5, 4, 1]} />
        <Lightformer form="rect" intensity={2.2} color="#ffffff" position={[0, 5, -1]} rotation-x={Math.PI / 2} scale={[5, 4, 1]} />
      </Environment>
    </>
  );
}

function Podium() {
  return (
    <group>
      <mesh position={[0, -0.05, 0]} receiveShadow>
        <cylinderGeometry args={[0.72, 0.75, 0.1, 96]} />
        <meshStandardMaterial color="#fffaf2" roughness={0.75} />
      </mesh>
      <mesh position={[0, -0.13, 0]} receiveShadow>
        <cylinderGeometry args={[0.86, 0.89, 0.07, 96]} />
        <meshStandardMaterial color="#e6d8c4" roughness={0.8} />
      </mesh>
      <ContactShadows position={[0, 0.003, 0]} opacity={0.45} scale={1.8} blur={2.2} far={0.8} color="#5a3a22" />
    </group>
  );
}

export function Stage3D({ animationState, sampleMouthEnergy, onCelebrationEnd }: Stage3DProps) {
  return (
    <Canvas
      shadows
      dpr={[1, 2]}
      // Neutral keeps the brand colours; the default ACES curve washes out the fur
      gl={{ alpha: true, antialias: true, toneMapping: THREE.NeutralToneMapping }}
      camera={{ position: [0, 1.24, 4.35], fov: 36 }}
      style={{ width: "100%", height: "100%" }}
    >
      <Suspense fallback={null}>
        <StudioLights />
        <CapybaraGlb
          animationState={animationState}
          sampleMouthEnergy={sampleMouthEnergy}
          onCelebrationEnd={onCelebrationEnd}
        />
        <Podium />
      </Suspense>

      <OrbitControls
        target={[0, 0.98, 0]}
        enablePan={false}
        minDistance={2.2}
        maxDistance={5.5}
        minPolarAngle={Math.PI / 3.3}
        maxPolarAngle={Math.PI / 1.95}
      />
    </Canvas>
  );
}
