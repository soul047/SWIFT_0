import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

const $ = (selector) => document.querySelector(selector);

const canvas = $('#scene');
const statusEl = $('#status');
const snapshotName = $('#snapshotName');
const particleCount = $('#particleCount');
const simTimeEl = $('#simTime');
const snapshotNumberEl = $('#snapshotNumber');
const modeLabel = $('#modeLabel');
const frameSlider = $('#frame');
const frameLabel = $('#frameLabel');
const playButton = $('#play');
const recordButton = $('#record');
const pointSizeInput = $('#pointSize');
const exposureInput = $('#exposure');
const colorModeSelect = $('#colorMode');
const rangeMinInput = $('#rangeMin');
const rangeMaxInput = $('#rangeMax');
const rangeLabel = $('#rangeLabel');
const rangeValue = $('#rangeValue');
const rangeGroup = $('#rangeGroup');
const legendEl = $('#legend');
const resetRangeButton = $('#resetRange');
const resetViewButton = $('#resetView');

let snapshots = [];
let currentIndex = -1;
let playing = false;
let loading = false;
let lastAdvance = 0;
let loadToken = 0;
let recorder = null;
let recordedChunks = [];
let meta = null;
let currentData = null;

const renderer = new THREE.WebGLRenderer({
  canvas,
  antialias: true,
  alpha: false,
  preserveDrawingBuffer: true
});
renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
renderer.setClearColor(0x02050b, 1);
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.0;

const scene = new THREE.Scene();
scene.background = new THREE.Color(0x02050b);
scene.fog = new THREE.FogExp2(0x02050b, 0.0015);

const camera = new THREE.PerspectiveCamera(46, 1, 0.01, 3000);
camera.position.set(5, 3.2, 7.5);

const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;
controls.dampingFactor = 0.06;
controls.minDistance = 0.15;
controls.maxDistance = 1000;
controls.target.set(0, 0, 0);

// Deep-space background stars. These are not simulation particles.
const starPositions = [];
for (let i = 0; i < 1800; i += 1) {
  const radius = 100 + Math.random() * 150;
  const theta = Math.random() * Math.PI * 2;
  const z = Math.random() * 2 - 1;
  const planar = Math.sqrt(1 - z * z);
  starPositions.push(
    radius * planar * Math.cos(theta),
    radius * planar * Math.sin(theta),
    radius * z
  );
}
const starGeometry = new THREE.BufferGeometry();
starGeometry.setAttribute('position', new THREE.Float32BufferAttribute(starPositions, 3));
const starMaterial = new THREE.PointsMaterial({
  color: 0x6f9ec4,
  size: 0.22,
  sizeAttenuation: true,
  transparent: true,
  opacity: 0.55,
  depthWrite: false
});
scene.add(new THREE.Points(starGeometry, starMaterial));

// A neutral white radial sprite. The visible colour comes from the real data
// fields through vertex colours; the sprite only softens the point edge.
function makeDotTexture() {
  const size = 64;
  const dotCanvas = document.createElement('canvas');
  dotCanvas.width = size;
  dotCanvas.height = size;
  const context = dotCanvas.getContext('2d');
  const gradient = context.createRadialGradient(
    size / 2, size / 2, 0,
    size / 2, size / 2, size / 2
  );
  gradient.addColorStop(0, 'rgba(255,255,255,1)');
  gradient.addColorStop(0.55, 'rgba(255,255,255,0.82)');
  gradient.addColorStop(1, 'rgba(255,255,255,0)');
  context.fillStyle = gradient;
  context.fillRect(0, 0, size, size);
  const texture = new THREE.CanvasTexture(dotCanvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

const dotTexture = makeDotTexture();

// One Points object, one colour buffer. NormalBlending avoids the additive
// saturation that turned the dense core into a white blob in the old viewer.
const particleMaterial = new THREE.PointsMaterial({
  size: 0.042,
  sizeAttenuation: true,
  vertexColors: true,
  map: dotTexture,
  transparent: false,
  opacity: 1.0,
  alphaTest: 0.30,
  depthWrite: true,
  blending: THREE.NormalBlending,
  toneMapped: false
});

let particleGeometry = null;
let particleObject = null;

function resize() {
  const width = canvas.clientWidth || 800;
  const height = canvas.clientHeight || 500;
  renderer.setSize(width, height, false);
  camera.aspect = width / height;
  camera.updateProjectionMatrix();
}
window.addEventListener('resize', resize);
resize();

function removeCurrentParticles() {
  if (particleObject) scene.remove(particleObject);
  if (particleGeometry) particleGeometry.dispose();
  particleObject = null;
  particleGeometry = null;
}

function frameCamera(geometry) {
  if (!geometry.boundingSphere) geometry.computeBoundingSphere();
  const radius = Math.max(geometry.boundingSphere?.radius || 1, 0.5);
  controls.target.set(0, 0, 0);
  camera.position.set(radius * 1.65, radius * 1.05, radius * 2.15);
  camera.near = Math.max(0.01, radius / 500);
  camera.far = Math.max(3000, radius * 30);
  camera.updateProjectionMatrix();
  controls.update();
}

// Perceptual colour maps. The values are display colours, not physical
// quantities; the physical field values are shown in the legend.
const VIRIDIS = [
  [0.267, 0.005, 0.329], [0.283, 0.141, 0.458], [0.254, 0.265, 0.530],
  [0.207, 0.372, 0.553], [0.164, 0.471, 0.558], [0.128, 0.567, 0.551],
  [0.135, 0.659, 0.518], [0.267, 0.749, 0.441], [0.478, 0.821, 0.318],
  [0.741, 0.873, 0.150], [0.993, 0.906, 0.144]
];
const PLASMA = [
  [0.050, 0.030, 0.528], [0.294, 0.011, 0.631], [0.492, 0.011, 0.658],
  [0.658, 0.133, 0.588], [0.798, 0.280, 0.470], [0.899, 0.442, 0.361],
  [0.973, 0.580, 0.254], [0.995, 0.765, 0.165], [0.940, 0.975, 0.131]
];
const MATERIAL_COLORS = {
  400: [1.0, 0.55, 0.22],
  402: [0.35, 0.65, 1.0]
};
const ORIGIN_COLORS = {
  0: [0.25, 0.85, 0.65],
  1: [1.0, 0.35, 0.65]
};
const FALLBACK_COLOR = [0.35, 0.65, 1.0];

let range = { min: 0, max: 1 };
let activeRange = { min: 0, max: 1 };

function clamp01(value) {
  return Math.max(0, Math.min(1, value));
}

function lerpColor(stops, t) {
  const x = clamp01(t) * (stops.length - 1);
  const index = Math.min(stops.length - 2, Math.floor(x));
  const f = x - index;
  return [
    stops[index][0] + (stops[index + 1][0] - stops[index][0]) * f,
    stops[index][1] + (stops[index + 1][1] - stops[index][1]) * f,
    stops[index][2] + (stops[index + 1][2] - stops[index][2]) * f
  ];
}

function densityNorm(value) {
  const low = Math.log10(Math.max(activeRange.min, 1e-9));
  const high = Math.log10(Math.max(activeRange.max, activeRange.min * 1.000001));
  return (Math.log10(Math.max(value, 1e-9)) - low) / Math.max(high - low, 1e-9);
}

function ieNorm(value) {
  return (value - activeRange.min) / Math.max(activeRange.max - activeRange.min, 1e-12);
}

function sliderToValue(mode, sliderValue) {
  const t = sliderValue / 1000;
  if (mode === 'density') {
    const low = Math.log10(Math.max(meta.density_min, 1e-9));
    const high = Math.log10(Math.max(meta.density_max, meta.density_min * 1.000001));
    return Math.pow(10, low + (high - low) * t);
  }
  return meta.ie_min + (meta.ie_max - meta.ie_min) * t;
}

function formatValue(mode, value) {
  if (!Number.isFinite(value)) return '—';
  if (mode === 'density') return `${value.toFixed(2)} g/cm³`;
  return `${(value / 1e10).toFixed(2)}×10¹⁰ erg/g`;
}

function formatTime(value) {
  if (value == null || !Number.isFinite(Number(value))) return 't = —';
  const seconds = Number(value);
  const hours = seconds / 3600;
  return `t = ${seconds.toLocaleString(undefined, { maximumFractionDigits: 0 })} s · ${hours.toFixed(2)} h`;
}

function defaultMeta() {
  return {
    density_min: 3.0,
    density_max: 12.5,
    ie_min: 1.1e10,
    ie_max: 9.6e10,
    delta_time: 3600,
    times: [],
    counts: [],
    material_labels: {
      '400': 'forsterite (mantle EOS)',
      '402': 'Fe85Si15 (core EOS)'
    },
    origin_split: 101131,
    origin_counts: { target: 101131, impactor: 17196 },
    temperature_available: false,
    entropy_available: false,
    note: 'Fallback ranges; server metadata unavailable.'
  };
}

function initRangeFromMeta() {
  if (!Number.isFinite(Number(meta.density_min)) || !Number.isFinite(Number(meta.density_max)) || Number(meta.density_min) >= Number(meta.density_max)) {
    meta.density_min = 3.0;
    meta.density_max = 12.5;
  }
  if (!Number.isFinite(Number(meta.ie_min)) || !Number.isFinite(Number(meta.ie_max)) || Number(meta.ie_min) >= Number(meta.ie_max)) {
    meta.ie_min = 1.1e10;
    meta.ie_max = 9.6e10;
  }
  const mode = colorModeSelect.value;
  if (mode === 'density') {
    activeRange = { min: meta.density_min, max: meta.density_max };
  } else if (mode === 'ie') {
    activeRange = { min: meta.ie_min, max: meta.ie_max };
  } else {
    activeRange = { min: 0, max: 1 };
  }
  range = { min: 0, max: 1 };
  updateRangeUI();
}

function updateRangeUI() {
  const mode = colorModeSelect.value;
  const isRange = mode === 'density' || mode === 'ie';
  rangeGroup.classList.toggle('disabled', !isRange);
  rangeMinInput.disabled = !isRange;
  rangeMaxInput.disabled = !isRange;
  resetRangeButton.disabled = !isRange;
  if (!isRange) {
    rangeLabel.textContent = 'Color range';
    rangeValue.textContent = 'MaterialID / Origin 모드에서는 범위 조절이 필요 없습니다.';
    return;
  }
  rangeLabel.textContent = mode === 'density'
    ? 'Density range (g/cm³)'
    : 'Specific internal energy range (erg/g)';
  rangeMinInput.value = String(Math.round(range.min * 1000));
  rangeMaxInput.value = String(Math.round(range.max * 1000));
  rangeValue.textContent = `${formatValue(mode, activeRange.min)} – ${formatValue(mode, activeRange.max)}`;
}

function onRangeInput() {
  const mode = colorModeSelect.value;
  if (mode !== 'density' && mode !== 'ie') return;
  let low = Number(rangeMinInput.value) / 1000;
  let high = Number(rangeMaxInput.value) / 1000;
  if (low >= high) {
    if (document.activeElement === rangeMinInput) {
      high = Math.min(1, low + 0.01);
    } else {
      low = Math.max(0, high - 0.01);
    }
  }
  range.min = low;
  range.max = high;
  activeRange.min = sliderToValue(mode, low * 1000);
  activeRange.max = sliderToValue(mode, high * 1000);
  updateRangeUI();
  buildColors();
}

function updateModeLabel() {
  const labels = {
    material: 'MATERIAL ID · EOS',
    density: 'DENSITY · g/cm³',
    ie: 'SPECIFIC INTERNAL ENERGY',
    origin: 'ORIGIN · PARTICLE ID'
  };
  modeLabel.textContent = labels[colorModeSelect.value] || '3D VIEW';
}

function buildColors() {
  if (!currentData || !particleGeometry) return;
  const count = currentData.count;
  const colors = new Float32Array(count * 3);
  const mode = colorModeSelect.value;

  for (let i = 0; i < count; i += 1) {
    let color = FALLBACK_COLOR;
    if (currentData.legacy) {
      color = FALLBACK_COLOR;
    } else if (mode === 'material') {
      color = MATERIAL_COLORS[currentData.material[i]] || FALLBACK_COLOR;
    } else if (mode === 'origin') {
      color = ORIGIN_COLORS[currentData.origin[i]] || FALLBACK_COLOR;
    } else if (mode === 'density') {
      color = lerpColor(VIRIDIS, densityNorm(currentData.density[i]));
    } else if (mode === 'ie') {
      color = lerpColor(PLASMA, ieNorm(currentData.ie[i]));
    }
    colors[3 * i] = color[0];
    colors[3 * i + 1] = color[1];
    colors[3 * i + 2] = color[2];
  }

  particleGeometry.setAttribute('color', new THREE.BufferAttribute(colors, 3));
  updateLegend();
}

function updateLegend() {
  const mode = colorModeSelect.value;
  if (currentData && currentData.legacy) {
    legendEl.innerHTML = '<div class="legend-note">Legacy positions-only mode. 서버를 재시작하면 MaterialID·Density·Internal Energy·Origin 색상이 활성화됩니다.</div>';
    return;
  }
  if (mode === 'material') {
    legendEl.innerHTML = `
      <div class="legend-item"><span class="legend-swatch" style="background:#ff8c38"></span>400 · forsterite (mantle EOS)</div>
      <div class="legend-item"><span class="legend-swatch" style="background:#5aa9ff"></span>402 · Fe85Si15 (core EOS)</div>
      <div class="legend-note">MaterialID는 EOS 물질 ID이며 천체 기원을 의미하지 않습니다.</div>`;
  } else if (mode === 'origin') {
    const split = Number(meta.origin_split || 101131);
    const impactorCount = Number(meta.origin_counts?.impactor || 0);
    const maxPid = meta.particle_id_range
      ? Number(meta.particle_id_range[1])
      : split + impactorCount - 1;
    legendEl.innerHTML = `
      <div class="legend-item"><span class="legend-swatch" style="background:#40d9a6"></span>Target · ParticleID 0–${(split - 1).toLocaleString()}</div>
      <div class="legend-item"><span class="legend-swatch" style="background:#ff5ca8"></span>Impactor · ParticleID ${split.toLocaleString()}–${maxPid.toLocaleString()}</div>
      <div class="legend-note">T4 빌더가 부여한 ParticleID 범위로 구분합니다.</div>`;
  } else {
    const isDensity = mode === 'density';
    const stops = isDensity ? VIRIDIS : PLASMA;
    const gradient = stops.map((color, index) => {
      const r = Math.round(color[0] * 255);
      const g = Math.round(color[1] * 255);
      const b = Math.round(color[2] * 255);
      return `rgb(${r},${g},${b}) ${(index / (stops.length - 1) * 100).toFixed(1)}%`;
    }).join(', ');
    legendEl.innerHTML = `
      <div class="legend-bar" style="background:linear-gradient(90deg, ${gradient})"></div>
      <div class="legend-scale"><span>${formatValue(mode, activeRange.min)}</span><span>${formatValue(mode, activeRange.max)}</span></div>
      <div class="legend-note">${isDensity ? 'Density (g/cm³) · log scale' : 'Specific Internal Energy (erg/g) · 선형 scale. 온도가 아닙니다.'}</div>`;
  }
}

function b64ToFloat32(base64) {
  const binary = atob(base64);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) bytes[i] = binary.charCodeAt(i);
  return new Float32Array(bytes.buffer);
}

function b64ToInt32(base64) {
  const binary = atob(base64);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) bytes[i] = binary.charCodeAt(i);
  return new Int32Array(bytes.buffer);
}

async function fetchSnapshotData(index) {
  const fullResponse = await fetch(`/api/snapshot/${index}/full`);
  if (fullResponse.ok) {
    const data = await fullResponse.json();
    if (!data.error) return { data, legacy: false };
  }
  const legacyResponse = await fetch(`/api/snapshot/${index}`);
  const data = await legacyResponse.json();
  if (!legacyResponse.ok || data.error) {
    throw new Error(data.error || '스냅샷을 읽지 못했습니다.');
  }
  return { data, legacy: true };
}

async function loadSnapshot(index) {
  if (!snapshots.length) return;

  const safeIndex = Math.max(0, Math.min(snapshots.length - 1, index));
  const thisToken = ++loadToken;
  loading = true;
  statusEl.textContent = 'SWIFT 데이터 로딩 중';

  try {
    const { data, legacy } = await fetchSnapshotData(safeIndex);
    if (thisToken !== loadToken) return;

    const positions = legacy ? new Float32Array(data.positions) : b64ToFloat32(data.positions_b64);
    const count = Number(data.count);
    if (!Number.isFinite(count) || positions.length !== count * 3) {
      throw new Error(`좌표 배열 크기 오류: ${positions.length} != ${count * 3}`);
    }

    const density = legacy ? null : b64ToFloat32(data.density_b64);
    const ie = legacy ? null : b64ToFloat32(data.internal_energy_b64);
    const material = legacy ? null : b64ToInt32(data.material_id_b64);
    const origin = legacy ? null : b64ToInt32(data.origin_b64);

    const nextGeometry = new THREE.BufferGeometry();
    nextGeometry.setAttribute('position', new THREE.BufferAttribute(positions, 3));
    nextGeometry.computeBoundingSphere();

    removeCurrentParticles();
    particleGeometry = nextGeometry;
    currentData = {
      positions,
      density,
      ie,
      material,
      origin,
      count,
      total: Number(data.total),
      time: data.time,
      file: data.file,
      legacy
    };
    particleObject = new THREE.Points(particleGeometry, particleMaterial);
    scene.add(particleObject);
    buildColors();

    currentIndex = safeIndex;
    frameSlider.value = String(safeIndex);
    frameLabel.textContent = `${safeIndex + 1} / ${snapshots.length}`;
    snapshotName.textContent = data.file;
    particleCount.textContent = `${count.toLocaleString()}개 표시 / 전체 ${Number(data.total).toLocaleString()}개 · 단위 ${data.unit}`;
    simTimeEl.textContent = formatTime(data.time);
    snapshotNumberEl.textContent = `Snapshot ${safeIndex + 1} / ${snapshots.length}`;
    statusEl.textContent = legacy ? '레거시 모드 · 서버 재시작 필요' : 'SWIFT 데이터 연결됨';

    if (safeIndex === 0) frameCamera(nextGeometry);
  } catch (error) {
    if (thisToken !== loadToken) return;
    statusEl.textContent = '데이터 오류';
    snapshotName.textContent = '스냅샷 로드 실패';
    particleCount.textContent = error.message;
    console.error(error);
  } finally {
    if (thisToken === loadToken) loading = false;
  }
}

async function init() {
  try {
    const [snapshotResponse, metaResponse] = await Promise.all([
      fetch('/api/snapshots'),
      fetch('/api/snapshot/meta').catch(() => null)
    ]);
    const data = await snapshotResponse.json();
    snapshots = data.snapshots || [];
    $('#dataPath').textContent = data.data_dir || '경로 정보 없음';

    if (metaResponse && metaResponse.ok) {
      meta = await metaResponse.json();
      if (meta.error) meta = null;
    }
    if (!meta) meta = defaultMeta();

    if (!snapshots.length) {
      statusEl.textContent = '스냅샷 없음';
      snapshotName.textContent = 'SWIFT HDF5 파일을 찾지 못했습니다.';
      particleCount.textContent = `검색 경로: ${data.data_dir || '알 수 없음'}`;
      return;
    }

    frameSlider.max = String(snapshots.length - 1);
    initRangeFromMeta();
    updateModeLabel();
    applyPointSize();
    applyExposure();
    await loadSnapshot(0);
  } catch (error) {
    statusEl.textContent = '서버 연결 실패';
    snapshotName.textContent = '로컬 Python 서버가 실행 중인지 확인하세요.';
    particleCount.textContent = error.message;
  }
}

function applyPointSize() {
  const value = Number(pointSizeInput.value);
  particleMaterial.size = 0.015 + ((value - 1) / 11) * 0.15;
}

function applyExposure() {
  const value = Number(exposureInput.value);
  particleMaterial.color.setScalar(Math.max(0.2, Math.min(1.5, value)));
}

$('#prev').addEventListener('click', () => loadSnapshot(currentIndex - 1));
$('#next').addEventListener('click', () => loadSnapshot(currentIndex + 1));

frameSlider.addEventListener('input', () => {
  playing = false;
  playButton.textContent = '재생';
  loadSnapshot(Number(frameSlider.value));
});

playButton.addEventListener('click', () => {
  playing = !playing;
  playButton.textContent = playing ? '일시정지' : '재생';
});

pointSizeInput.addEventListener('input', applyPointSize);
exposureInput.addEventListener('input', applyExposure);

colorModeSelect.addEventListener('change', () => {
  initRangeFromMeta();
  updateModeLabel();
  buildColors();
});

rangeMinInput.addEventListener('input', onRangeInput);
rangeMaxInput.addEventListener('input', onRangeInput);
resetRangeButton.addEventListener('click', () => {
  initRangeFromMeta();
  buildColors();
});

resetViewButton.addEventListener('click', () => {
  if (particleGeometry) frameCamera(particleGeometry);
});

recordButton.addEventListener('click', () => {
  if (!recorder || recorder.state === 'inactive') {
    if (!canvas.captureStream || !window.MediaRecorder) {
      statusEl.textContent = '이 브라우저는 화면 녹화를 지원하지 않습니다.';
      return;
    }

    const stream = canvas.captureStream(30);
    const mimeType = MediaRecorder.isTypeSupported('video/webm;codecs=vp9')
      ? 'video/webm;codecs=vp9'
      : 'video/webm';

    recordedChunks = [];
    recorder = new MediaRecorder(stream, {
      mimeType,
      videoBitsPerSecond: 16000000
    });

    recorder.addEventListener('dataavailable', (event) => {
      if (event.data.size > 0) recordedChunks.push(event.data);
    });

    recorder.addEventListener('stop', () => {
      const blob = new Blob(recordedChunks, { type: 'video/webm' });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = 'universe_simulator_recording.webm';
      anchor.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 5000);
    });

    recorder.start();
    recordButton.textContent = '녹화 중지';
    recordButton.classList.add('active');
  } else {
    recorder.stop();
    recordButton.textContent = '녹화 시작';
    recordButton.classList.remove('active');
  }
});

function animate(timestamp) {
  requestAnimationFrame(animate);
  controls.update();

  const speed = Number($('#speed').value) || 1;
  if (
    playing &&
    !loading &&
    snapshots.length &&
    timestamp - lastAdvance > 1000 / speed
  ) {
    lastAdvance = timestamp;

    if (currentIndex >= snapshots.length - 1) {
      playing = false;
      playButton.textContent = '재생';
    } else {
      loadSnapshot(currentIndex + 1);
    }
  }

  renderer.render(scene, camera);
}

requestAnimationFrame(animate);
init();
