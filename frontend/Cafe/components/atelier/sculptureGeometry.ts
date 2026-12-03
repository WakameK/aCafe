// params と seed から造形物の形を組み立てる。
// 同じ params + seed なら、いつ・どのブラウザで作っても同じ形になる(サーバーは形を保存しない)。
//
//   悲しみ   → 下に垂れて、裾が重く広がる
//   怒り     → 棘が突き出る、ざらついた質感
//   不安     → ねじれる(表示中は細かく震える)
//   寂しさ   → 細く伸びて、小さな欠片がひとつ離れて浮かぶ
//   喜び     → 上に伸びてふくらむ、ほのかに光る
//   安らぎ   → 表面がなめらかになる
//   arousal  → 表面の波の強さ
//   intensity→ 大きさ

import * as THREE from "three";
import { SimplexNoise } from "three/examples/jsm/math/SimplexNoise.js";
import { mergeVertices } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import type { SculptureParams } from "../../lib/atelierApi";

export type BuiltSculpture = {
  geometry: THREE.BufferGeometry;
  material: {
    roughness: number;
    metalness: number;
    emissive: string;
    emissiveIntensity: number;
  };
  satellite: { position: [number, number, number]; radius: number; color: string } | null;
  height: number;
  radius: number; // 横方向にいちばん張り出しているところ(カメラの距離合わせに使う)
  tremble: number; // 表示中の震えの強さ(不安)
  float: number; // ふわふわ浮く強さ(喜び)
};

export function mulberry32(seed: number) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function e(params: SculptureParams, key: keyof SculptureParams["emotions"]) {
  return Math.max(0, Math.min(1, params.emotions?.[key] ?? 0));
}

function lerpColors(colors: THREE.Color[], t: number, out: THREE.Color) {
  if (colors.length === 1) return out.copy(colors[0]);
  const x = Math.max(0, Math.min(0.9999, t)) * (colors.length - 1);
  const i = Math.floor(x);
  return out.copy(colors[i]).lerp(colors[i + 1], x - i);
}

export function buildSculpture(params: SculptureParams, seed: number, detail = 28): BuiltSculpture {
  const rng = mulberry32(seed);
  const noise = new SimplexNoise({ random: rng });
  const o1 = rng() * 100;
  const o2 = rng() * 100;
  const o3 = rng() * 100;

  const sadness = e(params, "sadness");
  const anger = e(params, "anger");
  const anxiety = e(params, "anxiety");
  const loneliness = e(params, "loneliness");
  const joy = e(params, "joy");
  const calm = e(params, "calm");
  const arousal = Math.max(0, Math.min(1, params.arousal ?? 0.4));
  const intensity = Math.max(0, Math.min(1, params.intensity ?? 0.5));

  const amp = (0.06 + arousal * 0.26) * (1 - calm * 0.6);
  const freq = 1.1 + arousal * 1.8;
  const twist = anxiety * 2.6 * (rng() < 0.5 ? -1 : 1);
  const scale = 0.75 + intensity * 0.5;

  // 頂点を共有した球から始める(法線がなめらかになるように)
  let geometry: THREE.BufferGeometry = new THREE.IcosahedronGeometry(1, detail);
  geometry.deleteAttribute("normal");
  geometry.deleteAttribute("uv");
  geometry = mergeVertices(geometry);

  const pos = geometry.getAttribute("position") as THREE.BufferAttribute;
  const n = new THREE.Vector3();
  const p = new THREE.Vector3();

  for (let i = 0; i < pos.count; i++) {
    n.fromBufferAttribute(pos, i).normalize();

    let r = 1;
    r += noise.noise3d(n.x * freq + o1, n.y * freq + o1, n.z * freq + o1) * amp;
    // 喜び: 大きくゆるやかなふくらみ
    r += joy * 0.18 * Math.max(0, noise.noise3d(n.x * 0.8 + o2, n.y * 0.8 + o2, n.z * 0.8 + o2));
    // 怒り: 棘
    const s = noise.noise3d(n.x * 3.4 + o3, n.y * 3.4 + o3, n.z * 3.4 + o3);
    if (s > 0.3) r += anger * Math.pow(s - 0.3, 1.4) * 2.4;

    p.copy(n).multiplyScalar(r);

    // 寂しさ: 細く、喜び: 上に伸びる
    const slim = 1 - loneliness * 0.32;
    p.x *= slim;
    p.z *= slim;
    p.y *= 1 + joy * 0.45 + loneliness * 0.35;

    // 悲しみ: 上が沈み、裾が重く広がる
    const below = (1 - n.y) / 2; // 0(上) 〜 1(下)
    const widen = 1 + sadness * 0.85 * below * below;
    const shrinkTop = 1 - sadness * 0.35 * (1 - below);
    p.x *= widen * shrinkTop;
    p.z *= widen * shrinkTop;
    p.y *= 1 - sadness * 0.25;
    p.y -= sadness * 0.3 * (1 - below) * (1 - below);

    // 不安: 高さに応じてねじる
    const angle = p.y * twist;
    const cos = Math.cos(angle);
    const sin = Math.sin(angle);
    const x = p.x * cos - p.z * sin;
    const z = p.x * sin + p.z * cos;
    p.x = x;
    p.z = z;

    p.multiplyScalar(scale);
    pos.setXYZ(i, p.x, p.y, p.z);
  }

  // 台座の上に乗るように、いちばん下を y=0 にそろえる
  geometry.computeBoundingBox();
  const box = geometry.boundingBox!;
  geometry.translate(0, -box.min.y, 0);
  const height = box.max.y - box.min.y;
  let radius = 0;
  for (let i = 0; i < pos.count; i++) {
    radius = Math.max(radius, Math.hypot(pos.getX(i), pos.getZ(i)));
  }

  // 色: 下から上へパレットのグラデーション。欠片の作品は地層のような縞になる
  const strata = params.fused && params.strata?.length ? params.strata : null;
  const colors = (strata ?? (params.palette?.length ? params.palette : ["#999999"])).map((c) => new THREE.Color(c));
  const colorAttr = new Float32Array(pos.count * 3);
  const c = new THREE.Color();
  for (let i = 0; i < pos.count; i++) {
    p.fromBufferAttribute(pos, i);
    const wobble = noise.noise3d(p.x * 1.5 + o2, p.y * 0.6, p.z * 1.5 + o2) * (strata ? 0.06 : 0.12);
    const t = p.y / height + wobble;
    if (strata) {
      const band = Math.max(0, Math.min(colors.length - 1, Math.floor(t * colors.length)));
      c.copy(colors[band]);
    } else {
      lerpColors(colors, t, c);
    }
    // 少しだけ明暗のゆらぎを足して、手で塗ったような質感にする
    const shade = 0.9 + noise.noise3d(p.x * 6 + o1, p.y * 6 + o1, p.z * 6 + o1) * 0.1;
    colorAttr[i * 3] = c.r * shade;
    colorAttr[i * 3 + 1] = c.g * shade;
    colorAttr[i * 3 + 2] = c.b * shade;
  }
  geometry.setAttribute("color", new THREE.BufferAttribute(colorAttr, 3));
  geometry.computeVertexNormals();

  const satellite =
    loneliness > 0.4
      ? {
          position: [
            (0.9 + rng() * 0.3) * scale * (rng() < 0.5 ? -1 : 1),
            height * (0.55 + rng() * 0.3),
            (rng() - 0.5) * 0.4,
          ] as [number, number, number],
          radius: 0.08 + loneliness * 0.06,
          color: params.palette?.[0] ?? "#8a9bb0",
        }
      : null;

  return {
    geometry,
    material: {
      roughness: Math.min(0.95, 0.35 + (sadness + anger) * 0.3 - calm * 0.1),
      metalness: 0.05 + calm * 0.2,
      emissive: params.palette?.[0] ?? "#000000",
      emissiveIntensity: joy * 0.35 + (params.fused ? 0.1 : 0),
    },
    satellite,
    height,
    radius,
    tremble: anxiety * 0.012,
    float: joy * 0.06,
  };
}

// ---------------------------------------------------------------------
// 壊すときの破片: 三角形を近いもの同士でまとめて、いくつかの塊に分ける
// ---------------------------------------------------------------------
export type Shard = { geometry: THREE.BufferGeometry; center: THREE.Vector3 };

export function shatter(source: THREE.BufferGeometry, seed: number, pieces = 48): Shard[] {
  const rng = mulberry32(seed ^ 0x5bd1e995);
  const geo = source.index ? source.toNonIndexed() : source.clone();
  const pos = geo.getAttribute("position") as THREE.BufferAttribute;
  const col = geo.getAttribute("color") as THREE.BufferAttribute | undefined;
  const triCount = pos.count / 3;

  const centroids: THREE.Vector3[] = [];
  for (let t = 0; t < triCount; t++) {
    const v = new THREE.Vector3();
    for (let k = 0; k < 3; k++) {
      v.x += pos.getX(t * 3 + k) / 3;
      v.y += pos.getY(t * 3 + k) / 3;
      v.z += pos.getZ(t * 3 + k) / 3;
    }
    centroids.push(v);
  }

  const seeds = Array.from({ length: pieces }, () => centroids[Math.floor(rng() * triCount)].clone());
  const groups: number[][] = seeds.map(() => []);
  centroids.forEach((ct, t) => {
    let best = 0;
    let bestD = Infinity;
    for (let s = 0; s < seeds.length; s++) {
      const d = ct.distanceToSquared(seeds[s]);
      if (d < bestD) {
        bestD = d;
        best = s;
      }
    }
    groups[best].push(t);
  });

  const shards: Shard[] = [];
  groups.forEach((tris) => {
    if (tris.length === 0) return;
    const center = new THREE.Vector3();
    tris.forEach((t) => center.add(centroids[t]));
    center.divideScalar(tris.length);

    const positions = new Float32Array(tris.length * 9);
    const colors = new Float32Array(tris.length * 9);
    tris.forEach((t, j) => {
      for (let k = 0; k < 3; k++) {
        const src = t * 3 + k;
        const dst = (j * 3 + k) * 3;
        positions[dst] = pos.getX(src) - center.x;
        positions[dst + 1] = pos.getY(src) - center.y;
        positions[dst + 2] = pos.getZ(src) - center.z;
        if (col) {
          colors[dst] = col.getX(src);
          colors[dst + 1] = col.getY(src);
          colors[dst + 2] = col.getZ(src);
        }
      }
    });
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    g.setAttribute("color", new THREE.BufferAttribute(colors, 3));
    g.computeVertexNormals();
    shards.push({ geometry: g, center });
  });
  geo.dispose();
  return shards;
}
