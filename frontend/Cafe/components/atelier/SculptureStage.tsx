"use client";

// 1つの造形物を台座に乗せて、ぐるぐる回して眺められる舞台。
// breaking が true になると砕け散り、終わったら onBroken を1回だけ呼ぶ。

import { useEffect, useMemo, useRef } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { OrbitControls } from "@react-three/drei";
import * as THREE from "three";
import type { SculptureParams } from "../../lib/atelierApi";
import { buildSculpture, mulberry32, shatter, type BuiltSculpture } from "./sculptureGeometry";

type Props = {
  params: SculptureParams;
  seed: number;
  breaking?: boolean;
  burnAll?: boolean; // 欠片も残さず燃やすとき(破片が灰色に焼けて消える)
  onBroken?: () => void;
};

const BREAK_SECONDS = 2.4;

function SculptureMesh({ built }: { built: BuiltSculpture }) {
  const group = useRef<THREE.Group>(null);
  useFrame(({ clock }) => {
    const g = group.current;
    if (!g) return;
    const t = clock.getElapsedTime();
    g.position.y = Math.sin(t * 1.2) * built.float;
    g.position.x = built.tremble ? (Math.sin(t * 37) + Math.sin(t * 23)) * built.tremble : 0;
  });
  return (
    <group ref={group}>
      <mesh geometry={built.geometry}>
        <meshStandardMaterial vertexColors {...built.material} />
      </mesh>
      {built.satellite ? (
        <mesh position={built.satellite.position}>
          <icosahedronGeometry args={[built.satellite.radius, 3]} />
          <meshStandardMaterial color={built.satellite.color} roughness={0.6} />
        </mesh>
      ) : null}
    </group>
  );
}

function Shards({
  built,
  seed,
  burnAll,
  onDone,
}: {
  built: BuiltSculpture;
  seed: number;
  burnAll: boolean;
  onDone?: () => void;
}) {
  const shards = useMemo(() => shatter(built.geometry, seed), [built, seed]);
  const refs = useRef<(THREE.Mesh | null)[]>([]);
  const started = useRef<number | null>(null);
  const done = useRef(false);

  // 破片ごとの飛び方(外側へ・少し上へ)と回転
  const motion = useMemo(() => {
    const rng = mulberry32(seed + 7);
    return shards.map((s) => {
      const dir = new THREE.Vector3(s.center.x, 0, s.center.z).normalize();
      return {
        velocity: new THREE.Vector3(
          dir.x * (0.6 + rng() * 1.2),
          0.8 + rng() * 1.6,
          dir.z * (0.6 + rng() * 1.2)
        ),
        spin: new THREE.Vector3(rng() * 6 - 3, rng() * 6 - 3, rng() * 6 - 3),
      };
    });
  }, [shards, seed]);

  useEffect(() => () => shards.forEach((s) => s.geometry.dispose()), [shards]);

  useFrame(({ clock }) => {
    if (started.current === null) started.current = clock.getElapsedTime();
    const t = clock.getElapsedTime() - started.current;
    const fade = Math.max(0, 1 - t / BREAK_SECONDS);
    shards.forEach((s, i) => {
      const mesh = refs.current[i];
      if (!mesh) return;
      const m = motion[i];
      mesh.position.set(
        s.center.x + m.velocity.x * t,
        Math.max(-0.9, s.center.y + m.velocity.y * t - 2.2 * t * t),
        s.center.z + m.velocity.z * t
      );
      mesh.rotation.set(m.spin.x * t, m.spin.y * t, m.spin.z * t);
      mesh.scale.setScalar(0.2 + 0.8 * fade);
      const mat = mesh.material as THREE.MeshStandardMaterial;
      mat.opacity = fade;
      if (burnAll) mat.color.setScalar(0.3 + 0.7 * fade); // 焼けて灰色になっていく
    });
    if (t >= BREAK_SECONDS && !done.current) {
      done.current = true;
      onDone?.();
    }
  });

  return (
    <group>
      {shards.map((s, i) => (
        <mesh
          key={i}
          geometry={s.geometry}
          ref={(el) => {
            refs.current[i] = el;
          }}
        >
          <meshStandardMaterial vertexColors transparent roughness={built.material.roughness} />
        </mesh>
      ))}
    </group>
  );
}

// 縦長の画面(スマホ)では横がはみ出しやすいので、画面の縦横比に合わせてカメラを引く
function CameraFit({ distance, centerY }: { distance: number; centerY: number }) {
  const camera = useThree((state) => state.camera);
  const aspect = useThree((state) => state.size.width / Math.max(1, state.size.height));
  useEffect(() => {
    const d = distance / Math.min(1, aspect);
    camera.position.set(0, centerY + d * 0.22, d);
    camera.updateProjectionMatrix();
  }, [camera, aspect, distance, centerY]);
  return null;
}

function Pedestal() {
  return (
    <group>
      <mesh position={[0, -0.45, 0]}>
        <cylinderGeometry args={[0.95, 1.05, 0.9, 48]} />
        <meshStandardMaterial color="#2b2622" roughness={0.9} />
      </mesh>
      <mesh position={[0, -0.01, 0]}>
        <cylinderGeometry args={[1.0, 1.0, 0.04, 48]} />
        <meshStandardMaterial color="#3a332d" roughness={0.7} />
      </mesh>
    </group>
  );
}

export default function SculptureStage({ params, seed, breaking = false, burnAll = false, onBroken }: Props) {
  const built = useMemo(() => buildSculpture(params, seed), [params, seed]);
  useEffect(() => () => built.geometry.dispose(), [built]);

  const centerY = built.height * 0.5;
  // 大きい作品ほどカメラを引く(画面からはみ出さないように)
  const distance = Math.max(3.6, Math.max(built.height, built.radius * 2) * 1.9);

  return (
    <Canvas
      camera={{ position: [0, centerY + distance * 0.22, distance], fov: 40 }}
      dpr={[1, 2]}
      gl={{ antialias: true }}
      style={{ touchAction: "none" }}
    >
      <color attach="background" args={["#16120f"]} />
      <fog attach="fog" args={["#16120f", distance * 2 + 2, distance * 2 + 10]} />
      <ambientLight intensity={0.35} />
      <spotLight position={[0, 5, 1.5]} angle={0.5} penumbra={0.7} intensity={40} color="#fff3e0" />
      <directionalLight position={[-3, 2, -2]} intensity={0.6} color="#9fb4ff" />
      <CameraFit distance={distance} centerY={centerY} />
      <Pedestal />
      {breaking ? (
        <Shards built={built} seed={seed} burnAll={burnAll} onDone={onBroken} />
      ) : (
        <SculptureMesh built={built} />
      )}
      <OrbitControls
        target={[0, centerY, 0]}
        enablePan={false}
        minDistance={2}
        maxDistance={distance * 3}
        maxPolarAngle={Math.PI * 0.62}
        autoRotate={!breaking}
        autoRotateSpeed={0.6}
      />
    </Canvas>
  );
}
