<!DOCTYPE html>
<html lang="hi">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
<title>JARVESH - Parkour Rush</title>
<style>
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
html,body{margin:0;height:100%;overflow:hidden;background:#050b14;color:#e6f1ff;font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;user-select:none;-webkit-user-select:none;touch-action:manipulation}
#gl{position:fixed;inset:0;width:100%;height:100%;display:block}
.hidden{display:none !important}
.overlay{position:fixed;inset:0;display:flex;align-items:center;justify-content:center;padding:14px;background:rgba(5,11,20,.7);backdrop-filter:blur(3px);z-index:10;overflow-y:auto}
.panel{width:100%;max-width:440px;background:#101b2b;border:1px solid #29415e;border-radius:16px;padding:18px;text-align:center;box-shadow:0 10px 40px #000a}
h1{margin:4px 0 2px;font-size:1.8rem;letter-spacing:3px;color:#36b7ff;text-shadow:0 0 14px #168bd0aa}
.sub{color:#9ab0c9;font-size:.85rem;margin:6px 0 12px}
.card{background:#0b1523;border:1px solid #29415e;border-radius:12px;padding:12px;margin:10px 0}
.card h3{margin:0 0 8px;font-size:.95rem;color:#7dd3fc}
input,select{background:#091321;color:#fff;border:1px solid #35506f;border-radius:9px;padding:11px;font-size:1rem}
.row{display:flex;gap:8px;justify-content:center;flex-wrap:wrap;margin:6px 0;align-items:center}
.row input,.row select{flex:1;min-width:120px}
#name{width:100%;margin-bottom:4px}
button{background:#168bd0;color:#fff;border:0;border-radius:10px;padding:11px 16px;font-weight:700;cursor:pointer;font-size:.95rem}
button:disabled{opacity:.4;cursor:not-allowed}
button.green{background:#176b4d}
button.red{background:#a83245}
button.ghost{background:transparent;border:1px solid #36b7ff;color:#7dd3fc}
.maps{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:6px 0}
.mapbtn{background:#0b1523;border:2px solid #29415e;color:#e6f1ff;border-radius:12px;padding:10px 4px;font-weight:600;font-size:.75rem;line-height:1.3}
.mapbtn.sel{border-color:#39ff88;box-shadow:0 0 12px #39ff8844;background:#0f2a22}
.mapbtn .mi{display:block;font-size:1.6rem}
.mapbtn small{display:block;color:#9ab0c9;font-weight:400}
.err{color:#ff6b6b;min-height:1.2em;font-size:.9rem;margin:6px 0}
.links{margin-top:12px;font-size:.85rem}
.links a{color:#7dd3fc}
.code{font-size:2.2rem;font-weight:800;letter-spacing:6px;color:#ffd166;margin:6px 0}
.invite{font-size:.75rem;color:#8ba3c7;word-break:break-all;margin-bottom:8px}
ul{list-style:none;padding:0;margin:6px 0;text-align:left}
li{display:flex;align-items:center;gap:8px;padding:8px 10px;background:#091321;border:1px solid #1f2a44;border-radius:9px;margin:5px 0;font-size:.9rem}
.dot{width:14px;height:14px;border-radius:50%;flex:0 0 14px}
.tag{margin-left:auto;font-size:.7rem;color:#ffd166;font-weight:700}
.status{color:#7dd3fc;font-size:.95rem;min-height:1.3em;margin:8px 0}

.hud{position:fixed;inset:0;pointer-events:none;z-index:5}
.hud-top{position:absolute;top:10px;left:10px;right:10px;display:flex;justify-content:space-between;align-items:flex-start;gap:8px}
.stat{background:#0b1523cc;border:1px solid #29415e;border-radius:10px;padding:6px 10px;text-align:center;font-size:.7rem;color:#9ab0c9}
.stat b{display:block;font-size:1.15rem;color:#ffd166;letter-spacing:1px}
.chipbtn{pointer-events:auto;background:#0b1523cc;border:1px solid #29415e;padding:8px 10px;font-size:1rem}
.progress{position:absolute;top:82px;left:10px;right:10px;height:10px;background:#0b1523cc;border:1px solid #29415e;border-radius:6px}
#progFill{height:100%;width:0;background:linear-gradient(90deg,#00e5ff,#39ff88);border-radius:6px}
.ticks i{position:absolute;top:-4px;width:2px;height:18px;background:#ffd166;margin-left:-1px}
.chips{position:absolute;top:104px;left:10px;right:10px;display:flex;flex-wrap:wrap;gap:6px}
.chip{background:#0b1523cc;border:1px solid #29415e;border-left:4px solid #36b7ff;border-radius:7px;padding:3px 8px;font-size:.75rem}
.banner{position:absolute;top:30%;left:0;right:0;text-align:center;font-size:2rem;font-weight:900;letter-spacing:3px;color:#ffd166;text-shadow:0 0 18px #000,0 0 6px #ff8c42;opacity:0;transform:scale(.8);transition:opacity .2s,transform .2s}
.banner.show{opacity:1;transform:scale(1)}
.countdown{position:fixed;inset:0;display:flex;align-items:center;justify-content:center;pointer-events:none;z-index:8}
#cdNum{font-size:7rem;font-weight:900;color:#36b7ff;text-shadow:0 0 30px #168bd0;animation:pop .5s ease-out}
@keyframes pop{from{transform:scale(1.6);opacity:.2}to{transform:scale(1);opacity:1}}
.toast{position:fixed;top:64px;left:50%;transform:translateX(-50%);background:#101b2bee;border:1px solid #36b7ff;color:#ffd166;padding:9px 14px;border-radius:10px;font-size:.9rem;z-index:20;opacity:0;transition:opacity .25s;pointer-events:none;white-space:nowrap}
.toast.show{opacity:1}

.joy{position:absolute;left:16px;bottom:16px;width:150px;height:150px;border-radius:50%;background:#0b1523aa;border:2px solid #36b7ff;pointer-events:auto;touch-action:none}
.joy::after{content:"";position:absolute;left:50%;top:50%;width:8px;height:8px;margin:-4px 0 0 -4px;border-radius:50%;background:#36b7ff}
.joyKnob{position:absolute;left:50%;top:50%;width:64px;height:64px;margin:-32px 0 0 -32px;border-radius:50%;background:#36b7ff99;border:2px solid #7dd3fc;box-shadow:0 0 14px #36b7ff66}
.jumpBtn{position:absolute;right:16px;bottom:16px;width:126px;height:126px;border-radius:50%;background:#176b4dcc;border:2px solid #39ff88;color:#fff;font-size:1.1rem;font-weight:800;letter-spacing:2px;pointer-events:auto;touch-action:none;padding:0;box-shadow:0 0 18px #39ff8855}
.jumpBtn:active{transform:scale(.95)}
@media(max-height:520px){.joy{width:120px;height:120px}.joyKnob{width:50px;height:50px;margin:-25px 0 0 -25px}.jumpBtn{width:100px;height:100px}}
@media(min-width:900px){.joy,.jumpBtn{opacity:.75}}
</style>
</head>
<body>

<canvas id="gl"></canvas>

<div id="hud" class="hud hidden">
  <div class="hud-top">
    <div class="stat">TIME<b id="timer">0.00</b></div>
    <div class="stat">ROOM<b id="hudCode">-----</b></div>
    <div style="display:flex;gap:6px">
      <button id="soundBtn" class="chipbtn" title="Sound on/off">🔊</button>
      <button id="quitBtn" class="chipbtn" title="Race chhodein">✕</button>
    </div>
  </div>
  <div class="progress">
    <div id="progFill"></div>
    <div id="ticks" class="ticks"></div>
  </div>
  <div id="hudInfo" class="chips"></div>
  <div id="banner" class="banner"></div>

  <div id="joy" class="joy"><div id="joyKnob" class="joyKnob"></div></div>
  <button id="jumpBtn" class="jumpBtn">JUMP</button>
</div>

<div id="countdown" class="countdown hidden"><div id="cdNum">3</div></div>
<div id="toast" class="toast"></div>

<div id="menu" class="overlay">
  <div class="panel">
    <h1>PARKOUR RUSH</h1>
    <div class="sub">3D minecart race · Solo ya Multiplayer (2 se 10 players)</div>
    <input id="name" maxlength="20" placeholder="Aapka naam" autocomplete="off">

    <div class="card">
      <h3>🗺️ Map chunein</h3>
      <div id="mapPick" class="maps"></div>
      <div class="sub" id="mapInfo"></div>
    </div>

    <div class="card">
      <h3>🤖 Computer ke against (Solo)</h3>
      <div class="row">
        <select id="diffSel">
          <option value="easy">Easy</option>
          <option value="medium" selected>Medium</option>
          <option value="hard">Hard</option>
        </select>
        <button id="soloBtn" class="green">SOLO START</button>
      </div>
    </div>
    <div class="card">
      <h3>👥 Multiplayer (Room)</h3>
      <button id="createBtn" class="green" style="width:100%">ROOM BANAYEIN</button>
      <div class="row" style="margin-top:8px">
        <input id="joinCode" maxlength="5" placeholder="ROOM CODE" autocomplete="off" style="text-transform:uppercase;letter-spacing:3px;text-align:center">
        <button id="joinBtn" class="ghost">JOIN</button>
      </div>
    </div>
    <p id="menuErr" class="err"></p>
    <div class="links"><a href="/games">← Games</a> · <a href="/">JARVESH</a></div>
  </div>
</div>

<div id="lobby" class="overlay hidden">
  <div class="panel">
    <div class="sub" id="lobbyMode">Connect ho raha hai...</div>
    <div class="sub" id="lobbyMap"></div>
    <div class="code" id="lobbyCode">-----</div>
    <div id="inviteWrap">
      <div class="invite" id="inviteBox"></div>
      <button id="copyBtn" class="ghost">INVITE LINK COPY</button>
    </div>
    <div class="card">
      <h3>Players</h3>
      <ul id="plist"></ul>
    </div>
    <p class="status" id="lobbyStatus"></p>
    <div class="row"><button id="startBtn" class="green">RACE START</button></div>
    <p class="sub" id="waitMsg"></p>
    <div class="row"><button id="leaveLobby" class="red">MENU</button></div>
    <p class="sub">Keyboard: ← → (ya A / D) lane · ↑ / W / Space jump · Mobile: left joystick se lane, right JUMP button</p>
  </div>
</div>

<div id="result" class="overlay hidden">
  <div class="panel">
    <h1 id="resultTitle">Result</h1>
    <div class="sub" id="resultSub"></div>
    <div class="card">
      <h3>Ranking</h3>
      <ul id="resultList"></ul>
    </div>
    <div class="row">
      <button id="againBtn" class="green">PLAY AGAIN</button>
      <button id="resultMenu" class="ghost">MENU</button>
    </div>
  </div>
</div>

<script src="https://cdn.jsdelivr.net/npm/three@0.128.0/build/three.min.js"></script>
<script>
(function(){
'use strict';

const $ = id => document.getElementById(id);

// ---------- Map themes (3D look for each map) ----------
const MAP_THEMES = {
  city: {
    name: 'City Rush', icon: '🏙️',
    bg: 0x07142a, fog: 0x07142a, fogNear: 45, fogFar: 160,
    ambient: 0x8fb3ff, sun: 0xffffff, lamp: 0xffe9b0,
    floor: 0x16233d, sep: 0x2b4a78, rail: 0xb9c6d8, sleeper: 0x5a3d2b,
    pillar: 0x1d3556, accentA: 0x168bd0, accentB: 0xff4d8d,
    wall: 0xff4d8d, bar: 0xff8c42, gate: 0xffd166, finish: 0x39ff88
  },
  desert: {
    name: 'Desert Dash', icon: '🏜️',
    bg: 0x3a2412, fog: 0x6b4321, fogNear: 40, fogFar: 170,
    ambient: 0xffd9a0, sun: 0xffe2b0, lamp: 0xffd08a,
    floor: 0xc9a25a, sep: 0x8a6a3a, rail: 0xd9d2c0, sleeper: 0x6b4423,
    pillar: 0x8a5a2b, accentA: 0xffb347, accentB: 0xff7b3a,
    wall: 0xc2410c, bar: 0xffb347, gate: 0xffe08a, finish: 0x7dff6a
  },
  space: {
    name: 'Space Track', icon: '🌌',
    bg: 0x03000f, fog: 0x03000f, fogNear: 50, fogFar: 180,
    ambient: 0x7a6cff, sun: 0xbfb4ff, lamp: 0xa0c8ff,
    floor: 0x0a0a2a, sep: 0x00ffd5, rail: 0x9aa6ff, sleeper: 0x1c1040,
    pillar: 0x1c1040, accentA: 0x00ffd5, accentB: 0xff00e5,
    wall: 0xff00e5, bar: 0x00ffd5, gate: 0xffd166, finish: 0x00ffd5
  }
};

const DEFAULT_MAPS = [
  { id: 'city', name: 'City Rush', length: 240 },
  { id: 'desert', name: 'Desert Dash', length: 180 },
  { id: 'space', name: 'Space Track', length: 300 }
];
let mapList = DEFAULT_MAPS.slice();
let selectedMap = 'city';

// Track settings: server state se update hote hain
let TRACK = 240;
let CPS = [60, 120, 180];
let curMapId = null;

const LANE_W = 2.4;
const laneX = l => (l - 1) * LANE_W;
const GRAVITY = 20;
const JUMP_V = 8.5;
const BASE_SPEED = 12;
const STUMBLE_TIME = 0.8;
const STUMBLE_MUL = 0.35;
const SEND_EVERY = 0.1;
const FIRST_OBS_Z = 16;

// ---------- State ----------
let ws = null;
let roomCode = '';
let myPid = null;
let myMode = 'multi';
let isHost = false;
let serverState = null;
let lastStatus = 'menu';
let raceRunning = false;
let raceStartPerf = 0;
let raceEndPerf = 0;
let progressTimer = 0;
let shake = 0;
let lastCd = null;
let soundOn = true;
let animPhase = 0;
let lastFrame = performance.now();
let bannerTimer = null;
let toastTimer = null;
let resultTimer = null;
let soloTimer = null;

let obstacles = [];
let worldGroup = null;
let obstacleGroup = null;
let renderer = null;
let scene = null;
let camera = null;
let ambLight = null;
let sunLight = null;
let myCart = null;
let others = {};

function freshLocal() {
  return {
    z: 0, prevZ: 0, targetLane: 1, x: 0, y: 0, vy: 0,
    onGround: true, stumble: 0, jumpQ: false,
    cp: CPS.map(() => false), finished: false, tilt: 0
  };
}
let me = freshLocal();

function theme() {
  return MAP_THEMES[curMapId] || MAP_THEMES.city;
}

// ---------- Seeded random (same obstacles for everyone in one room) ----------
function seedFrom(str) {
  let h = 1779033703 ^ str.length;
  for (let i = 0; i < str.length; i++) {
    h = Math.imul(h ^ str.charCodeAt(i), 3432918353);
    h = (h << 13) | (h >>> 19);
  }
  return (h >>> 0) || 1;
}

function mulberry(a) {
  return function () {
    a |= 0;
    a = a + 0x6D2B79F5 | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = t + Math.imul(t ^ (t >>> 7), 61 | t) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// ---------- Sound (Web Audio, no files) ----------
let audioCtx = null;
let rumbleOsc = null;

function ac() {
  if (!audioCtx) {
    const AC = window.AudioContext || window.webkitAudioContext;
    if (AC) audioCtx = new AC();
  }
  if (audioCtx && audioCtx.state === 'suspended') audioCtx.resume();
  return audioCtx;
}

function tone(freq, dur, type, vol, slideTo, delay) {
  const c = ac();
  if (!c || !soundOn) return;
  const t = c.currentTime + (delay || 0);
  const o = c.createOscillator();
  const g = c.createGain();
  o.type = type || 'sine';
  o.frequency.setValueAtTime(freq, t);
  if (slideTo) o.frequency.exponentialRampToValueAtTime(slideTo, t + dur);
  g.gain.setValueAtTime(vol || 0.15, t);
  g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
  o.connect(g);
  g.connect(c.destination);
  o.start(t);
  o.stop(t + dur + 0.02);
}

function sfxJump() { tone(420, 0.22, 'sine', 0.18, 900); }
function sfxStumble() { tone(160, 0.35, 'square', 0.15, 60); }
function sfxCheckpoint() { tone(660, 0.12, 'square', 0.12); tone(880, 0.2, 'sine', 0.14, null, 0.12); }
function sfxBeep(go) { tone(go ? 1320 : 880, go ? 0.4 : 0.12, 'square', 0.12); }
function sfxLane() { tone(900, 0.05, 'square', 0.08); tone(500, 0.07, 'triangle', 0.06, null, 0.04); }
function sfxFanfare() {
  [523, 659, 784, 1046].forEach((f, i) => tone(f, 0.25, 'triangle', 0.18, null, i * 0.12));
}

function startRumble() {
  const c = ac();
  if (!c || !soundOn || rumbleOsc) return;
  const o = c.createOscillator();
  const f = c.createBiquadFilter();
  const g = c.createGain();
  o.type = 'sawtooth';
  o.frequency.value = 58;
  f.type = 'lowpass';
  f.frequency.value = 180;
  g.gain.value = 0.035;
  o.connect(f);
  f.connect(g);
  g.connect(c.destination);
  o.start();
  rumbleOsc = o;
}

function stopRumble() {
  if (!rumbleOsc) return;
  try { rumbleOsc.stop(); } catch (e) {}
  rumbleOsc = null;
}

// ---------- 3D setup ----------
function initGL() {
  if (typeof THREE === 'undefined') {
    $('menuErr').textContent = '3D library load nahi hui. Internet check karein.';
    return false;
  }

  renderer = new THREE.WebGLRenderer({ canvas: $('gl'), antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setSize(innerWidth, innerHeight);

  scene = new THREE.Scene();
  camera = new THREE.PerspectiveCamera(70, innerWidth / innerHeight, 0.1, 400);

  ambLight = new THREE.AmbientLight(0x8fb3ff, 0.6);
  scene.add(ambLight);
  sunLight = new THREE.DirectionalLight(0xffffff, 0.8);
  sunLight.position.set(5, 14, -4);
  scene.add(sunLight);

  myCart = makeCart('#00e5ff', true);
  scene.add(myCart.group);

  return true;
}

function makeCart(color, isMe) {
  const group = new THREE.Group();
  const lam = (c, e) => new THREE.MeshLambertMaterial({ color: c, emissive: e || 0x000000 });

  const body = new THREE.Mesh(new THREE.BoxGeometry(1.5, 0.5, 1.9), lam(color));
  body.position.set(0, 0.55, 0);
  group.add(body);

  const rim = new THREE.Mesh(new THREE.BoxGeometry(1.62, 0.14, 2.02), lam(0x4a4f66));
  rim.position.set(0, 0.86, 0);
  group.add(rim);

  const inside = new THREE.Mesh(new THREE.BoxGeometry(1.3, 0.08, 1.7), lam(0x0d1424));
  inside.position.set(0, 0.78, 0);
  group.add(inside);

  const chassis = new THREE.Mesh(new THREE.BoxGeometry(1.2, 0.12, 1.8), lam(0x2a2f44));
  chassis.position.set(0, 0.25, 0);
  group.add(chassis);

  const wheelMat = lam(0x111111);
  [-0.6, 0.6].forEach(x => [-0.7, 0.7].forEach(z => {
    const w = new THREE.Mesh(new THREE.BoxGeometry(0.16, 0.16, 0.16), wheelMat);
    w.position.set(x, 0.14, z);
    group.add(w);
  }));

  const rider = new THREE.Group();
  rider.position.set(0, 0.78, 0);
  const torso = new THREE.Mesh(new THREE.BoxGeometry(0.6, 0.7, 0.4), lam(color));
  torso.position.set(0, 0.45, 0);
  const head = new THREE.Mesh(new THREE.BoxGeometry(0.42, 0.42, 0.42), lam(0xffe0bd));
  head.position.set(0, 1.0, 0);
  rider.add(torso, head);
  group.add(rider);

  const cart = { group: group, rider: rider, phase: 0, label: null, lamp: null };

  if (isMe) {
    const lamp = new THREE.PointLight(0xffe9b0, 0.9, 14);
    lamp.position.set(0, 1.4, 1.4);
    group.add(lamp);
    cart.lamp = lamp;
  }

  return cart;
}

function makeLabel(text, color) {
  const cv = document.createElement('canvas');
  cv.width = 256;
  cv.height = 64;
  const ctx = cv.getContext('2d');
  ctx.fillStyle = 'rgba(5,11,20,0.75)';
  ctx.fillRect(0, 0, 256, 64);
  ctx.strokeStyle = color;
  ctx.lineWidth = 4;
  ctx.strokeRect(2, 2, 252, 60);
  ctx.fillStyle = '#ffffff';
  ctx.font = 'bold 30px Arial';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(String(text).slice(0, 14), 128, 34);
  const tex = new THREE.CanvasTexture(cv);
  const mat = new THREE.SpriteMaterial({ map: tex, transparent: true, depthTest: false });
  const s = new THREE.Sprite(mat);
  s.scale.set(2.8, 0.7, 1);
  s.position.set(0, 3.0, 0);
  return s;
}

function applyTheme() {
  const t = theme();
  scene.background = new THREE.Color(t.bg);
  scene.fog = new THREE.Fog(t.fog, t.fogNear, t.fogFar);
  ambLight.color.setHex(t.ambient);
  sunLight.color.setHex(t.sun);
  if (myCart && myCart.lamp) myCart.lamp.color.setHex(t.lamp);
}

function addGate(z, color, isFinish) {
  const mat = new THREE.MeshLambertMaterial({ color: color, emissive: color, emissiveIntensity: 0.3 });
  const beam = new THREE.Mesh(new THREE.BoxGeometry(7.6, 0.35, 0.35), mat);
  beam.position.set(0, 4.2, z);
  worldGroup.add(beam);
  [-3.8, 3.8].forEach(x => {
    const p = new THREE.Mesh(new THREE.BoxGeometry(0.35, 4.2, 0.35), mat);
    p.position.set(x, 2.1, z);
    worldGroup.add(p);
  });
  if (isFinish) {
    const top = new THREE.Mesh(new THREE.BoxGeometry(8.2, 0.6, 0.5), mat);
    top.position.set(0, 5.0, z);
    worldGroup.add(top);
  }
}

function addStars(startZ, len) {
  const count = 600;
  const arr = new Float32Array(count * 3);
  for (let i = 0; i < count; i++) {
    arr[i * 3] = (Math.random() - 0.5) * 140;
    arr[i * 3 + 1] = 8 + Math.random() * 60;
    arr[i * 3 + 2] = startZ - 20 + Math.random() * (len + 80);
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(arr, 3));
  const pts = new THREE.Points(geo, new THREE.PointsMaterial({ color: 0xffffff, size: 0.35 }));
  worldGroup.add(pts);
}

function addDesert(len) {
  const sun = new THREE.Mesh(
    new THREE.SphereGeometry(6, 24, 16),
    new THREE.MeshBasicMaterial({ color: 0xffcc66, fog: false })
  );
  sun.position.set(-20, 30, TRACK + 90);
  worldGroup.add(sun);

  const duneMat = new THREE.MeshLambertMaterial({ color: 0xb8864b });
  for (let i = 0; i < 14; i++) {
    const side = i % 2 ? 1 : -1;
    const dune = new THREE.Mesh(new THREE.SphereGeometry(3 + Math.random() * 3, 14, 10), duneMat);
    dune.scale.set(1.6, 0.35, 1.2);
    dune.position.set(side * (10 + Math.random() * 6), 0, -12 + Math.random() * len);
    worldGroup.add(dune);
  }
}

// Track ka poora world (floor, lanes, pillars, rails, gates, decor)
function buildWorld() {
  const t = theme();
  if (worldGroup) scene.remove(worldGroup);
  worldGroup = new THREE.Group();
  scene.add(worldGroup);

  const startZ = -12;
  const len = TRACK + 40;
  const midZ = startZ + len / 2;

  const floor = new THREE.Mesh(
    new THREE.PlaneGeometry(18, len),
    new THREE.MeshLambertMaterial({ color: t.floor })
  );
  floor.rotation.x = -Math.PI / 2;
  floor.position.set(0, 0, midZ);
  worldGroup.add(floor);

  const sepMat = new THREE.MeshBasicMaterial({ color: t.sep });
  [-1.2, 1.2, -3.6, 3.6].forEach(x => {
    const m = new THREE.Mesh(new THREE.BoxGeometry(0.05, 0.02, len), sepMat);
    m.position.set(x, 0.01, midZ);
    worldGroup.add(m);
  });

  const pillarMat = new THREE.MeshLambertMaterial({ color: t.pillar });
  const geoPillar = new THREE.BoxGeometry(0.6, 4, 0.6);
  const geoTop = new THREE.BoxGeometry(0.8, 0.3, 0.8);
  const topA = new THREE.MeshLambertMaterial({ color: t.accentA, emissive: t.accentA, emissiveIntensity: 0.6 });
  const topB = new THREE.MeshLambertMaterial({ color: t.accentB, emissive: t.accentB, emissiveIntensity: 0.6 });
  let idx = 0;
  for (let z = startZ; z < startZ + len; z += 6) {
    [-7.5, 7.5].forEach((x, side) => {
      const p = new THREE.Mesh(geoPillar, pillarMat);
      p.position.set(x, 2, z);
      worldGroup.add(p);
      const top = new THREE.Mesh(geoTop, ((idx + side) % 2) ? topA : topB);
      top.position.set(x, 4.15, z);
      worldGroup.add(top);
    });
    idx++;
  }

  const railMat = new THREE.MeshLambertMaterial({ color: t.rail, emissive: 0x203040 });
  const railGeo = new THREE.BoxGeometry(0.12, 0.12, len);
  [-2.4, 0, 2.4].forEach(lx => {
    [-0.45, 0.45].forEach(o => {
      const r = new THREE.Mesh(railGeo, railMat);
      r.position.set(lx + o, 0.06, midZ);
      worldGroup.add(r);
    });
  });

  const sleeperMat = new THREE.MeshLambertMaterial({ color: t.sleeper });
  const sleeperGeo = new THREE.BoxGeometry(3.6, 0.06, 0.3);
  for (let z = startZ; z < startZ + len; z += 1.5) {
    const s = new THREE.Mesh(sleeperGeo, sleeperMat);
    s.position.set(0, 0.03, z);
    worldGroup.add(s);
  }

  CPS.forEach(c => addGate(c, t.gate, false));
  addGate(TRACK, t.finish, true);

  if (curMapId === 'space') addStars(startZ, len);
  if (curMapId === 'desert') addDesert(len);

  obstacleGroup = new THREE.Group();
  worldGroup.add(obstacleGroup);
}

// Obstacles: 'wall' (lane badlo) aur 'bar' (jump karo). Room code se seeded.
function buildTrack(seedStr) {
  const t = theme();
  obstacles = [];
  const rnd = mulberry(seedFrom(seedStr || 'preview'));
  let z = FIRST_OBS_Z;
  while (z < TRACK - 12) {
    const nearGate = CPS.some(c => Math.abs(c - z) < 3) || Math.abs(TRACK - z) < 3;
    if (!nearGate) {
      if (rnd() < 0.55) obstacles.push({ type: 'wall', lane: Math.floor(rnd() * 3), z: z, done: false });
      else obstacles.push({ type: 'bar', lane: 1, z: z, done: false });
    }
    z += 8 + rnd() * 5;
  }

  if (!obstacleGroup) return;
  while (obstacleGroup.children.length) obstacleGroup.remove(obstacleGroup.children[0]);

  const wallMat = new THREE.MeshLambertMaterial({ color: t.wall, emissive: 0x221010 });
  const barMat = new THREE.MeshLambertMaterial({ color: t.bar, emissive: 0x221108 });

  obstacles.forEach(o => {
    let m;
    if (o.type === 'wall') {
      m = new THREE.Mesh(new THREE.BoxGeometry(2.0, 2.2, 0.8), wallMat);
      m.position.set(laneX(o.lane), 1.1, o.z);
    } else {
      m = new THREE.Mesh(new THREE.BoxGeometry(7.2, 0.9, 0.5), barMat);
      m.position.set(0, 0.45, o.z);
    }
    obstacleGroup.add(m);
  });
}

// Map badalne par track, theme aur obstacles sab update hote hain
function setTrack(id, length, cps) {
  if (!MAP_THEMES[id]) id = 'city';
  const same = id === curMapId && length === TRACK && cps.length === CPS.length &&
    cps.every((v, i) => v === CPS[i]);
  if (same) return;

  curMapId = id;
  TRACK = length;
  CPS = cps.slice();
  applyTheme();
  buildWorld();
  buildTrack(roomCode || 'preview');
  renderTicks();
}

function renderTicks() {
  const box = $('ticks');
  box.innerHTML = '';
  CPS.forEach(c => {
    const i = document.createElement('i');
    i.style.left = (c / TRACK * 100) + '%';
    box.appendChild(i);
  });
}

// ---------- Local physics (smooth controls) ----------
function resetRace() {
  raceRunning = false;
  me = freshLocal();
  raceStartPerf = 0;
  raceEndPerf = 0;
  progressTimer = 0;
  shake = 0;
  lastCd = null;
}

function stumbleNow() {
  me.stumble = STUMBLE_TIME;
  shake = 0.35;
  banner('STUMBLE!');
  sfxStumble();
}

function stepLocal(dt) {
  me.prevZ = me.z;
  const mul = me.stumble > 0 ? STUMBLE_MUL : 1;
  me.z = Math.min(TRACK, me.z + BASE_SPEED * mul * dt);
  if (me.stumble > 0) me.stumble = Math.max(0, me.stumble - dt);

  if (me.jumpQ && me.onGround) {
    me.vy = JUMP_V;
    me.onGround = false;
    sfxJump();
  }
  me.jumpQ = false;

  if (!me.onGround) {
    me.vy -= GRAVITY * dt;
    me.y += me.vy * dt;
    if (me.y <= 0) {
      me.y = 0;
      me.vy = 0;
      me.onGround = true;
    }
  }

  const tx = laneX(me.targetLane);
  me.x += (tx - me.x) * Math.min(1, dt * 12);
  me.tilt += (-(tx - me.x) * 0.08 - me.tilt) * Math.min(1, dt * 8);

  for (const o of obstacles) {
    if (o.done || !(me.prevZ < o.z && me.z >= o.z)) continue;
    o.done = true;
    const hit = o.type === 'bar'
      ? me.y < 0.95
      : (Math.abs(me.x - laneX(o.lane)) < 1.1 && me.y < 2.0);
    if (hit) stumbleNow();
  }

  CPS.forEach((c, i) => {
    if (!me.cp[i] && me.z >= c) {
      me.cp[i] = true;
      banner('CHECKPOINT ' + (i + 1) + '/' + CPS.length);
      sfxCheckpoint();
    }
  });

  if (me.z >= TRACK && !me.finished) {
    me.finished = true;
    raceEndPerf = performance.now();
    sendProgress(TRACK);
    banner('FINISH!');
    sfxFanfare();
  }
}

function moveLane(d) {
  if (!raceRunning || me.finished) return;
  me.targetLane = Math.max(0, Math.min(2, me.targetLane + d));
  sfxLane();
}

function jump() {
  if (!raceRunning || me.finished) return;
  if (me.onGround) me.jumpQ = true;
}

// ---------- Other players ----------
function removeAllOthers() {
  Object.keys(others).forEach(pid => {
    scene.remove(others[pid].group);
    delete others[pid];
  });
}

function updateOthers(st, dt) {
  const seen = {};
  st.players.forEach((p, idx) => {
    if (p.pid === myPid) return;
    seen[p.pid] = true;

    let o = others[p.pid];
    if (!o) {
      o = makeCart(p.color, false);
      o.label = makeLabel(p.name, p.color);
      o.group.add(o.label);
      o.group.position.set(laneX(idx % 3), 0, p.distance);
      scene.add(o.group);
      others[p.pid] = o;
    }

    o.group.position.x = laneX(idx % 3);
    o.group.position.z += (p.distance - o.group.position.z) * Math.min(1, dt * 10);

    const running = st.status === 'racing' && !p.finished;
    if (running) o.phase += dt * 10;
    o.rider.position.y = running ? Math.sin(o.phase) * 0.03 : 0;
  });

  Object.keys(others).forEach(pid => {
    if (!seen[pid]) {
      scene.remove(others[pid].group);
      delete others[pid];
    }
  });
}

// ---------- Render loop ----------
function updateMe(dt) {
  if (!myCart) return;
  myCart.group.position.set(me.x, me.y, me.z);
  myCart.group.rotation.z = me.tilt;

  const running = raceRunning && !me.finished;
  if (running) myCart.phase += dt * 10;
  myCart.rider.position.y = running && me.onGround ? Math.sin(myCart.phase) * 0.03 : 0;
  myCart.rider.rotation.x = me.onGround ? 0 : -0.35;
}

function updateCamera(dt) {
  shake = Math.max(0, shake - dt);
  const sh = shake > 0 ? (Math.random() - 0.5) * 0.3 : 0;
  camera.position.set(me.x * 0.5 + sh, 4.2 + me.y * 0.35, me.z - 9);
  camera.lookAt(me.x * 0.35, 1.3 + me.y * 0.3, me.z + 7);
}

function updateHud() {
  if (raceStartPerf) {
    const end = raceEndPerf || performance.now();
    $('timer').textContent = ((end - raceStartPerf) / 1000).toFixed(2);
  }
  $('progFill').style.width = Math.min(100, me.z / TRACK * 100) + '%';
}

function updateHudInfo() {
  const box = $('hudInfo');
  box.innerHTML = '';
  if (!serverState) return;

  const list = serverState.players.slice().sort((a, b) => b.distance - a.distance);
  list.forEach(p => {
    const chip = document.createElement('span');
    chip.className = 'chip';
    chip.style.borderLeftColor = p.color;
    chip.textContent = p.name + (p.pid === myPid ? ' (aap)' : '') + ' ' + Math.round(p.distance / TRACK * 100) + '%';
    box.appendChild(chip);
  });
}

function updateCountdown() {
  const el = $('countdown');
  if (serverState && serverState.status === 'countdown' && serverState.start_ms) {
    const rem = Math.ceil((serverState.start_ms - Date.now()) / 1000);
    const label = rem > 0 ? String(rem) : 'GO!';
    if (lastCd !== label) {
      lastCd = label;
      $('cdNum').textContent = label;
      $('cdNum').style.animation = 'none';
      void $('cdNum').offsetWidth;
      $('cdNum').style.animation = '';
      sfxBeep(rem <= 0);
    }
    el.classList.remove('hidden');
  } else {
    el.classList.add('hidden');
    lastCd = null;
  }
}

function frame(now) {
  const dt = Math.min(0.05, (now - lastFrame) / 1000);
  lastFrame = now;
  animPhase += dt;

  if (raceRunning && !me.finished) {
    stepLocal(dt);
    progressTimer += dt;
    if (progressTimer >= SEND_EVERY) {
      progressTimer = 0;
      sendProgress(me.z);
    }
  }

  if (serverState) updateOthers(serverState, dt);
  updateMe(dt);
  updateCamera(dt);
  updateHud();
  updateCountdown();

  renderer.render(scene, camera);
  requestAnimationFrame(frame);
}

// ---------- Screens ----------
function show(screen) {
  $('menu').classList.toggle('hidden', screen !== 'menu');
  $('lobby').classList.toggle('hidden', screen !== 'lobby');
  $('hud').classList.toggle('hidden', screen !== 'race' && screen !== 'result');
  $('result').classList.toggle('hidden', screen !== 'result');
}

function banner(text) {
  const el = $('banner');
  el.textContent = text;
  el.classList.add('show');
  clearTimeout(bannerTimer);
  bannerTimer = setTimeout(() => el.classList.remove('show'), 1100);
}

function toast(text) {
  const el = $('toast');
  el.textContent = text;
  el.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove('show'), 2400);
}

function fmt(ms) {
  const s = ms / 1000;
  const m = Math.floor(s / 60);
  return m + ':' + (s - m * 60).toFixed(2).padStart(5, '0');
}

function getName() {
  let name = String($('name').value || '').trim().slice(0, 20);
  if (!name) name = 'Player' + Math.floor(100 + Math.random() * 900);
  $('name').value = name;
  try { localStorage.setItem('pr_name', name); } catch (e) {}
  return name;
}

// ---------- Map picker (menu) ----------
function renderMapPicker() {
  const box = $('mapPick');
  box.innerHTML = '';
  mapList.forEach(m => {
    const t = MAP_THEMES[m.id] || MAP_THEMES.city;
    const b = document.createElement('button');
    b.className = 'mapbtn' + (m.id === selectedMap ? ' sel' : '');
    b.innerHTML = '<span class="mi">' + t.icon + '</span>' + m.name + '<small>' + m.length + ' units</small>';
    b.onclick = () => {
      selectedMap = m.id;
      renderMapPicker();
    };
    box.appendChild(b);
  });
  const cur = mapList.find(m => m.id === selectedMap);
  $('mapInfo').textContent = cur
    ? cur.name + ' · ' + cur.length + ' units · 3 checkpoints · Lane badlo aur jump karo'
    : '';
}

async function loadMaps() {
  try {
    const res = await fetch('/api/parkour/maps');
    const list = await res.json();
    if (Array.isArray(list)) {
      const valid = list.filter(m => MAP_THEMES[m.id]);
      if (valid.length) mapList = valid;
    }
  } catch (e) {}
  if (!mapList.some(m => m.id === selectedMap)) selectedMap = mapList[0].id;
  renderMapPicker();
}

// ---------- Lobby & result ----------
function renderLobby() {
  const st = serverState;
  if (!st) return;

  const humans = st.players.filter(p => !p.bot).length;
  const t = theme();
  $('lobbyCode').textContent = roomCode;
  $('lobbyMap').textContent = t.icon + ' ' + t.name + ' · ' + TRACK + ' units';
  $('lobbyMode').textContent = myMode === 'solo'
    ? 'SOLO · Computer ke against · ' + st.difficulty
    : 'Multiplayer · ' + humans + ' / 10 players';

  $('inviteWrap').classList.toggle('hidden', myMode === 'solo');

  const list = $('plist');
  list.innerHTML = '';
  st.players.forEach(p => {
    const li = document.createElement('li');
    const dot = document.createElement('span');
    dot.className = 'dot';
    dot.style.background = p.color;
    const name = document.createElement('span');
    name.textContent = p.name + (p.pid === myPid ? ' (aap)' : '');
    const tag = document.createElement('span');
    tag.className = 'tag';
    tag.textContent = p.is_host ? 'HOST' : (p.bot ? 'BOT' : '');
    li.append(dot, name, tag);
    list.appendChild(li);
  });

  const startBtn = $('startBtn');
  if (myMode === 'solo') {
    startBtn.classList.add('hidden');
    $('waitMsg').textContent = 'Race apne aap shuru hogi...';
  } else {
    startBtn.classList.remove('hidden');
    startBtn.disabled = !isHost || humans < 2;
    if (!isHost) $('waitMsg').textContent = 'Host race start karega.';
    else if (humans < 2) $('waitMsg').textContent = 'Kam se kam 2 players chahiye. Invite link bhejein.';
    else $('waitMsg').textContent = 'Sab taiyar hain. RACE START dabayein.';
  }
}

function renderResult() {
  const st = serverState;
  if (!st) return;

  const byPid = {};
  st.players.forEach(p => { byPid[p.pid] = p; });

  const winner = byPid[st.winner];
  const mine = byPid[myPid];
  const myRank = st.ranking.indexOf(myPid) + 1;

  $('resultTitle').textContent = st.winner === myPid ? '🎉 Aap jeet gaye!' : '🏁 Race khatam';
  let sub = winner ? 'Winner: ' + winner.name : '';
  if (mine && myRank > 0) {
    sub += (sub ? ' · ' : '') + 'Aapka rank: ' + myRank;
    if (mine.finish_ms != null) sub += ' · Time ' + fmt(mine.finish_ms);
  }
  $('resultSub').textContent = sub;

  const list = $('resultList');
  list.innerHTML = '';
  st.ranking.forEach((pid, i) => {
    const p = byPid[pid];
    if (!p) return;
    const li = document.createElement('li');
    const rank = document.createElement('span');
    rank.textContent = '#' + (i + 1);
    rank.style.fontWeight = '800';
    const dot = document.createElement('span');
    dot.className = 'dot';
    dot.style.background = p.color;
    const name = document.createElement('span');
    name.textContent = p.name + (p.pid === myPid ? ' (aap)' : '');
    const tag = document.createElement('span');
    tag.className = 'tag';
    tag.textContent = p.finish_ms != null ? fmt(p.finish_ms) : Math.round(p.distance / TRACK * 100) + '%';
    li.append(rank, dot, name, tag);
    list.appendChild(li);
  });

  const again = $('againBtn');
  again.disabled = !isHost;
  again.textContent = isHost ? 'PLAY AGAIN' : 'HOST KA INTEZAAR';
}

// ---------- Status changes from server ----------
function onStatusChange(from, to) {
  if (soloTimer && to !== 'lobby') {
    clearTimeout(soloTimer);
    soloTimer = null;
  }

  if (to === 'lobby') {
    clearTimeout(resultTimer);
    stopRumble();
    resetRace();
    removeAllOthers();
    buildTrack(roomCode || 'preview');
    show('lobby');
  } else if (to === 'countdown') {
    clearTimeout(resultTimer);
    resetRace();
    removeAllOthers();
    buildTrack(roomCode || 'preview');
    show('race');
  } else if (to === 'racing') {
    raceRunning = true;
    raceStartPerf = performance.now();
    raceEndPerf = 0;
    startRumble();
  } else if (to === 'finished') {
    raceRunning = false;
    stopRumble();
    if (!raceEndPerf) raceEndPerf = performance.now();
    clearTimeout(resultTimer);
    resultTimer = setTimeout(() => {
      if (serverState && serverState.status === 'finished') {
        renderResult();
        show('result');
      }
    }, 1500);
  }
}

function onState(st) {
  serverState = st;
  isHost = st.host === myPid;

  if (st.track) setTrack(st.track.id, st.track.length, st.track.checkpoints);

  const prev = lastStatus;
  lastStatus = st.status;
  if (prev !== st.status) onStatusChange(prev, st.status);

  if (st.status === 'lobby') {
    renderLobby();
    if (myMode === 'solo' && isHost && !soloTimer) {
      soloTimer = setTimeout(() => {
        soloTimer = null;
        if (serverState && serverState.status === 'lobby') wsSend({ type: 'start' });
      }, 800);
    }
  }

  updateHudInfo();
}

// ---------- Socket ----------
function wsSend(obj) {
  if (ws && ws.readyState === 1) ws.send(JSON.stringify(obj));
}

function sendProgress(d) {
  wsSend({ type: 'progress', distance: d });
}

function closeSocket() {
  if (ws) {
    const s = ws;
    ws = null;
    try { s.close(); } catch (e) {}
  }
}

function goMenu(err) {
  closeSocket();
  roomCode = '';
  myPid = null;
  serverState = null;
  lastStatus = 'menu';
  clearTimeout(soloTimer);
  soloTimer = null;
  clearTimeout(resultTimer);
  stopRumble();
  resetRace();
  removeAllOthers();
  show('menu');
  $('menuErr').textContent = err || '';
  try { history.replaceState(null, '', '/parkour'); } catch (e) {}
}

function handle(m) {
  if (m.type === 'joined') {
    myPid = m.pid;
    myMode = m.mode;
    isHost = !!m.is_host;
    $('inviteBox').textContent = location.origin + '/parkour?room=' + roomCode;
    $('hudCode').textContent = myMode === 'solo' ? 'SOLO' : roomCode;
    try { history.replaceState(null, '', '/parkour?room=' + roomCode); } catch (e) {}
  } else if (m.type === 'state') {
    onState(m);
  } else if (m.type === 'notice') {
    toast(m.message);
  } else if (m.type === 'error') {
    goMenu(m.message);
  }
}

function connect(code, name) {
  closeSocket();
  roomCode = code;
  $('menuErr').textContent = '';
  $('hudCode').textContent = code;
  $('lobbyCode').textContent = code;

  const proto = location.protocol === 'https:' ? 'wss://' : 'ws://';
  const sock = new WebSocket(
    proto + location.host + '/ws/parkour/' + encodeURIComponent(code) +
    '?name=' + encodeURIComponent(name)
  );
  ws = sock;

  sock.onmessage = e => {
    if (ws !== sock) return;
    let m;
    try { m = JSON.parse(e.data); } catch (err) { return; }
    handle(m);
  };

  sock.onclose = () => {
    if (ws !== sock) return;
    ws = null;
    if (roomCode) {
      toast('Connection toot gaya');
      goMenu('Connection toot gaya. Dobara try karein.');
    }
  };

  show('lobby');
  $('lobbyMode').textContent = 'Connect ho raha hai...';
}

async function createRoomReq(mode, difficulty) {
  const res = await fetch('/api/parkour/create', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ mode: mode, difficulty: difficulty, map_id: selectedMap })
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || 'Room nahi ban paya.');
  return data.code;
}

// ---------- Input ----------
function isRaceActive() {
  return raceRunning && !$('hud').classList.contains('hidden');
}

window.addEventListener('keydown', e => {
  if (!isRaceActive()) return;
  if (e.code === 'ArrowLeft' || e.code === 'KeyA') { e.preventDefault(); moveLane(-1); }
  else if (e.code === 'ArrowRight' || e.code === 'KeyD') { e.preventDefault(); moveLane(1); }
  else if (e.code === 'ArrowUp' || e.code === 'KeyW' || e.code === 'Space') { e.preventDefault(); jump(); }
});

// Joystick (left): left/right = lane change, upar = jump
const joy = $('joy');
const knob = $('joyKnob');
let joyId = null;
let joyCX = 0, joyCY = 0, joyR = 60;
let joyLatchX = false, joyLatchUp = false;

function joyStart(e) {
  if (!isRaceActive()) return;
  e.preventDefault();
  joyId = e.pointerId;
  joy.setPointerCapture(e.pointerId);
  const r = joy.getBoundingClientRect();
  joyCX = r.left + r.width / 2;
  joyCY = r.top + r.height / 2;
  joyR = r.width / 2 - 32;
  joyMove(e);
}

function joyMove(e) {
  if (e.pointerId !== joyId) return;
  let dx = e.clientX - joyCX;
  let dy = e.clientY - joyCY;
  const d = Math.hypot(dx, dy) || 1;
  if (d > joyR) { dx = dx / d * joyR; dy = dy / d * joyR; }
  knob.style.transform = 'translate(' + dx + 'px,' + dy + 'px)';

  const nx = dx / joyR;
  const ny = dy / joyR;

  if (!joyLatchX) {
    if (nx > 0.5) { moveLane(1); joyLatchX = true; }
    else if (nx < -0.5) { moveLane(-1); joyLatchX = true; }
  } else if (Math.abs(nx) < 0.2) {
    joyLatchX = false;
  }

  if (!joyLatchUp) {
    if (ny < -0.6) { jump(); joyLatchUp = true; }
  } else if (ny > -0.2) {
    joyLatchUp = false;
  }
}

function joyEnd(e) {
  if (e.pointerId !== joyId) return;
  joyId = null;
  joyLatchX = false;
  joyLatchUp = false;
  knob.style.transform = 'translate(0px,0px)';
}

joy.addEventListener('pointerdown', joyStart);
joy.addEventListener('pointermove', joyMove);
joy.addEventListener('pointerup', joyEnd);
joy.addEventListener('pointercancel', joyEnd);

const jumpBtn = $('jumpBtn');
jumpBtn.addEventListener('pointerdown', e => {
  e.preventDefault();
  if (isRaceActive()) jump();
});

// Swipe: joystick ya JUMP button par touch ho to swipe ignore karein
const NO_SWIPE = 'button, input, select, #joy, #jumpBtn';
let touchX = 0, touchY = 0;
window.addEventListener('touchstart', e => {
  if (e.target.closest && e.target.closest(NO_SWIPE)) return;
  touchX = e.touches[0].clientX;
  touchY = e.touches[0].clientY;
}, { passive: true });

window.addEventListener('touchend', e => {
  if (!isRaceActive()) return;
  if (e.target.closest && e.target.closest(NO_SWIPE)) return;
  const t = e.changedTouches[0];
  const dx = t.clientX - touchX;
  const dy = t.clientY - touchY;
  if (Math.abs(dx) > 40 && Math.abs(dx) > Math.abs(dy)) moveLane(dx > 0 ? 1 : -1);
  else if (dy < -40 && Math.abs(dy) > Math.abs(dx)) jump();
}, { passive: true });

window.addEventListener('contextmenu', e => e.preventDefault());

// ---------- Buttons ----------
$('soloBtn').onclick = async () => {
  $('menuErr').textContent = '';
  try {
    const code = await createRoomReq('solo', $('diffSel').value);
    connect(code, getName());
  } catch (e) {
    $('menuErr').textContent = e.message;
  }
};

$('createBtn').onclick = async () => {
  $('menuErr').textContent = '';
  try {
    const code = await createRoomReq('multi', 'medium');
    connect(code, getName());
  } catch (e) {
    $('menuErr').textContent = e.message;
  }
};

$('joinBtn').onclick = () => {
  const code = $('joinCode').value.trim().toUpperCase();
  if (code.length !== 5) {
    $('menuErr').textContent = '5 character ka Room Code daalein.';
    return;
  }
  connect(code, getName());
};

$('joinCode').addEventListener('keydown', e => {
  if (e.key === 'Enter') $('joinBtn').click();
});

$('startBtn').onclick = () => wsSend({ type: 'start' });
$('againBtn').onclick = () => {
  if (isHost) wsSend({ type: 'restart' });
};

function leaveToMenu() { goMenu(''); }
$('leaveLobby').onclick = leaveToMenu;
$('resultMenu').onclick = leaveToMenu;
$('quitBtn').onclick = leaveToMenu;

$('copyBtn').onclick = () => {
  const text = $('inviteBox').textContent;
  const done = () => {
    $('copyBtn').textContent = 'Copy ho gaya ✓';
    setTimeout(() => ($('copyBtn').textContent = 'INVITE LINK COPY'), 1500);
  };
  const fallback = () => {
    const ta = document.createElement('textarea');
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    try { document.execCommand('copy'); done(); } catch (e) {}
    ta.remove();
  };
  if (navigator.clipboard && window.isSecureContext) {
    navigator.clipboard.writeText(text).then(done).catch(fallback);
  } else {
    fallback();
  }
};

$('soundBtn').onclick = () => {
  soundOn = !soundOn;
  $('soundBtn').textContent = soundOn ? '🔊' : '🔇';
  if (!soundOn) stopRumble();
  else if (raceRunning) startRumble();
};

window.addEventListener('resize', () => {
  if (!renderer) return;
  renderer.setSize(innerWidth, innerHeight);
  camera.aspect = innerWidth / innerHeight;
  camera.updateProjectionMatrix();
});

// ---------- Boot ----------
try { $('name').value = localStorage.getItem('pr_name') || ''; } catch (e) {}

if (initGL()) {
  setTrack('city', 240, [60, 120, 180]);
  requestAnimationFrame(frame);
  loadMaps();

  const urlRoom = new URLSearchParams(location.search).get('room');
  if (urlRoom && /^[A-Za-z0-9]{5}$/.test(urlRoom)) {
    connect(urlRoom.toUpperCase(), getName());
  } else {
    show('menu');
  }
}

})();
</script>
</body>
</html>
