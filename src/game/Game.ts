import * as THREE from 'three';
import { Elevation, type TrackDesignFile } from './elevation';
import { Track } from './Track';
import { TrainPhysics, type Weather, MASS_FLEXITY_KG, MASS_WCR_KG, MASS_CN_KG, AXLE_FRAC_FLEXITY, AXLE_FRAC_WCR, AXLE_FRAC_CN } from './Physics';
import { WeatherFX } from './WeatherFX';
import { Input } from './Input';
import { AudioEngine } from './AudioEngine';
import { DoorCycle } from './DoorCycle';
import { createFlexityArticulatedAsync, createDieselConsistAsync, type ArticulatedLRV } from './Vehicles';
import { loadAllProps } from './PropModels';
import { poseConsist, superelevationFor, buildCantProfile, type ConsistPose } from './Articulation';
import { TRUCK_FROM_NOSE_M, LRV_LENGTH_M } from './Clearances';
import { DIESEL_CAB_EYE, DIESEL_CONSIST_FRONT_M, DIESEL_CONSIST_REAR_M } from './Vehicles';
import type { OsmPlatform } from './PlatformLayout';
import { PhotorealTiles } from './PhotorealTiles';
import { TerrainSystem } from './Terrain';
import { StationSystem, type StationDef } from './Stations';
import { RowClassifier } from './Row';
import { SignalSystem, SIGNAL_MAX_LATERAL_M, type SignalAspect } from './Signals';
import { nextReverser, reverserLabel } from './reverser';
import { CesiumIonImagery } from './CesiumIon';
import { TutorialController } from './Tutorial';
import { Minimap, etaSeconds, formatEta } from './Minimap';
import { TrainLights, lightsOn, toggleLightsMode, lightsLabel, type LightsMode } from './TrainLights';
import { sideUnit, sideCamSide, nextSideCamMode, type SideCamMode } from './PlatformLayout';
import { localToLonLat } from './coords';
import {
  buildTpssProps, nudgeTpssOffTrack, samplePower, tractionPowerFromForces,
  type PowerSample,
} from './TractionPower';
import { renderCabHud, type CabHudState } from './CabHud';
import { cabEyeLocal, setCabCameraMeshVisibility } from './CabCamera';

export type RouteKey = 'ion_southbound' | 'ion_northbound' | 'elmira' | 'guelph';
export type Scenario = 'normal' | 'haywire';

type StationsFile = {
  routes: Record<string, {
    name: string;
    vehicle: string;
    track: string;
    reverse?: boolean;
    stations: StationDef[];
  }>;
};

export class Game {
  renderer: THREE.WebGLRenderer;
  scene = new THREE.Scene();
  camera = new THREE.PerspectiveCamera(70, 1, 0.1, 4000);
  elev = new Elevation();
  track!: Track;
  allTracks: Track[] = [];
  physics!: TrainPhysics;
  input: Input;
  audio = new AudioEngine();
  doors = new DoorCycle();
  terrain!: TerrainSystem;
  stations = new StationSystem();
  row = new RowClassifier();
  signals = new SignalSystem();
  ion = new CesiumIonImagery();
  tutorial = new TutorialController();
  minimap: Minimap | null = null;
  train!: THREE.Group;
  /** Articulated Flexity (null for diesel consists). */
  lrv: ArticulatedLRV | null = null;
  pose: ConsistPose | null = null;
  photoreal = new PhotorealTiles();
  private camQ = new THREE.Quaternion();
  private tmpE = new THREE.Euler();
  s = 0;
  camMode: 0 | 1 | 2 = 0;
  clock = new THREE.Clock();
  simClock = 8 * 3600;
  weather: Weather = 'dry';
  routeKey: RouteKey = 'ion_southbound';
  scenario: Scenario = 'normal';
  stats = { overspeed: 0, wheelslip: 0, stopAcc: [] as number[], started: 0, redLights: 0 };
  dwellUntil = 0;
  finished = false;
  running = false;
  private sun!: THREE.DirectionalLight;
  private hemi!: THREE.HemisphereLight;
  private hud: Record<string, HTMLElement>;
  private tpssGroup: THREE.Group | null = null;
  private powerSample: PowerSample | null = null;
  private tcmsVisible = true;
  private elecVisible = true;
  private onEnd: ((html: string) => void) | null = null;
  private weatherFx: WeatherFX | null = null;
  private tod: 'day' | 'dusk' | 'night' = 'day';
  private windshield: HTMLElement | null = null;
  private lastAspectById = new Map<number, SignalAspect>();
  private activeLineKey: 'ion' | 'spur' | 'guelph' = 'ion';
  /** Train lights (one real-time spot + emissive lamps); mode toggled with H. */
  lights: TrainLights | null = null;
  lightsMode: LightsMode = 'auto';
  /** Side camera: auto = platform side of the nearby station; V cycles auto/left/right. */
  sideCamMode: SideCamMode = 'auto';
  private lastHornT = -1e9;

  constructor(canvas: HTMLCanvasElement, hud: Record<string, HTMLElement>) {
    this.hud = hud;
    this.windshield = document.getElementById('windshield');
    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' });
    this.renderer.setPixelRatio(Math.min(devicePixelRatio, 1.75));
    this.renderer.setSize(innerWidth, innerHeight);
    this.renderer.shadowMap.enabled = true;
    this.input = new Input(canvas);
    // A lost GL context (driver reset / GPU contention) otherwise leaves every program
    // invalid ("no valid shader program" spam); preventDefault lets the browser restore it.
    canvas.addEventListener('webglcontextlost', (e) => { e.preventDefault(); console.warn('WebGL context lost — waiting for restore'); });
    canvas.addEventListener('webglcontextrestored', () => console.warn('WebGL context restored'));
    window.addEventListener('resize', () => this.onResize());
    this.scene.background = new THREE.Color(0x87a7c9);
    this.scene.fog = new THREE.Fog(0x87a7c9, 400, 2200);
    this.hemi = new THREE.HemisphereLight(0xbcd4f0, 0x3d4a2e, 0.7);
    this.scene.add(this.hemi);
    this.sun = new THREE.DirectionalLight(0xfff2d6, 1.1);
    this.sun.position.set(80, 120, 40);
    this.sun.castShadow = true;
    this.sun.shadow.mapSize.set(2048, 2048);
    this.sun.shadow.camera.near = 10;
    this.sun.shadow.camera.far = 400;
    this.sun.shadow.camera.left = -80;
    this.sun.shadow.camera.right = 80;
    this.sun.shadow.camera.top = 80;
    this.sun.shadow.camera.bottom = -80;
    // Shadow-acne fix (banding on LRV roofs): small depth bias + normal-offset bias
    this.sun.shadow.bias = -0.0004;
    this.sun.shadow.normalBias = 0.04;
    this.scene.add(this.sun);

    const miniEl = document.getElementById('minimap') as HTMLCanvasElement | null;
    if (miniEl) this.minimap = new Minimap(miniEl);
    const app = document.getElementById('app');
    if (app) this.tutorial.mount(app);
  }

  onResize() {
    this.camera.aspect = innerWidth / innerHeight;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(innerWidth, innerHeight);
  }

  async start(opts: {
    route: RouteKey;
    startStationId: string;
    weather: Weather;
    tod: 'day' | 'dusk' | 'night';
    /** Normal (default) keeps ATP / posted limits. Haywire disables route and vMax penalty enforcement. */
    scenario?: Scenario;
    onEnd: (html: string) => void;
    runTutorial?: boolean;
    /** Try Google Photorealistic 3D Tiles via Cesium ion (needs token; falls back to OSM). */
    photoreal?: boolean;
    /** Debug: start at this chainage (m, centre truck) instead of the station. */
    startS?: number;
    /** Debug: initial camera 0 cab / 1 chase / 2 trackside. */
    cam?: 0 | 1 | 2;
    /** Debug: initial reverser (1 forward, −1 reverse). */
    dir?: 1 | -1;
    /** Debug: side camera auto / left / right. */
    side?: SideCamMode;
    /** Debug: lights auto / on / off. */
    lights?: LightsMode;
    /** Debug: automatic sanding / wheel-slip control (default on, like the real cars). */
    autoSand?: boolean;
    slipControl?: boolean;
  }) {
    this.onEnd = opts.onEnd;
    this.routeKey = opts.route;
    this.scenario = opts.scenario ?? 'normal';
    this.weather = opts.weather;
    this.finished = false;
    this.running = true;
    this.input.capturing = true;
    if (this.terrain) this.scene.remove(this.terrain.group);
    this.scene.remove(this.stations.group);
    if (this.train) this.scene.remove(this.train);
    this.stats = { overspeed: 0, wheelslip: 0, stopAcc: [], started: performance.now(), redLights: 0 };
    this.lastAspectById.clear();
    this.resetHud();
    this.tod = opts.tod;
    this.applyTod(opts.tod);
    this.setupWeather(opts.weather);

    // Cesium Ion optional — never log the token
    await this.ion.init();

    await this.elev.load();
    await this.row.load();
    await this.signals.load();
    this.signals.redViolations = 0;

    // Blender prop GLBs (diesel, OCS poles, station shelters); builders fall back to code meshes.
    await loadAllProps();
    this.terrain = new TerrainSystem(this.elev);
    this.terrain.setIonImagery(this.ion);
    await this.terrain.loadScenery();
    this.terrain.setRowClassifier(this.row);
    this.terrain.setSignalDefs(this.signals.signals);
    this.terrain.setCrossingDefs(this.signals.crossings);
    this.scene.add(this.terrain.group);
    this.terrain.setWet(this.weather === 'rain');

    const elevMeta = this.elev.meta;
    const stationsData = (await (await fetch('./data/stations.json')).json()) as StationsFile;
    const route = stationsData.routes[opts.route];

    // Reference ION centreline: ROW segments, signals and OCS data are keyed to its chainage.
    // Not rendered — trains run on the real direction-specific OSM lines below.
    // (no min-radius refit: ROW/signal/OCS chainages in the data files are keyed to it as baked)
    // Baked lidar rail design (bridge decks, level platforms, grade line); optional — without it
    // the tracks fall back to the in-game smoothing of the DEM profile.
    let design: TrackDesignFile['lines'] = {};
    try {
      const r = await fetch('./data/track-design.json');
      if (r.ok) design = ((await r.json()) as TrackDesignFile).lines || {};
    } catch { design = {}; }
    const ion = await Track.fromGeoJSON('./data/ion-track.geojson', this.elev, elevMeta.track_profiles.ion, 'ION reference', false, { refit: false, design: design.ion });
    const ionSb = await Track.fromGeoJSON('./data/ion-sb.geojson', this.elev, elevMeta.track_profiles.sb, 'ION LRT southbound', false, { design: design.sb });
    const ionNb = await Track.fromGeoJSON('./data/ion-nb.geojson', this.elev, elevMeta.track_profiles.nb, 'ION LRT northbound', false, { design: design.nb });
    ionNb.blendHeightsToward(ionSb); // shared formation on double track
    for (const t of [ionSb, ionNb]) {
      t.buildRefMap(ion);
      t.rowLookup = (s, near) => this.row.at(t.refS(s), near, 0);
    }
    const spur = await Track.fromGeoJSON('./data/waterloo-spur.geojson', this.elev, elevMeta.track_profiles.spur, 'Waterloo Spur', false, { design: design.spur });
    const guelph = await Track.fromGeoJSON('./data/guelph-sub.geojson', this.elev, elevMeta.track_profiles.guelph, 'Guelph Sub', false, { design: design.guelph });
    this.allTracks = [ionSb, ionNb, spur, guelph];
    this.ionLines = [ionSb, ionNb];
    // Cut/fill corridors first so the heightfield is corrected before any mesh is draped
    this.terrain.setCorridors(this.allTracks);
    for (const t of this.allTracks) this.terrain.buildRails(t);

    const reverse = !!route.reverse;
    const trackFile = route.track || 'ion-sb.geojson';
    const byFile: Record<string, Track> = {
      'ion-sb.geojson': ionSb, 'ion-nb.geojson': ionNb, 'waterloo-spur.geojson': spur, 'guelph-sub.geojson': guelph,
    };
    let profile: number[] | undefined;
    let lineKey = '';
    if (trackFile.includes('spur')) { profile = elevMeta.track_profiles.spur; lineKey = 'spur'; }
    if (trackFile.includes('guelph')) { profile = elevMeta.track_profiles.guelph; lineKey = 'guelph'; }
    if (trackFile === 'ion-track.geojson') { profile = elevMeta.track_profiles.ion; lineKey = 'ion'; }
    if (trackFile === 'ion-sb.geojson') { profile = elevMeta.track_profiles.sb; lineKey = 'sb'; }
    if (trackFile === 'ion-nb.geojson') { profile = elevMeta.track_profiles.nb; lineKey = 'nb'; }
    this.track = !reverse && byFile[trackFile]
      ? byFile[trackFile]
      : await Track.fromGeoJSON(`./data/${trackFile}`, this.elev, profile, route.name, reverse, { design: design[lineKey] });
    this.track.name = route.name.includes('ION') || trackFile.includes('ion') ? `ION ${route.name}` : route.name;

    if (trackFile.includes('spur')) this.activeLineKey = 'spur';
    else if (trackFile.includes('guelph')) this.activeLineKey = 'guelph';
    else this.activeLineKey = 'ion';

    // Path length may change after elevation smooth/densify — refresh station chainage
    for (const st of route.stations) {
      if (typeof st.lat === 'number' && typeof st.lon === 'number') {
        st.distance_m = Math.round(this.track.nearestS(st.lon, st.lat));
      }
    }
    let platforms: OsmPlatform[] = [];
    try {
      platforms = ((await (await fetch('./data/platforms.json')).json()) as { platforms: OsmPlatform[] }).platforms;
    } catch { platforms = []; }
    this.stations.build(route.stations, this.track, this.elev, {
      heavyRail: !trackFile.includes('ion'),
      groundAt: (x, z) => this.terrain.ground.exactHeight(x, z),
      platforms,
      otherTracks: this.allTracks.filter((t) => t !== this.track),
    });
    // Cant with spiral run-off (no instant sign flip at reverse-curve inflections)
    this.cantFn = buildCantProfile(this.track.length, this.rawCantAt);
    this.scene.add(this.stations.group);

    const electric = route.vehicle === 'flexity';
    const dieselWcr = opts.route === 'elmira';
    this.physics = new TrainPhysics({
      massKg: electric ? MASS_FLEXITY_KG : (dieselWcr ? MASS_WCR_KG : MASS_CN_KG),
      weather: opts.weather,
      electric,
      axleFrac: electric ? AXLE_FRAC_FLEXITY : (dieselWcr ? AXLE_FRAC_WCR : AXLE_FRAC_CN),
    });
    // Start Neutral (safe); R advances N→F→R. Doors closed, panto up, voltage OK.
    this.physics.reverser = 0;
    this.doors.resetClosed();
    this.physics.doorsOpen = false;
    this.physics.doorPhase = 'closed';
    this.physics.pantographUp = electric;
    this.physics.lineVoltage = 750;
    this.physics.resetVigilance();
    this.installTpssProps(electric);
    this.physics.autoSand = opts.autoSand ?? true;
    this.physics.slipControl = opts.slipControl ?? true;

    if (this.train) this.scene.remove(this.train);
    if (electric) {
      this.lrv = await createFlexityArticulatedAsync();
      this.train = this.lrv.group;
    } else {
      this.lrv = null;
      this.train = await createDieselConsistAsync(opts.route === 'elmira' ? 'wcr' : 'cn');
    }
    this.scene.add(this.train);
    const stopsList = route.stations;
    const dest = stopsList.length ? stopsList[stopsList.length - 1].name : '';
    this.lights = this.lrv
      ? TrainLights.forFlexity(this.lrv, `301 ${dest}`.toUpperCase())
      : TrainLights.forDiesel(this.train);
    this.lightsMode = opts.lights ?? 'auto';
    this.sideCamMode = opts.side ?? 'auto';
    this.lights.update(lightsOn(this.lightsMode, this.tod), this.simClock);

    this.terrain.buildTrafficSignals([ionSb, ionNb]);
    this.terrain.buildWaysideSigns(this.track);
    // enforce traffic signals along the line actually driven (not the reference chainage)
    // (heads nearer the other ION line belong to its street — see signalAppliesToLine)
    this.signals.setLine(this.activeLineKey === 'ion' ? this.track : null, SIGNAL_MAX_LATERAL_M,
      (s) => this.track.speedLimitKmh(Math.max(0, Math.min(this.track.length, s)), false),
      this.ionLines.filter((t) => t !== this.track));
    this.terrain.buildCrossings({ ion, spur, guelph });

    // Photoreal scenery (optional): Google Photorealistic 3D Tiles through Cesium ion
    this.scene.remove(this.photoreal.root);
    this.photoreal.dispose();
    this.terrain.setPhotorealMode(false);
    this.photoreal.onFailure = () => {
      this.terrain.setPhotorealMode(false);
      this.photoreal.showAttribution(false); // no Google credit once tiles are gone
    };
    if (opts.photoreal) {
      const ok = await this.photoreal.init(this.camera, this.renderer, this.elev.baseElev);
      if (ok) {
        this.scene.add(this.photoreal.root);
        this.terrain.setPhotorealMode(true);
      }
    }
    this.photoreal.showAttribution(!!opts.photoreal);

    const startSt = route.stations.find((s) => s.id === opts.startStationId) || route.stations[0];
    // s = chainage of the centre (trailer) truck; keep both noses on the rails
    this.s = this.clampS(Number.isFinite(opts.startS) ? (opts.startS as number) : startSt.distance_m);
    if (opts.cam !== undefined) this.camMode = opts.cam;
    if (opts.dir) this.physics.reverser = opts.dir;
    this.setDoorsVisual(false);
    this.physics.speed = 0;
    // Short dwell; cleared early once reverser is Forward
    this.dwellUntil = this.clock.elapsedTime + 0.75;

    if (opts.runTutorial !== false && this.tutorial.shouldAutoStart()) {
      this.tutorial.start();
    } else {
      this.tutorial.skip();
    }

    // Compile every shader program before the first frame (lights included): no compile
    // stalls mid-drive and no draw with a half-linked program (see README v1.4.3 note on
    // the one-off VALIDATE_STATUS burst at Frederick).
    try {
      this.lights?.update(true, this.simClock); // lit lamps / glow / pool compiled too
      this.placeConsist();
      this.updateCamera(this.track.sample(this.s));
      await this.renderer.compileAsync(this.scene, this.camera);
    } catch (err) {
      console.warn('shader pre-compile skipped', err);
    }
    this.lights?.update(lightsOn(this.lightsMode, this.tod), this.simClock);

    this.clock.start();
    this.loop();
  }

  applyTod(tod: 'day' | 'dusk' | 'night') {
    if (tod === 'day') {
      this.scene.background = new THREE.Color(0x87a7c9);
      this.scene.fog = new THREE.Fog(0x87a7c9, 500, 2400);
      this.hemi.intensity = 0.75;
      this.sun.intensity = 1.15;
      this.simClock = 10 * 3600;
    } else if (tod === 'dusk') {
      this.scene.background = new THREE.Color(0xc47b5a);
      this.scene.fog = new THREE.Fog(0xc47b5a, 400, 1800);
      this.hemi.intensity = 0.4;
      this.sun.intensity = 0.7;
      this.sun.color.set(0xff9955);
      this.simClock = 19 * 3600;
    } else {
      this.scene.background = new THREE.Color(0x0a1020);
      this.scene.fog = new THREE.Fog(0x0a1020, 200, 1200);
      this.hemi.intensity = 0.15;
      this.sun.intensity = 0.05;
      this.simClock = 22 * 3600;
    }
  }

  private setupWeather(w: Weather) {
    if (this.weatherFx) {
      this.weatherFx.dispose();
      this.weatherFx = null;
    }
    this.weatherFx = new WeatherFX(this.scene);
    this.weatherFx.setWeather(w, this.tod);
    if (this.terrain) this.terrain.setWet(w === 'rain');
    if (this.windshield) {
      this.windshield.className = w === 'rain' ? 'wet' : w === 'snow' ? 'frost' : '';
    }
  }

  private handleInput(_dt: number) {
    // Xbox / standard-mapping pad: edges are queued as key codes; analog triggers suggest notches
    this.input.pollGamepads();
    const edgeKeys = new Set(['KeyR', 'KeyT', 'KeyW', 'KeyS', 'ArrowUp', 'ArrowDown', 'Enter', 'Space', 'KeyP', 'KeyC', 'KeyH', 'KeyV', 'KeyE', 'KeyU']);
    // every press in arrival order (queue) — none lost at low frame rates
    for (const code of this.input.drainEdges()) {
      if (!edgeKeys.has(code)) continue;
      // keyboard (or D-pad) notch keys reclaim authority from the analog triggers
      if (code === 'KeyW' || code === 'KeyS' || code === 'ArrowUp' || code === 'ArrowDown') {
        this.input.noteKeyboardNotch();
      }
      this.tutorial.onKey(code);
      this.handleCabKey(code);
    }
    // Analog RT/LT drive notches only while past the deadzone (set this frame by pollGamepads)
    if (this.input.padPowerNotch !== null || this.input.padBrakeNotch !== null) {
      if (this.input.padBrakeNotch !== null && this.input.padBrakeNotch > 0) {
        this.physics.powerNotch = 0;
        this.physics.brakeNotch = this.input.padBrakeNotch;
      } else if (this.input.padPowerNotch !== null) {
        if (!this.physics.powerBlockedReason()) {
          this.physics.brakeNotch = 0;
          this.physics.powerNotch = this.input.padPowerNotch;
          if (this.physics.reverser === 1) this.dwellUntil = 0;
        }
        this.physics.resetVigilance();
        this.audio.ensure();
      }
    }
    this.physics.sanding = this.input.pressed('ShiftLeft') || this.input.pressed('ShiftRight') || this.input.padSanding;
    this.input.consumeLook();
  }

  private handleCabKey(code: string) {
    if (code === 'KeyW' || code === 'ArrowUp') {
      // Traction interlocked (doors / neutral / vigilance / panto): W must not release the
      // brake — v1.4.0 cleared B4 here and the car rolled back with the doors open.
      if (this.physics.powerBlockedReason()) {
        this.physics.resetVigilance();
        this.audio.ensure();
        return;
      }
      this.physics.brakeNotch = 0;
      this.physics.powerNotch = Math.min(8, this.physics.powerNotch + 1);
      this.physics.resetVigilance();
      this.audio.ensure();
      if (this.physics.reverser === 1) this.dwellUntil = 0;
    }
    if (code === 'KeyS' || code === 'ArrowDown') {
      this.physics.powerNotch = 0;
      this.physics.brakeNotch = Math.min(8, this.physics.brakeNotch + 1);
      this.physics.resetVigilance();
    }
    if (code === 'KeyR') {
      this.physics.reverser = nextReverser(this.physics.reverser);
      this.physics.resetVigilance();
      if (this.physics.reverser === 1) this.dwellUntil = 0;
    }
    if (code === 'KeyT') {
      if (this.doors.canClose) {
        // Full (departure) close: chime first, then the plug doors travel, then the
        // lock drops. Traction stays interlocked until close-locked.
        this.doors.startClose();
        this.physics.doorsOpen = true;
        this.physics.doorPhase = 'closing';
        this.audio.doorClose();
      } else if (this.doors.canOpen && Math.abs(this.physics.speed) < 0.3) {
        this.doors.startOpen();
        this.physics.doorsOpen = true;
        this.physics.doorPhase = 'opening';
        this.physics.powerNotch = 0;
        this.physics.holdBrake = true;
        this.audio.doorOpen();
      }
      this.physics.resetVigilance();
    }
    if (code === 'KeyP' && this.physics.electric) {
      this.physics.pantographUp = !this.physics.pantographUp;
      const pan = this.train.getObjectByName('pantograph');
      if (pan) pan.visible = this.physics.pantographUp;
      this.physics.resetVigilance();
    }
    if (code === 'Space') {
      this.audio.horn();
      this.lastHornT = this.simClock;
    }
    if (code === 'KeyC') this.camMode = ((this.camMode + 1) % 3) as 0 | 1 | 2;
    if (code === 'KeyH') this.lightsMode = toggleLightsMode(this.lightsMode, this.tod);
    if (code === 'KeyV') this.sideCamMode = nextSideCamMode(this.sideCamMode);
    if (code === 'KeyU') {
      this.tcmsVisible = !this.tcmsVisible;
      this.syncPanelVisibility();
    }
    if (code === 'KeyE') {
      this.elecVisible = !this.elecVisible;
      this.syncPanelVisibility();
    }
  }

  /** Chainage limits so the whole consist stays between the bumpers. */
  private sLimits(): [number, number] {
    // v1.4.1 used [0, length] for the diesel: the coach hung 26 m off the start of the line
    // and the nose 7.6 m past the end. Both consists now stay between the bumpers.
    const ahead = this.lrv ? TRUCK_FROM_NOSE_M[1] : DIESEL_CONSIST_FRONT_M;
    const behind = this.lrv ? LRV_LENGTH_M - ahead : DIESEL_CONSIST_REAR_M;
    return [Math.min(behind + 0.5, this.track.length / 2), Math.max(this.track.length / 2, this.track.length - ahead - 0.5)];
  }

  private clampS(s: number) {
    const [lo, hi] = this.sLimits();
    return Math.min(hi, Math.max(lo, s));
  }

  /** Platform side (+1 right / −1 left of travel) at the nearest station, else right. */
  private doorSide(): 1 | -1 {
    const st = this.stations.nearStation(this.s, 80);
    return st?.platformSide ?? 1;
  }

  /** Slide the platform-side plug doors. `open` is 0 (closed) … 1 (open). */
  private setDoorsVisual(open: boolean | number) {
    if (!this.lrv) return;
    const amt = typeof open === 'number' ? open : (open ? 1 : 0);
    const side = this.doorSide();
    // vehicle "left" in module space is +x (forward = +z); right of travel = −x
    const sideX = side > 0 ? -1 : 1;
    for (const m of this.lrv.modules) {
      m.traverse((o) => {
        if (o.name !== 'door') return;
        const u = o.userData as { side: number; baseX: number; baseZ: number };
        const k = u.side === sideX ? amt : 0;
        o.position.x = u.baseX + u.side * 0.09 * k;
        o.position.z = u.baseZ + 0.72 * k;
      });
    }
  }

  /** Mid-consist platform-side door, used as the 3D audio anchor. */
  private doorAnchor(): { x: number; y: number; z: number } | undefined {
    if (!this.lrv) return undefined;
    const side = this.doorSide();
    const sideX = side > 0 ? -1 : 1;
    const mid = this.lrv.modules[2] ?? this.lrv.modules[0];
    mid.updateMatrixWorld();
    const found: THREE.Vector3[] = [];
    mid.traverse((o) => {
      if (o.name !== 'door') return;
      const u = o.userData as { side?: number };
      if (u.side !== sideX) return;
      const v = new THREE.Vector3();
      o.getWorldPosition(v);
      found.push(v);
    });
    if (!found.length) return undefined;
    const acc = found.reduce((a, v) => a.add(v), new THREE.Vector3());
    acc.multiplyScalar(1 / found.length);
    return { x: acc.x, y: acc.y, z: acc.z };
  }

  private syncDoorCycle(dt: number) {
    this.doors.tick(dt);
    this.physics.doorsOpen = this.doors.interlocked;
    this.physics.doorPhase = this.doors.phase;
    this.setDoorsVisual(this.doors.visualOpen);
  }

  private ionLines: Track[] = [];
  private cantFn: ((s: number) => number) | null = null;

  private cantAt = (s: number): number => {
    if (this.cantFn) return this.cantFn(Math.max(0, Math.min(this.track.length, s)));
    return this.rawCantAt(s);
  };

  private rawCantAt = (s: number): number => {
    const p = this.track.sample(Math.max(0, Math.min(this.track.length, s)));
    const near = !!this.stations.nearStation(s, 60);
    const row = this.track.rowClassAt(Math.max(0, Math.min(this.track.length, s)), near);
    const v = this.track.speedLimitKmh(Math.max(0, Math.min(this.track.length, s)), near) / 3.6;
    return superelevationFor(p.curvSigned ?? 0, v, row === 'reserved' || this.activeLineKey !== 'ion');
  };

  /** Place every articulated module / truck from the track spline. */
  private placeConsist() {
    if (!this.lrv) return null;
    const pose = poseConsist(this.track, this.s, 1, this.cantAt);
    this.pose = pose;
    pose.modules.forEach((m, i) => {
      const g = this.lrv!.modules[i];
      g.position.set(m.pos.x, m.pos.y, m.pos.z);
      g.rotation.order = 'YXZ';
      g.rotation.set(-m.pitch, m.yaw, -m.roll);
    });
    pose.trucks.forEach((t, i) => {
      const g = this.lrv!.trucks[i];
      g.position.set(t.pos.x, t.pos.y, t.pos.z);
      g.rotation.set(0, t.yaw, 0);
    });
    // Pantograph head follows the local contact-wire height (ION only)
    const shoe = this.lrv.modules[2].getObjectByName('pantoShoe');
    if (shoe && this.activeLineKey === 'ion') shoe.position.y = this.terrain.wireHeightAt(this.ionForwardS());
    return pose;
  }

  /** Chainage on the reference ION line (ROW / signals / OCS are keyed to it). */
  private ionForwardS(): number {
    if (this.activeLineKey !== 'ion') return this.s;
    return this.track.refS(this.s);
  }

  private loop = () => {
    if (this.finished || !this.running) return;
    requestAnimationFrame(this.loop);
    // Math.min(0.05, NaN) is NaN: a bad clock reading would poison speed, sand cover and μ for good.
    const rawDt = this.clock.getDelta();
    const dt = Number.isFinite(rawDt) && rawDt > 0 ? Math.min(0.05, rawDt) : 0;
    this.handleInput(dt);
    this.simClock += dt;

    const near = this.stations.nearStation(this.s, 60);
    const rowInfo = this.track.rowClassAt(this.s, !!near);
    const limit = this.track.speedLimitKmh(this.s, !!near);
    const sample = this.track.sample(this.s);

    const dir: 1 | -1 =
      this.physics.reverser === 0
        ? (this.physics.speed >= 0 ? 1 : -1)
        : this.physics.reverser;
    // ROW bands are keyed by the reference chainage; signals by the driven line (setLine)
    const refSNow = this.ionForwardS();
    const inStreet =
      this.activeLineKey === 'ion' &&
      (rowInfo === 'street' || (rowInfo === 'station' && this.row.isStreetBand(refSNow)));

    const enf = this.signals.updateEnforcement({
      tSec: this.simClock,
      trainS: this.s,
      speedKmh: this.physics.speedKmh(),
      direction: dir,
      inStreetRow: inStreet,
      dt,
    });
    this.stats.redLights = this.signals.redViolations;

    if (enf.hold && inStreet) {
      this.physics.powerNotch = 0;
      this.physics.brakeNotch = Math.max(this.physics.brakeNotch, 6);
    }

    // Brief start dwell — cancel once Forward is selected
    if (this.clock.elapsedTime < this.dwellUntil && this.physics.reverser !== 1) {
      this.physics.speed = 0;
      this.physics.powerNotch = 0;
    }

    // ATP-style supervision: penalty brake + traction cut-out above limit + 5 km/h (Physics.enforceSpeedLimit)
    // Haywire: no route-limit or 80 km/h vMax penalty. The 1.1× VMAX_BACKSTOP_FACTOR in Physics.step stays as a last-resort runaway cap.
    if (this.scenario === 'haywire') this.physics.overspeedPenalty = false;
    else this.physics.enforceSpeedLimit(limit);
    this.updateLineVoltage(sample.x, sample.z);
    this.physics.step(dt, sample.grade, sample.curvature);
    const ds = this.physics.speed * dt;
    const [sLo, sHi] = this.sLimits();
    this.s = THREE.MathUtils.clamp(this.s + ds, sLo, sHi);
    // Only kill speed when driving *into* the bumper (past the end against the buffer).
    // Allow forward departure from the terminus; do not zero just because s is at the limit.
    if (this.s <= sLo && this.physics.speed < 0) this.physics.speed = 0;
    if (this.s >= sHi && this.physics.speed > 0) this.physics.speed = 0;
    if (!Number.isFinite(this.physics.speed)) this.physics.speed = 0;
    if (!Number.isFinite(this.s)) this.s = 0;

    if (this.scenario !== 'haywire' && this.physics.speedKmh() > limit + 2) this.stats.overspeed += dt;
    if (this.physics.wheelslip) this.stats.wheelslip += dt;
    this.syncDoorCycle(dt);
    this.audio.setWheelslip(this.physics.wheelslip);
    this.audio.setMotor(this.physics.speed, this.physics.powerNotch);
    this.audio.setCurveNoise(this.physics.speed, sample.curvature);

    const p = this.track.sample(this.s);
    if (this.lrv) {
      this.placeConsist();
    } else {
      this.train.position.set(p.x, p.y, p.z);
      this.train.rotation.order = 'YXZ';
      this.train.rotation.y = p.heading + (this.physics.reverser < 0 ? Math.PI : 0);
      this.train.rotation.x = -Math.atan(p.grade);
    }

    this.updateCamera(p);
    {
      const fwd = new THREE.Vector3(0, 0, -1).applyQuaternion(this.camera.quaternion);
      const up = new THREE.Vector3(0, 1, 0).applyQuaternion(this.camera.quaternion);
      this.audio.setListener(this.camMode, this.camera.position, fwd, up, this.doorAnchor());
    }
    this.photoreal.update(this.camera, this.renderer, p);
    this.terrain.update(p.x, p.z, this.allTracks);
    this.sun.position.set(p.x + 60, p.y + 100, p.z + 30);
    this.sun.target.position.set(p.x, p.y, p.z);
    this.sun.target.updateMatrixWorld();

    this.lastAspectById.clear();
    if (this.activeLineKey === 'ion') {
      for (const sig of this.signals.lineSignals) {
        if (Math.abs(sig.s_ion - this.s) > 250) continue;
        const asp = this.signals.aspectFor(
          sig,
          this.simClock,
          this.s,
          this.physics.speedKmh(),
          dir,
          0,
        );
        this.lastAspectById.set(sig.id, asp);
      }
    }
    this.terrain.updateSignalAspects((id) => this.lastAspectById.get(id) ?? null);

    const activeX = new Set<number>();
    if (this.activeLineKey !== 'ion') {
      for (const c of this.signals.crossings) {
        if (this.signals.crossingActive(c, this.s, this.activeLineKey)) activeX.add(c.id);
      }
    }
    this.terrain.updateCrossingGates(activeX, this.simClock);
    // ditch lights flash for 15 s after the horn or while a grade crossing ahead is active
    this.lights?.update(lightsOn(this.lightsMode, this.tod), this.simClock,
      !this.lrv && (this.simClock - this.lastHornT < 15 || activeX.size > 0));

    this.weatherFx?.update(dt, this.camera);
    this.updateHud(limit, rowInfo, enf.aspect, p.heading);

    // Update minimap if available
    if (this.minimap && this.track && this.stations.stations.length > 0) {
      // Get next 2-3 stops
      const nextStops = this.stations.stations
        .filter(st => st.distance_m > this.s + 5) // at least 5m ahead
        .sort((a, b) => a.distance_m - b.distance_m)
        .slice(0, 3);

      this.minimap.draw({
        track: this.track,
        stations: this.stations.stations,
        s: this.s,
        heading: p.heading,
        nextStops
      });
    }

    this.renderer.render(this.scene, this.camera);

    if (this.s > this.sLimits()[1] - 8 && Math.abs(this.physics.speed) < 0.5) {
      this.finish();
    }
  };

  private updateCamera(p: { x: number; y: number; z: number; heading: number }) {
    if (this.lrv && this.pose) {
      const lead = this.pose.modules[0];
      const leadObj = this.lrv.modules[0];
      // Cab view: hide the opaque front glass (`windscreen` / lrvGlassFront), dest
      // sign, wipers and cab interior. Restore them for chase / side cameras.
      setCabCameraMeshVisibility(leadObj, this.camMode === 0);
      if (this.camMode === 0) {
        // Right-hand seated eye behind the windscreen opening, inboard of the wiper.
        const eye = cabEyeLocal(lead.len);
        leadObj.updateMatrixWorld();
        this.camera.position.copy(eye.applyMatrix4(leadObj.matrixWorld));
        this.tmpE.set(this.input.lookPitch, Math.PI + this.input.lookYaw, 0, 'YXZ');
        this.camQ.setFromEuler(this.tmpE);
        this.camera.quaternion.copy(leadObj.quaternion).multiply(this.camQ);
      } else if (this.camMode === 1) {
        // Chase cam: follows the lead module from behind/above
        const fx = lead.fwd.x, fz = lead.fwd.z;
        this.camera.position.set(lead.pos.x - fx * 26, lead.pos.y + 8, lead.pos.z - fz * 26);
        this.camera.lookAt(lead.pos.x + fx * 6, lead.pos.y + 2, lead.pos.z + fz * 6);
      } else {
        const mid = this.pose.modules[2];
        this.placeSideCam(mid.pos, mid.fwd.x, mid.fwd.z);
      }
      return;
    }
    // Diesel GLB: hide the windscreen panes and cab interior in cab view (CabCamera).
    setCabCameraMeshVisibility(this.train, this.camMode === 0);
    if (this.camMode === 0) {
      // Driver's eye in the loco cab window (model-local, forward = +z), see Vehicles.DIESEL_CAB_EYE.
      // v1.4.0 put the eye 7.5 m *behind* the reference inside the long hood → solid colour.
      this.train.updateMatrixWorld();
      const eye = new THREE.Vector3(DIESEL_CAB_EYE.x, DIESEL_CAB_EYE.y, DIESEL_CAB_EYE.z);
      this.camera.position.copy(eye.applyMatrix4(this.train.matrixWorld));
      this.tmpE.set(this.input.lookPitch, Math.PI + this.input.lookYaw, 0, 'YXZ');
      this.camQ.setFromEuler(this.tmpE);
      this.camera.quaternion.copy(this.train.quaternion).multiply(this.camQ);
    } else if (this.camMode === 1) {
      const hx = Math.sin(p.heading), hz = Math.cos(p.heading);
      this.camera.position.set(p.x - hx * 28, p.y + 8, p.z - hz * 28);
      this.camera.lookAt(p.x, p.y + 2, p.z);
    } else {
      const hx = Math.sin(p.heading), hz = Math.cos(p.heading);
      // centre of the consist (the reference point is near the loco front)
      const c = this.track.sample(Math.max(0, this.s - 9));
      this.placeSideCam({ x: c.x, y: c.y, z: c.z }, hx, hz);
    }
  }

  /** Platform side of a station within 150 m (null if none). */
  private nearbyPlatformSide(): 1 | -1 | null {
    const st = this.stations.nearStation(this.s, 150);
    return st?.platformSide ?? null;
  }

  /**
   * Trackside camera on the left or right of travel. In auto mode it follows the platform
   * side of a nearby station and drops to platform eye level, so the opening doors and the
   * platform are visible at left-side (island / Public Square / Willis) stops too (v1.4.2
   * was fixed on the right). V cycles auto / left / right.
   */
  private placeSideCam(c: { x: number; y: number; z: number }, fx: number, fz: number) {
    const plat = this.nearbyPlatformSide();
    const side = sideCamSide(this.sideCamMode, plat);
    const u = sideUnit(fx, fz, side);
    const onPlatform = plat !== null && side === plat;
    const lat = onPlatform ? 7 : 18, up = onPlatform ? 2.2 : 4;
    this.camera.position.set(c.x + u.x * lat, c.y + up, c.z + u.z * lat);
    this.camera.lookAt(c.x, c.y + 1.8, c.z);
  }

  private updateHud(limit: number, row: string, aspect: SignalAspect | null, heading: number) {
    const p = this.physics;
    const next = this.stations.nextStation(this.s);
    const distM = next ? next.distance_m - this.s : null;
    const eta = next && distM != null ? etaSeconds(distM, p.speed) : null;
    const dir: 1 | -1 = p.reverser === 0 ? (p.speed >= 0 ? 1 : -1) : p.reverser;
    const ahead = this.signals.nearestAhead(this.s, dir, 400);
    let signalDist: number | null = null;
    if (ahead) {
      signalDist = dir > 0 ? ahead.s_ion - this.s : this.s - ahead.s_ion;
    }
    const doorSide = this.doors.phase !== 'closed' ? (this.doorSide() < 0 ? 'L' : 'R') : '';
    const refSNow = this.ionForwardS();
    const inStreet =
      this.activeLineKey === 'ion' &&
      (row === 'street' || (row === 'station' && this.row.isStreetBand(refSNow)));
    const haywire = this.scenario === 'haywire';
    const atpMode = haywire || !p.electric || this.activeLineKey !== 'ion' ? '—' : (inStreet ? 'LOS' : 'ATP');
    const nxt = haywire ? null : this.track.nextLimitChange(this.s);
    const nextLimitKmh = nxt && nxt.s > this.s ? nxt.kmh : null;
    const nextLimitDistM = nxt && nxt.s > this.s ? nxt.s - this.s : null;
    const ps = this.powerSample;
    const h = Math.floor(this.simClock / 3600) % 24;
    const m = Math.floor((this.simClock % 3600) / 60);
    const sec = Math.floor(this.simClock % 60);
    const clock = `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(sec).padStart(2, '0')}`;
    const v = Math.max(0, Math.ceil(p.vigilanceTimer));
    const state: CabHudState = {
      speedKmh: p.speedKmh(),
      limitKmh: haywire ? Infinity : limit,
      overspeed: haywire ? false : (p.overspeedPenalty || p.speedKmh() > limit + 2),
      atpMode,
      nextLimitKmh: haywire ? null : nextLimitKmh,
      nextLimitDistM: haywire ? null : nextLimitDistM,
      signalAspect: aspect,
      signalDistM: signalDist,
      nextStation: next ? next.name : '—',
      nextDistM: distM,
      etaLabel: eta != null ? formatEta(eta) : '',
      doorsOpen: p.doorsOpen,
      doorSide: doorSide as 'L' | 'R' | '',
      doorPhase: this.doors.phase,
      reverser: reverserLabel(p.reverser),
      powerNotch: p.powerNotch,
      brakeNotch: p.brakeNotch,
      holdBrake: p.holdBrake,
      emergencyBrake: p.emergencyBrake,
      slip: p.wheelslip,
      sand: p.sandActive(),
      horn: this.simClock - this.lastHornT < 0.7,
      lights: lightsLabel(this.lightsMode, this.tod),
      pantoUp: p.pantographUp,
      electric: p.electric,
      clock,
      vigilance: p.deadmanOk ? `Vig ${v}s` : 'VIG FAIL',
      blocked: p.powerBlockedReason(),
      weather: this.weatherLabel(),
      row: row === 'street' ? 'Street' : row === 'station' ? 'Station' : 'Reserved',
      voltageV: ps?.voltageV ?? p.lineVoltage,
      currentA: ps?.currentA ?? 0,
      powerKw: ps?.powerKw ?? 0,
      auxKw: ps?.auxKw ?? 0,
      dumpedKw: ps?.dumpedKw ?? 0,
      band: ps?.band ?? 'nominal',
      nearest: ps?.nearest ?? null,
      section: ps?.section ?? '—',
    };
    renderCabHud(this.hud, state);
    if (this.hud.sideCam && this.camMode === 2) this.hud.sideCam.textContent = `Side cam ${this.sideCamMode}`;
    else if (this.hud.sideCam) this.hud.sideCam.textContent = '';
    if (this.hud.ionVal) {
      this.hud.ionVal.textContent = this.photoreal.root.parent ? 'Photoreal tiles' : 'OSM / DEM';
    }
    void heading;
  }

  private weatherLabel() {
    if (this.hud.weather) {
      // keep previous wording if updateHud used a more detailed label
    }
    const w = this.weather;
    return w === 'rain' ? 'Rain' : w === 'snow' ? 'Snow' : 'Dry';
  }

  private updateLineVoltage(x: number, z: number) {
    if (!this.physics.electric) {
      this.powerSample = null;
      return;
    }
    const [lon, lat] = localToLonLat(x, z);
    const tractionW = tractionPowerFromForces({
      electric: true,
      pantographUp: this.physics.pantographUp,
      speedMs: this.physics.speed,
      teN: this.physics.lastTeN(),
      serviceBrakeN: this.physics.lastRegenBrakeN(),
    });
    this.powerSample = samplePower({
      lat, lon,
      tractionPowerW: tractionW,
      pantographUp: this.physics.pantographUp,
    });
    this.physics.lineVoltage = this.powerSample.voltageV;
  }

  private installTpssProps(electric: boolean) {
    if (this.tpssGroup) {
      this.scene.remove(this.tpssGroup);
      this.tpssGroup = null;
    }
    const root = this.hud.hudRoot ?? document.getElementById('hud');
    if (root) {
      root.classList.toggle('elec-hidden', !electric || !this.elecVisible);
      root.classList.toggle('tcms-hidden', !this.tcmsVisible);
    }
    if (!electric) return;
    const groundAt = (x: number, z: number) => this.terrain.ground.exactHeight(x, z);
    const group = buildTpssProps(groundAt);
    if (this.track) {
      const tr = this.track;
      nudgeTpssOffTrack(group, (x, z) => {
        const s = tr.nearestSLocal(x, z);
        const p = tr.sample(s);
        return { x: p.x, z: p.z, heading: p.heading };
      }, groundAt);
    }
    this.tpssGroup = group;
    this.scene.add(group);
  }

  private syncPanelVisibility() {
    const root = this.hud.hudRoot ?? document.getElementById('hud');
    if (!root) return;
    root.classList.toggle('tcms-hidden', !this.tcmsVisible);
    root.classList.toggle('elec-hidden', !this.elecVisible || (this.physics && !this.physics.electric));
  }

  /** Blank the HUD while a route loads (no stale values from the previous run). */
  private resetHud() {
    const dash = (el?: HTMLElement) => { if (el) el.textContent = '—'; };
    for (const k of ['speedVal', 'powerVal', 'brakeVal', 'limitVal', 'signalVal', 'clock', 'voltage', 'reverser', 'rowVal', 'vigVal']) dash(this.hud[k]);
    if (this.hud.speedVal) this.hud.speedVal.textContent = '0';
    if (this.hud.nextStation) this.hud.nextStation.textContent = 'Loading route…';
    if (this.hud.doors) this.hud.doors.textContent = '';
    if (this.hud.panto) this.hud.panto.textContent = '';
    if (this.hud.slip) this.hud.slip.className = 'lamp off';
    if (this.hud.blockVal) {
      this.hud.blockVal.textContent = '';
      this.hud.blockVal.parentElement?.classList.add('hidden');
    }
  }

  /**
   * Headless cab-view diagnosis: eye, lead length, and meshes along the look
   * direction. Used by the box screenshot script (`?cabprobe=1`).
   */
  cabProbe(): {
    camMode: number;
    leadLen: number | null;
    eyeLocal: { x: number; y: number; z: number } | null;
    camWorld: { x: number; y: number; z: number };
    fwd: { x: number; y: number; z: number };
    hits: { name: string; parent: string; dist: number; visible: boolean }[];
    nearby: { name: string; parent: string; dist: number; visible: boolean }[];
    leadOriginWorld: { x: number; y: number; z: number } | null;
    leadPlusZWorld: { x: number; y: number; z: number } | null;
  } {
    const cam = this.camera;
    const fwd = new THREE.Vector3(0, 0, -1).applyQuaternion(cam.quaternion);
    const lead = this.pose?.modules[0];
    const leadObj = this.lrv?.modules[0];
    const eyeLocal = lead ? cabEyeLocal(lead.len) : null;
    const ray = new THREE.Raycaster(cam.position.clone(), fwd.clone().normalize(), 0, 8);
    ray.camera = cam;
    const hits: THREE.Intersection[] = [];
    if (leadObj) {
      leadObj.traverse((o) => {
        const mesh = o as THREE.Mesh;
        if (!mesh.isMesh) return;
        const part = ray.intersectObject(mesh, false);
        if (part.length) hits.push(...part);
      });
      hits.sort((a, b) => a.distance - b.distance);
    }
    const nearby: { name: string; parent: string; dist: number; visible: boolean }[] = [];
    if (leadObj) {
      leadObj.updateMatrixWorld();
      leadObj.traverse((o) => {
        const mesh = o as THREE.Mesh;
        if (!mesh.isMesh) return;
        const wp = new THREE.Vector3();
        mesh.getWorldPosition(wp);
        const d = wp.distanceTo(cam.position);
        if (d < 2.5) {
          nearby.push({
            name: mesh.name || '(unnamed)',
            parent: mesh.parent?.name || '',
            dist: Math.round(d * 1000) / 1000,
            visible: mesh.visible,
          });
        }
      });
      nearby.sort((a, b) => a.dist - b.dist);
    }
    let leadOriginWorld: { x: number; y: number; z: number } | null = null;
    let leadPlusZWorld: { x: number; y: number; z: number } | null = null;
    if (leadObj) {
      leadObj.updateMatrixWorld();
      const o = new THREE.Vector3(0, 0, 0).applyMatrix4(leadObj.matrixWorld);
      const z = new THREE.Vector3(0, 0, 1).applyMatrix4(leadObj.matrixWorld);
      leadOriginWorld = { x: o.x, y: o.y, z: o.z };
      leadPlusZWorld = { x: z.x, y: z.y, z: z.z };
    }
    return {
      camMode: this.camMode,
      leadLen: lead?.len ?? null,
      eyeLocal: eyeLocal ? { x: eyeLocal.x, y: eyeLocal.y, z: eyeLocal.z } : null,
      camWorld: { x: cam.position.x, y: cam.position.y, z: cam.position.z },
      fwd: { x: fwd.x, y: fwd.y, z: fwd.z },
      hits: hits.slice(0, 16).map((h) => ({
        name: h.object.name || '(unnamed)',
        parent: h.object.parent?.name || '',
        dist: Math.round(h.distance * 1000) / 1000,
        visible: h.object.visible,
      })),
      nearby,
      leadOriginWorld,
      leadPlusZWorld,
    };
  }

  stop() {
    this.running = false;
    this.input.capturing = false;
    this.photoreal.showAttribution(false);
    this.tutorial.skip();
    if (this.windshield) this.windshield.className = '';
  }

  private finish() {
    this.running = false;
    this.input.capturing = false;
    this.finished = true;
    this.audio.setWheelslip(false);
    const elapsed = (performance.now() - this.stats.started) / 1000;
    const last = this.stations.stations[this.stations.stations.length - 1];
    const stopErr = Math.abs(this.s - last.distance_m);
    this.stats.stopAcc.push(stopErr);
    const html = `<h1>End of run</h1>
      <p>${this.track.name}</p>
      <ul>
        <li>Stop accuracy at terminus: ${stopErr.toFixed(1)} m</li>
        <li>Time over speed limit: ${this.stats.overspeed.toFixed(1)} s</li>
        <li>Wheelslip time: ${this.stats.wheelslip.toFixed(1)} s</li>
        <li>Red-signal violations: ${this.stats.redLights}</li>
        <li>Elapsed: ${(elapsed / 60).toFixed(1)} min</li>
      </ul>
      <button id="againBtn" type="button">Back to menu</button>`;
    this.onEnd?.(html);
  }
}
