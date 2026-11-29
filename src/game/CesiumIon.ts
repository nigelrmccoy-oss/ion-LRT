import * as THREE from 'three';
import { localToLonLat } from './coords';

export type IonImageryStatus = 'off' | 'loading' | 'ready' | 'error' | 'missing_token';

type IonEndpoint = {
  url?: string;
  accessToken?: string;
  mapStyle?: string;
  /** Bing-style quadkey template variants from Ion asset 2 */
  resource?: string;
};

/**
 * Optional Cesium Ion World Imagery (asset 2) for KW photoreal ground.
 * Token from VITE_CESIUM_ION_TOKEN only — never logged or committed.
 * Falls back silently when missing/invalid.
 */
export class CesiumIonImagery {
  status: IonImageryStatus = 'missing_token';
  private endpoint: IonEndpoint | null = null;
  private loader = new THREE.TextureLoader();
  private cache = new Map<string, THREE.Texture>();
  private tileUrl: ((x: number, y: number, z: number) => string) | null = null;

  async init(): Promise<IonImageryStatus> {
    const token = (import.meta.env.VITE_CESIUM_ION_TOKEN || '').trim();
    if (!token) {
      this.status = 'missing_token';
      return this.status;
    }
    this.status = 'loading';
    try {
      // Asset 2 = Cesium World Imagery (Bing Aerial via Ion). Do not print token.
      const res = await fetch(
        `https://api.cesium.com/v1/assets/2/endpoint?access_token=${encodeURIComponent(token)}`,
      );
      if (!res.ok) {
        this.status = 'error';
        return this.status;
      }
      // Asset 2 is Bing Maps Aerial: the endpoint returns a Bing key; resolve the real tile template
      // from Bing's imagery metadata (as nig-drives SatelliteImagery does). No guessed ion tile paths.
      const ep = (await res.json()) as { externalType?: string; options?: { url?: string; key?: string; mapStyle?: string } };
      const o = ep?.options;
      if (ep?.externalType !== 'BING' || !o?.key || !o.url) {
        this.status = 'error';
        return this.status;
      }
      const m = await (
        await fetch(`${o.url}/REST/v1/Imagery/Metadata/Aerial?incl=ImageryProviders&uriScheme=https&key=${encodeURIComponent(o.key)}`)
      ).json();
      const r = m?.resourceSets?.[0]?.resources?.[0];
      if (!r?.imageUrl || !Array.isArray(r.imageUrlSubdomains) || !r.imageUrlSubdomains.length) {
        this.status = 'error';
        return this.status;
      }
      const tpl = String(r.imageUrl).replace('{culture}', 'en-US');
      const subs: string[] = r.imageUrlSubdomains;
      this.endpoint = { url: tpl };
      this.tileUrl = (x, y, z) => tpl
        .replace('{subdomain}', subs[(x + y) % subs.length])
        .replace('{quadkey}', this.quadKey(x, y, z));
      this.status = 'ready';
    } catch {
      this.status = 'error';
    }
    return this.status;
  }

  private quadKey(x: number, y: number, z: number): string {
    let q = '';
    for (let i = z; i > 0; i--) {
      let digit = 0;
      const mask = 1 << (i - 1);
      if ((x & mask) !== 0) digit += 1;
      if ((y & mask) !== 0) digit += 2;
      q += String(digit);
    }
    return q;
  }

  /** Web Mercator tile indices covering local metres at zoom. */
  localToTile(x: number, z: number, zoom: number): { tx: number; ty: number } {
    const [lon, lat] = localToLonLat(x, z);
    const n = 2 ** zoom;
    const tx = Math.floor(((lon + 180) / 360) * n);
    const latRad = (lat * Math.PI) / 180;
    const ty = Math.floor(
      ((1 - Math.log(Math.tan(latRad) + 1 / Math.cos(latRad)) / Math.PI) / 2) * n,
    );
    return { tx, ty };
  }

  /**
   * Load a single aerial texture for a chunk centre. Returns null on miss/error.
   * Never throws token into console.
   */
  async textureForLocal(cx: number, cz: number, zoom = 16): Promise<THREE.Texture | null> {
    if (this.status !== 'ready' || !this.tileUrl) return null;
    const { tx, ty } = this.localToTile(cx, cz, zoom);
    const key = `${zoom}/${tx}/${ty}`;
    const hit = this.cache.get(key);
    if (hit) return hit;
    const url = this.tileUrl(tx, ty, zoom);
    try {
      const tex = await new Promise<THREE.Texture>((resolve, reject) => {
        this.loader.load(url, resolve, undefined, reject);
      });
      tex.colorSpace = THREE.SRGBColorSpace;
      tex.anisotropy = 4;
      tex.wrapS = tex.wrapT = THREE.ClampToEdgeWrapping;
      this.cache.set(key, tex);
      return tex;
    } catch {
      return null;
    }
  }

  hudLabel(): string {
    switch (this.status) {
      case 'ready':
        return 'Ion imagery';
      case 'loading':
        return 'Ion loading…';
      case 'error':
        return 'Ion fallback';
      case 'missing_token':
        return 'OSM / DEM';
      default:
        return 'OSM / DEM';
    }
  }
}
