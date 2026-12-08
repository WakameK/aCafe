// 展示室の一覧用に、造形物を小さな画像にする。
// 作品ごとに WebGL の画面を作るとブラウザの上限(16個ほど)を超えるので、
// 1つの描画器を使い回して画像(data URL)にしてから並べる。

import * as THREE from "three";
import type { Sculpture } from "../../lib/atelierApi";
import { buildSculpture } from "./sculptureGeometry";

const SIZE = 320;
const cache = new Map<string, string>();

let renderer: THREE.WebGLRenderer | null = null;
let scene: THREE.Scene | null = null;
let camera: THREE.PerspectiveCamera | null = null;

function setup() {
  if (renderer) return;
  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(1);
  renderer.setSize(SIZE, SIZE, false);
  scene = new THREE.Scene();
  camera = new THREE.PerspectiveCamera(36, 1, 0.1, 50);
  scene.add(new THREE.AmbientLight(0xffffff, 0.45));
  const spot = new THREE.SpotLight(0xfff3e0, 40, 0, 0.6, 0.7);
  spot.position.set(0, 5, 2);
  scene.add(spot);
  const rim = new THREE.DirectionalLight(0x9fb4ff, 0.6);
  rim.position.set(-3, 2, -2);
  scene.add(rim);
}

function keyOf(s: Sculpture) {
  return `${s.id}:${s.seed}`;
}

export function renderThumbnail(s: Sculpture): string {
  const key = keyOf(s);
  const hit = cache.get(key);
  if (hit) return hit;

  setup();
  const built = buildSculpture(s.params, s.seed, 16); // 一覧用は少し粗くて十分
  const material = new THREE.MeshStandardMaterial({
    vertexColors: true,
    roughness: built.material.roughness,
    metalness: built.material.metalness,
    emissive: new THREE.Color(built.material.emissive),
    emissiveIntensity: built.material.emissiveIntensity,
  });
  const mesh = new THREE.Mesh(built.geometry, material);
  mesh.rotation.y = 0.6;
  scene!.add(mesh);

  const extra: THREE.Mesh[] = [];
  if (built.satellite) {
    const sat = new THREE.Mesh(
      new THREE.IcosahedronGeometry(built.satellite.radius, 2),
      new THREE.MeshStandardMaterial({ color: built.satellite.color, roughness: 0.6 })
    );
    sat.position.set(...built.satellite.position);
    scene!.add(sat);
    extra.push(sat);
  }

  const cy = built.height / 2;
  const dist = Math.max(3.2, Math.max(built.height, built.radius * 2) * 2.1);
  camera!.position.set(0, cy + dist * 0.2, dist);
  camera!.lookAt(0, cy, 0);
  renderer!.render(scene!, camera!);
  const url = renderer!.domElement.toDataURL("image/png");

  scene!.remove(mesh);
  built.geometry.dispose();
  material.dispose();
  extra.forEach((m) => {
    scene!.remove(m);
    m.geometry.dispose();
    (m.material as THREE.Material).dispose();
  });

  cache.set(key, url);
  return url;
}
