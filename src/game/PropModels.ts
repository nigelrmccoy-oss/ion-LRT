import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';

/**
 * Blender-built prop GLBs (tools/blender/build_<name>.py → public/models/<name>.glb).
 * Loaded once per session before the scene is built; every builder keeps its
 * code-drawn fallback, used in Node (tests, drive-sim) and if a load fails.
 */
export const PROP_GLB_URLS = {
  diesel: './models/diesel.glb',
  ocs: './models/ocs.glb',
  station: './models/station.glb',
} as const;
export type PropKey = keyof typeof PROP_GLB_URLS;

const cache = new Map<PropKey, THREE.Object3D | null>();
const pending = new Map<PropKey, Promise<THREE.Object3D | null>>();

/** Load (once) and return the GLB scene, or null in Node / on failure. */
export async function loadProp(key: PropKey): Promise<THREE.Object3D | null> {
  if (cache.has(key)) return cache.get(key) ?? null;
  if (typeof window === 'undefined' || typeof fetch === 'undefined') return null;
  let p = pending.get(key);
  if (!p) {
    p = new GLTFLoader().loadAsync(PROP_GLB_URLS[key]).then(
      (g) => {
        g.scene.updateMatrixWorld(true);
        g.scene.traverse((o) => {
          const m = o as THREE.Mesh;
          if (m.isMesh) { m.castShadow = true; m.receiveShadow = true; }
        });
        cache.set(key, g.scene);
        return g.scene;
      },
      (err) => {
        console.warn(`[props] ${key} GLB load failed, using code-drawn fallback:`, err);
        cache.set(key, null);
        return null;
      },
    );
    pending.set(key, p);
  }
  return p;
}

/** Preload every prop GLB (call before building terrain / stations). */
export async function loadAllProps(): Promise<void> {
  await Promise.all((Object.keys(PROP_GLB_URLS) as PropKey[]).map((k) => loadProp(k)));
}

/** Already-loaded GLB scene (sync), or null. */
export function propScene(key: PropKey): THREE.Object3D | null {
  return cache.get(key) ?? null;
}

/** Deep clone of a named root node from a loaded prop GLB (shares geometry and materials). */
export function cloneProp(key: PropKey, node: string): THREE.Object3D | null {
  const src = propScene(key)?.getObjectByName(node);
  if (!src) return null;
  const c = src.clone(true);
  c.position.set(0, 0, 0);
  c.rotation.set(0, 0, 0);
  c.scale.set(1, 1, 1);
  return c;
}

export type PropPart = { geometry: THREE.BufferGeometry; material: THREE.Material; name: string };

/**
 * Flatten a named root node into (geometry, material) parts with the node's
 * internal transforms baked in, relative to the node origin. For InstancedMesh.
 */
export function propParts(key: PropKey, node: string): PropPart[] | null {
  const src = propScene(key)?.getObjectByName(node);
  if (!src) return null;
  src.updateMatrixWorld(true);
  const inv = new THREE.Matrix4().copy(src.matrixWorld).invert();
  const parts: PropPart[] = [];
  src.traverse((o) => {
    const m = o as THREE.Mesh;
    if (!m.isMesh) return;
    const g = m.geometry.clone();
    g.applyMatrix4(new THREE.Matrix4().multiplyMatrices(inv, m.matrixWorld));
    parts.push({ geometry: g, material: m.material as THREE.Material, name: m.name });
  });
  return parts.length ? parts : null;
}
