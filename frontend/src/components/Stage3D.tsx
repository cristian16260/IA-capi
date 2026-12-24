import { ContactShadows, Environment, OrbitControls } from "@react-three/drei";
import { Canvas } from "@react-three/fiber";
import { Suspense } from "react";
import type { AvatarAnimationState } from "../types";
import { Capybara25D } from "./Capybara25D";
import { CapybaraGlb } from "./CapybaraGlb";

export type AvatarMode = "3d" | "25d";

interface Stage3DProps {
  mode: AvatarMode;
  animationState: AvatarAnimationState;
  sampleMouthEnergy: () => number;
}

export function Stage3D({ mode, animationState, sampleMouthEnergy }: Stage3DProps) {
  const is25D = mode === "25d";

  return (
    <Canvas
      shadows
      dpr={[1, 2]}
      camera={{ position: [0, 1.24, is25D ? 4.2 : 4.35], fov: 36 }}
      style={{ width: "100%", height: "100%" }}
    >
      <color attach="background" args={["#edf1f6"]} />
      <ambientLight intensity={0.95} />
      <directionalLight
        position={[3, 5, 4.5]}
        intensity={1.05}
        castShadow
        shadow-mapSize-width={1024}
        shadow-mapSize-height={1024}
      />
      <directionalLight position={[-3.5, 2.5, 2.5]} intensity={0.48} color="#fff7ed" />
      <directionalLight position={[0, 2, -4]} intensity={0.35} color="#dbeafe" />

      <Suspense fallback={null}>
        {is25D ? (
          <Capybara25D animationState={animationState} sampleMouthEnergy={sampleMouthEnergy} />
        ) : (
          <CapybaraGlb animationState={animationState} sampleMouthEnergy={sampleMouthEnergy} />
        )}
      </Suspense>

      {!is25D && (
        <>
          <ContactShadows position={[0, 0.005, 0]} opacity={0.28} scale={4.2} blur={2.4} far={2.2} />
          <Environment preset="apartment" environmentIntensity={0.5} />
        </>
      )}

      <OrbitControls
        target={[0, 1.02, 0]}
        enablePan={false}
        minDistance={2.5}
        maxDistance={5.5}
        minAzimuthAngle={is25D ? -Math.PI / 8 : -Infinity}
        maxAzimuthAngle={is25D ? Math.PI / 8 : Infinity}
        minPolarAngle={is25D ? Math.PI / 2.3 : Math.PI / 3.3}
        maxPolarAngle={is25D ? Math.PI / 1.85 : Math.PI / 1.95}
      />
    </Canvas>
  );
}
