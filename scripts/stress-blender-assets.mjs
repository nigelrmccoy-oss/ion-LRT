/**
 * Blender prop GLBs (tools/blender/build_{diesel,ocs,station}.py): files exist, stay
 * small, carry the named hooks the game uses, and load in the game frame (+z forward).
 */
import * as esbuild from 'esbuild';
import { readFile, stat, mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(__dirname, '..');

async function bundle(entry, name) {
  const dir = await mkdtemp(path.join(tmpdir(), `ion-lrt-${name}-`));
  const outfile = path.join(dir, `${name}.mjs`);
  await esbuild.build({ entryPoints: [entry], outfile, format: 'esm', platform: 'neutral', bundle: true, logLevel: 'silent' });
  const mod = await import(pathToFileURL(outfile).href + `?t=${Date.now()}`);
  return { mod, cleanup: () => rm(dir, { recursive: true, force: true }) };
}

async function parseGlb(file) {
  const buf = await readFile(file);
  const ab = buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength);
  return new Promise((resolve, reject) => new GLTFLoader().parse(ab, '', resolve, reject));
}

export async function blenderAssetTests(assert) {
  const models = path.join(root, 'public/models');
  for (const n of ['diesel', 'ocs', 'station']) {
    const f = path.join(models, `${n}.glb`);
    const s = await stat(f).catch(() => null);
    assert(`BlenderAssets. ${n}.glb exists, under 5 MB, built by tools/blender/build_${n}.py`,
      !!s && s.size > 1000 && s.size < 5 * 1024 * 1024
        && !!(await stat(path.join(root, `tools/blender/build_${n}.py`)).catch(() => null)),
      s ? `${s.size} B` : 'missing');
  }

  const { mod: V, cleanup: c1 } = await bundle(path.join(root, 'src/game/Vehicles.ts'), 'Vehicles');
  const { mod: C, cleanup: c2 } = await bundle(path.join(root, 'src/game/CabCamera.ts'), 'CabCamera');
  try {
    const diesel = await parseGlb(path.join(models, 'diesel.glb'));
    for (const kind of ['wcr', 'cn']) {
      const g = V.dieselConsistFromGltf(diesel.scene, kind);
      g.updateMatrixWorld(true);
      const box = new THREE.Box3().setFromObject(g);
      assert(`BlenderAssets. ${kind} diesel GLB spans nose +z ${V.DIESEL_CONSIST_FRONT_M} m to coach end −${V.DIESEL_CONSIST_REAR_M} m (couplers ≤ 1 m beyond), wheels on the rail`,
        box.max.z - V.DIESEL_CONSIST_FRONT_M > 0 && box.max.z - V.DIESEL_CONSIST_FRONT_M < 1.0
          && -box.min.z - V.DIESEL_CONSIST_REAR_M > 0 && -box.min.z - V.DIESEL_CONSIST_REAR_M < 1.0
          && Math.abs(box.min.y) < 0.12 && box.max.y > 4.2 && box.max.y < 4.8 && Math.abs(box.max.x + box.min.x) < 0.05,
        `z ${box.min.z.toFixed(2)}..${box.max.z.toFixed(2)} y ${box.min.y.toFixed(2)}..${box.max.y.toFixed(2)}`);
      let body = null, glass = 0, ws = [];
      g.traverse((o) => {
        const m = o.material;
        if (!o.isMesh || !m) return;
        if (m.name === 'dieselBody') body = m;
        if (m.name === 'coachGlass') glass++;
        if (/^windscreen/.test(o.name)) ws.push(o);
      });
      assert(`BlenderAssets. ${kind} livery recolours dieselBody, coach window band keeps coachGlass for TrainLights`,
        !!body && body.color.getHex() === V.DIESEL_LIVERY[kind].dieselBody && glass > 0);
      const inter = g.getObjectByName('diesel-cab-interior');
      C.setCabCameraMeshVisibility(g, true);
      const hidden = ws.length === 2 && ws.every((o) => !o.visible) && inter && !inter.visible;
      const eye = new THREE.Vector3(V.DIESEL_CAB_EYE.x, V.DIESEL_CAB_EYE.y, V.DIESEL_CAB_EYE.z);
      // straight-ahead ray from the eye must not hit any visible mesh within 30 m
      const ray = new THREE.Raycaster(eye, new THREE.Vector3(0, -0.04, 1).normalize(), 0.01, 30);
      const hits = ray.intersectObject(g, true).filter((h) => {
        let o = h.object; while (o) { if (!o.visible) return false; o = o.parent; } return true;
      });
      C.setCabCameraMeshVisibility(g, false);
      const restored = ws.every((o) => o.visible) && inter.visible;
      assert(`BlenderAssets. ${kind} cab view hides the windscreen panes and cab interior, clear view ahead, chase view restores them`,
        hidden && hits.length === 0 && restored, hits.map((h) => h.object.name).join(','));
    }

    const ocs = await parseGlb(path.join(models, 'ocs.glb'));
    const names = ['ocs-mast', 'ocs-base', 'ocs-cap', 'ocs-cantilever'];
    const mast = ocs.scene.getObjectByName('ocs-mast');
    const mb = mast ? new THREE.Box3().setFromObject(mast) : null;
    const cant = ocs.scene.getObjectByName('ocs-cantilever');
    const cb = cant ? new THREE.Box3().setFromObject(cant) : null;
    assert('BlenderAssets. ocs.glb has mast (unit height), base, cap and a cantilever reaching +x to the wire at y≈0',
      names.every((n) => ocs.scene.getObjectByName(n)) && mb && Math.abs(mb.min.y) < 0.01 && Math.abs(mb.max.y - 1) < 0.01
        && cb && cb.max.x > 3.9 && cb.max.x < 4.2 && cb.min.y < 0.0 && cb.min.y > -0.1,
      cb ? `cant x..${cb.max.x.toFixed(2)} y ${cb.min.y.toFixed(2)}` : '');

    const st = await parseGlb(path.join(models, 'station.glb'));
    const sh = st.scene.getObjectByName('ion-shelter');
    const wall = st.scene.getObjectByName('ion-feature-wall');
    let feat = false;
    wall?.traverse((o) => { if (o.isMesh && o.material.name === 'featureWall') feat = true; });
    const sb = sh ? new THREE.Box3().setFromObject(sh) : null;
    assert('BlenderAssets. station.glb shelter is ~12 m along z, posts toward +x, and the feature wall has a recolourable featureWall panel',
      !!sb && feat && sb.max.z - sb.min.z > 11.5 && sb.max.z - sb.min.z < 12.6 && sb.min.y > -0.05 && sb.max.y < 3.4,
      sb ? `z ${(sb.max.z - sb.min.z).toFixed(2)} y..${sb.max.y.toFixed(2)}` : '');

    const terrain = await readFile(path.join(root, 'src/game/Terrain.ts'), 'utf8');
    const stations = await readFile(path.join(root, 'src/game/Stations.ts'), 'utf8');
    const game = await readFile(path.join(root, 'src/game/Game.ts'), 'utf8');
    assert('BlenderAssets. game preloads props, instances OCS poles, keeps code fallbacks, and toggles diesel cab occluders',
      /await loadAllProps\(\)/.test(game) && /InstancedMesh/.test(terrain) && /CylinderGeometry\(0\.12, 0\.16, poleH/.test(terrain)
        && /cloneProp\('station', 'ion-shelter'\)/.test(stations) && /BoxGeometry\(Math\.min\(2\.8, lay\.width\)/.test(stations)
        && /setCabCameraMeshVisibility\(this\.train, this\.camMode === 0\)/.test(game)
        && /createDieselConsistAsync/.test(game));
  } finally {
    await c1();
    await c2();
  }
}
