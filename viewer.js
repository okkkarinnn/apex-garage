// 3D-сцена болида: загрузка GLB, свет, пол с отражением, ливреи, крылья, подписи.
// Модуль подключается из app.js динамически, когда сцена приближается к экрану.

import * as THREE from './vendor/three/three.bundle.min.js?v=2';

const { GLTFLoader, DRACOLoader, OrbitControls } = THREE;

const MODEL = 'assets/models/concept-web.glb?v=1';
const DRACO = 'vendor/three/draco/';
const RAD = Math.PI / 180;
const PAGE = '#0A0A0C';
// Доля пути к новой позе за кадр при 60 Гц. На других частотах пересчитывается по времени
const FOLLOW = 0.08;
// Отступ машины от краёв кадра на телефоне, доля ширины
const MARGIN = 0.08;
// Наклон орбиты, который соответствует нулевому повороту пользователя
const ORBIT_POLAR = 80;

const LIVERIES = {
  orange: { accent: '#FF5A1F', glow: '#FFB27A' },
  ice: { accent: '#2FA8E0', glow: '#7FD6FF' },
  gold: { accent: '#D9A441', glow: '#FFE2A0' },
};

// Подписи к деталям. Точки на модели записаны в GLB узлами Anchor_<глава>_<номер>.
// to: куда вынести подпись от точки, доли высоты сцены.
const CALLOUTS = {
  chassis: [
    { text: 'Carbon halo', to: [0.10, -0.17] },
    { text: 'One-piece nose cone', to: [-0.16, -0.27] },
    { text: 'Double wishbones', to: [0.02, 0.33] },
  ],
  aero: [
    { text: 'Two-element wing', to: [0.12, -0.19] },
    { text: 'Beam wing', to: [0.13, 0.08] },
    { text: 'Diffuser, four strakes', to: [-0.02, 0.17] },
  ],
  power: [
    { text: 'V6 and electric motor', to: [0.05, -0.20] },
    { text: 'Cooling sidepods', to: [-0.05, 0.30] },
    { text: '420 mm rear tyres', to: [0.10, 0.20] },
  ],
};

export async function createViewer({ canvas, callouts, compact, livery: firstLivery, onProgress }) {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: 'high-performance' });
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  renderer.shadowMap.autoUpdate = false;

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(27, 1, 0.1, 60);
  scene.environmentIntensity = 0.9;

  const key = new THREE.DirectionalLight('#FFF3E6', 1.5);
  key.position.set(-4, 7, -2.5);
  key.castShadow = true;
  key.shadow.mapSize.setScalar(compact ? 1024 : 2048);
  key.shadow.radius = 5;
  key.shadow.bias = -0.0004;
  key.shadow.normalBias = 0.012;
  Object.assign(key.shadow.camera, { left: -3.4, right: 3.4, top: 3.4, bottom: -3.4, near: 1, far: 16 });
  const rim = new THREE.DirectionalLight('#A9DCFF', 0.45);
  rim.position.set(4, 3, 6);
  scene.add(key, rim);

  const maxAnisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
  const paintSize = compact || renderer.capabilities.maxTextureSize < 4096 ? 2048 : 4096;
  const loadPaint = async (name) => {
    if (LIVERIES[name].texture) return LIVERIES[name].texture;
    // Картинка распаковывается вне основного потока и не задерживает прокрутку
    const loader = new THREE.ImageBitmapLoader();
    loader.setOptions({ imageOrientation: 'none', premultiplyAlpha: 'none', colorSpaceConversion: 'none' });
    const texture = new THREE.Texture(await loader.loadAsync(`assets/textures/livery_${name}-${paintSize}.webp`));
    texture.name = name;
    texture.flipY = false;
    texture.colorSpace = THREE.SRGBColorSpace;
    texture.wrapS = THREE.RepeatWrapping;
    texture.wrapT = THREE.RepeatWrapping;
    texture.anisotropy = maxAnisotropy;
    texture.needsUpdate = true;
    LIVERIES[name].texture = texture;
    return texture;
  };

  const draco = new DRACOLoader().setDecoderPath(DRACO);
  const [gltf, paint, environment] = await Promise.all([
    new GLTFLoader().setDRACOLoader(draco).loadAsync(MODEL, (event) => {
      if (event.total) onProgress?.(Math.min(100, Math.round((event.loaded / event.total) * 100)));
    }),
    loadPaint(firstLivery),
    loadEnvironment(),
  ]);
  draco.dispose();

  scene.environment = environment;
  const car = gltf.scene;
  const { wings, materials, anchors } = inspect(car);
  const livery = materials.get('Livery_Primary');
  const accent = materials.get('Accent');
  if (!livery || !accent) throw new Error('concept-web.glb has no Livery_Primary or Accent material');
  livery.map = paint;
  accent.color.set(LIVERIES[firstLivery].accent);
  accent.emissive.copy(accent.color);
  livery.emissive.set(LIVERIES[firstLivery].glow);
  const wipe = patchLivery(livery);
  materials.forEach((material) => {
    if (material.normalMap) material.normalMap.anisotropy = 4;
  });
  // Карбон под верхними панелями выбеливается, поэтому отражает слабее
  for (const [name, strength] of [['Carbon', 0.32], ['Rubber', 0.45]]) {
    materials.get(name).envMap = scene.environment;
    materials.get(name).envMapIntensity = strength;
  }
  scene.add(car);
  const box = new THREE.Box3().setFromObject(car);
  const bounds = { center: box.getCenter(new THREE.Vector3()), corners: [] };
  for (const x of [box.min.x, box.max.x]) {
    for (const y of [box.min.y, box.max.y]) {
      for (const z of [box.min.z, box.max.z]) bounds.corners.push(new THREE.Vector3(x, y, z).sub(bounds.center));
    }
  }

  // Отражение: та же геометрия, перевёрнутая под полупрозрачный пол
  const mirror = car.clone(true);
  mirror.scale.y = -1;
  mirror.traverse((object) => {
    object.castShadow = false;
    object.receiveShadow = false;
  });
  scene.add(mirror);
  const mirrorWings = {
    RearWing: mirror.getObjectByName('RearWing'),
    FrontWing: mirror.getObjectByName('FrontWing'),
  };
  scene.add(createFloor(() => invalidate()));

  // ---------- Кадр ----------

  // Поза камеры вокруг машины: азимут, высота, расстояние, точка прицела,
  // сдвиг машины по ширине (shift) и вверх по высоте кадра (rise), доля ширины под машину (room)
  const pose = { az: 214, el: 7, dist: 10.5, tx: 0, ty: 0.42, tz: 0, shift: 0, rise: 0, room: 1 };
  // Телефон: расстояние считается по габаритам модели, dist и tx, ty, tz не используются
  let framed = false;
  // То, что видно сейчас: догоняет pose, поэтому прокрутка рывками не дёргает машину
  const view = { ...pose };
  // Поворот пользователя прибавляется к позе и сбрасывается при выходе из конфигуратора
  const user = { az: 0, el: 0 };
  // OrbitControls вращает вспомогательную камеру, сцена берёт из неё только углы
  const orbit = new THREE.PerspectiveCamera();
  const controls = new OrbitControls(orbit, canvas);
  controls.enableZoom = false;
  controls.enablePan = false;
  controls.enableDamping = true;
  controls.dampingFactor = 0.08;
  controls.rotateSpeed = 0.8;
  controls.minPolarAngle = (ORBIT_POLAR - 50) * RAD;
  controls.maxPolarAngle = (ORBIT_POLAR + 7) * RAD;
  controls.enabled = false;
  // Вертикальный жест остаётся прокруткой страницы, горизонтальный крутит машину
  canvas.style.touchAction = 'pan-y';
  const readOrbit = () => {
    user.az = controls.getAzimuthalAngle() / RAD;
    user.el = ORBIT_POLAR - controls.getPolarAngle() / RAD;
  };
  const setOrbit = (az, el) => {
    orbit.position.setFromSphericalCoords(10, (ORBIT_POLAR - THREE.MathUtils.clamp(el, -7, 50)) * RAD, az * RAD);
    controls.update();
    readOrbit();
    invalidate();
  };
  let width = 0;
  let height = 0;
  let frame = 0;
  let previous = 0;
  let visible = true;
  let activeChapter = '';
  const labels = createLabels(callouts, anchors);

  function invalidate() {
    if (!frame && visible && !document.hidden) frame = requestAnimationFrame(render);
  }

  // Возвращает true, пока вид не догнал позу
  function follow(now) {
    // После паузы шаг считается как один обычный кадр
    const seconds = now - previous < 100 ? (now - previous) / 1000 : 1 / 60;
    previous = now;
    const share = 1 - (1 - FOLLOW) ** (seconds * 60);
    let moving = false;
    for (const name of Object.keys(pose)) {
      const rest = pose[name] - view[name];
      if (Math.abs(rest) < 0.0005) view[name] = pose[name];
      else {
        view[name] += rest * share;
        moving = true;
      }
    }
    return moving;
  }

  // Подбирает расстояние, с которого габариты модели целиком помещаются в кадр с отступом 8%.
  // Для каждого угла коробки: расстояние = |x| / tan(hFov / 2) + насколько угол ближе центра.
  // Ближний конец машины выглядит длиннее, поэтому кадр ещё и выравнивается по центру
  function frameCar(azimuth, elevation, aspect) {
    const back = new THREE.Vector3(
      Math.sin(azimuth) * Math.cos(elevation), Math.sin(elevation), Math.cos(azimuth) * Math.cos(elevation));
    const right = new THREE.Vector3(Math.cos(azimuth), 0, -Math.sin(azimuth));
    const up = new THREE.Vector3().crossVectors(back, right);
    const corners = bounds.corners.map((corner) => [corner.dot(right), corner.dot(up), corner.dot(back)]);
    const tanV = Math.tan((camera.fov * RAD) / 2);
    const tanH = tanV * aspect;
    const roomH = tanH * view.room * (1 - 2 * MARGIN);
    const roomV = tanV * (1 - 2 * MARGIN);
    let shift = 0;
    let distance = 0;
    for (let step = 0; step < 4; step += 1) {
      // shift в долях ширины кадра, на экране вся ширина это 2
      distance = Math.max(...corners.map(([x, y, z]) => z + Math.max(
        x / (roomH - 2 * shift * tanH), -x / (roomH + 2 * shift * tanH), Math.abs(y) / roomV)));
      const sides = corners.map(([x, , z]) => x / (distance - z) / tanH);
      shift = -(Math.max(...sides) + Math.min(...sides)) / 4;
    }
    return { distance, shift };
  }

  function render(now) {
    frame = 0;
    if (!width || !height) return;
    const moving = follow(now);
    // update возвращает true, пока поворот пальцем затухает
    const turning = controls.enabled && controls.update();
    if (controls.enabled) readOrbit();
    const aspect = width / height;
    const azimuth = (view.az + user.az) * RAD;
    const elevation = THREE.MathUtils.clamp(view.el + user.el, 2, 70) * RAD;
    // На узких экранах камера отходит, чтобы машина помещалась по ширине
    let distance = view.dist * Math.max(1, 1.62 / aspect);
    let shift = view.shift;
    const target = new THREE.Vector3(view.tx, view.ty, view.tz);
    if (framed) {
      const fit = frameCar(azimuth, elevation, aspect);
      distance = fit.distance;
      shift += fit.shift;
      target.copy(bounds.center);
    }
    camera.position.set(
      target.x + distance * Math.sin(azimuth) * Math.cos(elevation),
      target.y + distance * Math.sin(elevation),
      target.z + distance * Math.cos(azimuth) * Math.cos(elevation),
    );
    camera.lookAt(target);
    camera.setViewOffset(width, height, -shift * width, view.rise * height, width, height);
    renderer.render(scene, camera);
    labels.update(activeChapter, camera, width, height);
    if (moving || turning) invalidate();
  }

  const resize = () => {
    const box = canvas.parentElement.getBoundingClientRect();
    if (!box.width || !box.height) {
      width = 0;
      height = 0;
      return;
    }
    // Контейнер был пустым: наблюдатель видимости мог посчитать сцену невидимой
    if (!width) visible = true;
    width = Math.round(box.width);
    height = Math.round(box.height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, width < 900 ? 1.5 : 2));
    renderer.setSize(width, height, false);
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
    // Смена размера стирает холст, поэтому кадр рисуется сразу, а не в следующем обновлении
    cancelAnimationFrame(frame);
    render(performance.now());
  };
  let observed = canvas.parentElement;
  const sizeObserver = new ResizeObserver(resize);
  sizeObserver.observe(observed);
  // Вне экрана сцена не рендерится
  const visibility = new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    invalidate();
  });
  visibility.observe(canvas);
  document.addEventListener('visibilitychange', invalidate);
  // Телефон может отобрать видеопамять у вкладки. three.js восстановит сцену, остаётся нарисовать кадр
  canvas.addEventListener('webglcontextrestored', () => {
    renderer.shadowMap.needsUpdate = true;
    invalidate();
  });

  setOrbit(0, 0);
  controls.addEventListener('change', invalidate);
  renderer.shadowMap.needsUpdate = true;
  // Текстура и шейдеры готовятся заранее, чтобы первый кадр не остановил прокрутку
  renderer.initTexture(paint);
  await nextFrame();
  await renderer.compileAsync(scene, camera);
  // Сетки уходят в видеопамять по одной за кадр, пока холст ещё прозрачный
  const meshes = [];
  scene.traverse((object) => { if (object.isMesh) meshes.push(object); });
  meshes.forEach((mesh) => { mesh.visible = false; });
  for (const mesh of meshes) {
    mesh.visible = true;
    if (mesh.castShadow) renderer.shadowMap.needsUpdate = true;
    await nextFrame();
    renderer.render(scene, camera);
    mesh.visible = false;
  }
  meshes.forEach((mesh) => { mesh.visible = true; });
  renderer.shadowMap.needsUpdate = true;
  resize();

  // ---------- Управление ----------

  let liveryRequest = 0;
  const colors = { accentFrom: new THREE.Color(), accentTo: new THREE.Color(), glowFrom: new THREE.Color(), glowTo: new THREE.Color() };

  async function setLivery(name, animate) {
    const next = LIVERIES[name];
    const request = (liveryRequest += 1);
    const texture = await loadPaint(name);
    // Пока текстура грузилась, могли выбрать другую ливрею
    if (request !== liveryRequest) return;
    colors.accentFrom.copy(accent.color);
    colors.glowFrom.copy(livery.emissive);
    colors.accentTo.set(next.accent);
    colors.glowTo.set(next.glow);
    wipe.uNext.value = texture;
    const apply = (t) => {
      wipe.uWipe.value = t;
      accent.color.lerpColors(colors.accentFrom, colors.accentTo, t);
      accent.emissive.copy(accent.color);
      livery.emissive.lerpColors(colors.glowFrom, colors.glowTo, t);
      invalidate();
    };
    const finish = () => {
      livery.map = texture;
      apply(1);
      wipe.uWipe.value = 0;
      invalidate();
    };
    if (!animate) {
      finish();
      return;
    }
    const started = performance.now();
    await new Promise((resolve) => {
      const tick = (now) => {
        if (request !== liveryRequest) {
          // Новый выбор прервал переход: начатую ливрею считаем показанной
          livery.map = texture;
          resolve();
          return;
        }
        const t = Math.min((now - started) / 900, 1);
        apply(t < 0.5 ? 2 * t * t : 1 - (2 - 2 * t) ** 2 / 2);
        if (t < 1) requestAnimationFrame(tick);
        else {
          finish();
          resolve();
        }
      };
      requestAnimationFrame(tick);
    });
  }

  function setWings(rear, front) {
    for (const [name, angle] of [['RearWing', rear], ['FrontWing', front]]) {
      wings[name].rotation.x = -angle * RAD;
      mirrorWings[name].rotation.x = -angle * RAD;
    }
    renderer.shadowMap.needsUpdate = true;
    invalidate();
  }

  return {
    pose,
    user,
    wings,
    livery,
    accent,
    info: renderer.info,
    invalidate,
    bounds,
    camera,
    // Кадр по габаритам модели для телефона
    setFramed(value) {
      framed = value;
      invalidate();
    },
    // Холст сместился на экране: машина остаётся на месте и плавно доезжает в новый центр
    settle(offset) {
      if (!height) return;
      view.rise -= offset / height;
      render(performance.now());
    },
    // Мгновенно ставит камеру в текущую позу, без догоняющего движения
    snap() {
      Object.assign(view, pose);
      invalidate();
    },
    firstLivery,
    controls,
    setOrbit,
    setLivery,
    setWings,
    setChapter(name) {
      if (activeChapter === name) return;
      activeChapter = name;
      invalidate();
    },
    // Холст переехал в другой контейнер: следим за размером нового
    moved() {
      sizeObserver.unobserve(observed);
      observed = canvas.parentElement;
      sizeObserver.observe(observed);
      resize();
    },
  };
}

// Следующий кадр; в фоновой вкладке кадров нет, поэтому есть запасной таймер
const nextFrame = () => new Promise((resolve) => {
  if (document.hidden) setTimeout(resolve, 16);
  else requestAnimationFrame(resolve);
});

// Находит в загруженной модели узлы крыльев, материалы и точки подписей
function inspect(car) {
  car.updateMatrixWorld(true);
  const materials = new Map();
  car.traverse((object) => {
    if (!object.isMesh) return;
    const { material } = object;
    materials.set(material.name, material);
    object.castShadow = material.name !== 'Glass';
    object.receiveShadow = true;
    if (material.name === 'Glass') object.renderOrder = 3;
  });
  const node = (name) => {
    const found = car.getObjectByName(name);
    if (!found) throw new Error(`concept-web.glb has no ${name}`);
    return found;
  };
  const wings = { RearWing: node('RearWing'), FrontWing: node('FrontWing') };
  const anchors = {};
  for (const [chapter, items] of Object.entries(CALLOUTS)) {
    anchors[chapter] = items.map((item, index) => ({
      ...item, point: node(`Anchor_${chapter}_${index}`).getWorldPosition(new THREE.Vector3()),
    }));
  }
  return { wings, materials, anchors };
}

// Смена ливреи волной: новая текстура проходит по машине от носа к заднему крылу
function patchLivery(material) {
  const uniforms = { uNext: { value: material.map }, uWipe: { value: 0 } };
  material.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, uniforms);
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nvarying float vAlong;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nvAlong = (modelMatrix * vec4(position, 1.0)).z;');
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', '#include <common>\nvarying float vAlong;\nuniform sampler2D uNext;\nuniform float uWipe;')
      .replace('#include <map_fragment>', `
        vec4 currentPaint = texture2D(map, vMapUv);
        vec4 nextPaint = texture2D(uNext, vMapUv);
        float front = mix(-3.6, 3.0, uWipe);
        diffuseColor *= mix(nextPaint, currentPaint, smoothstep(front - 0.25, front + 0.25, vAlong));
      `);
  };
  material.needsUpdate = true;
  return uniforms;
}

// Отражения студии посчитаны заранее, см. scripts/bake_environment.html.
// Яркость записана логарифмом: 0..255 это 2^-6..2^4
async function loadEnvironment() {
  const response = await fetch('assets/textures/studio.png?v=1');
  if (!response.ok) throw new Error('studio.png is missing');
  const bitmap = await createImageBitmap(await response.blob(), { colorSpaceConversion: 'none' });
  const paper = document.createElement('canvas');
  paper.width = bitmap.width;
  paper.height = bitmap.height;
  const context = paper.getContext('2d', { willReadFrequently: true });
  context.drawImage(bitmap, 0, 0);
  bitmap.close();
  const { data, width } = context.getImageData(0, 0, paper.width, paper.height);
  const decode = Uint16Array.from({ length: 256 }, (_, code) => THREE.DataUtils.toHalfFloat(2 ** (code / 25.5 - 6)));
  const opaque = THREE.DataUtils.toHalfFloat(1);
  // Столбцы файла это шесть граней куба, строки это уровни размытия: 256, 128 … 8
  const face = width / 6;
  const faces = Array.from({ length: 6 }, () => ({ width: face, height: face, mipmaps: [] }));
  for (let size = face, top = 0; top < paper.height; top += size, size /= 2) {
    faces.forEach(({ mipmaps }, column) => {
      const pixels = new Uint16Array(size * size * 4);
      for (let y = 0; y < size; y += 1) {
        let from = ((top + y) * width + column * face) * 4;
        let to = y * size * 4;
        for (let x = 0; x < size; x += 1, from += 4, to += 4) {
          pixels[to] = decode[data[from]];
          pixels[to + 1] = decode[data[from + 1]];
          pixels[to + 2] = decode[data[from + 2]];
          pixels[to + 3] = opaque;
        }
      }
      mipmaps.push({ width: size, height: size, data: pixels });
    });
  }
  const texture = new THREE.CompressedCubeTexture(faces, THREE.RGBAFormat, THREE.HalfFloatType);
  texture.mipmaps = faces[0].mipmaps.map(({ width: side }) => ({ width: side, height: side }));
  texture.magFilter = THREE.LinearFilter;
  texture.minFilter = THREE.LinearMipmapLinearFilter;
  texture.isPMREMTexture = true;
  texture.needsUpdate = true;
  return texture;
}

function createFloor(onReady) {
  const floor = new THREE.Group();
  // Пятно света под машиной растворяется в фоне страницы
  const size = 512;
  const paper = document.createElement('canvas');
  paper.width = paper.height = size;
  const context = paper.getContext('2d');
  const gradient = context.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
  gradient.addColorStop(0, 'rgba(36, 38, 45, 0.88)');
  gradient.addColorStop(0.3, 'rgba(27, 28, 34, 0.9)');
  gradient.addColorStop(0.62, 'rgba(15, 15, 18, 0.96)');
  gradient.addColorStop(0.8, 'rgba(10, 10, 12, 1)');
  gradient.addColorStop(1, 'rgba(10, 10, 12, 0)');
  context.fillStyle = gradient;
  context.fillRect(0, 0, size, size);
  const map = new THREE.CanvasTexture(paper);
  map.colorSpace = THREE.SRGBColorSpace;
  const light = new THREE.Mesh(
    new THREE.PlaneGeometry(22, 22),
    new THREE.MeshBasicMaterial({ map, transparent: true, depthWrite: false, toneMapped: false }),
  );
  light.rotation.x = -Math.PI / 2;
  light.renderOrder = 1;

  const shadow = new THREE.Mesh(
    new THREE.PlaneGeometry(8, 8),
    new THREE.MeshBasicMaterial({
      color: new THREE.Color(PAGE).multiplyScalar(0.35),
      alphaMap: new THREE.TextureLoader().load('assets/textures/floor_shadow.webp', onReady),
      transparent: true, depthWrite: false, toneMapped: false,
    }),
  );
  shadow.rotation.x = -Math.PI / 2;
  shadow.position.y = 0.002;
  shadow.renderOrder = 2;
  floor.add(light, shadow);
  return floor;
}

// Подписи: DOM-текст и тонкая линия от него к проекции точки на детали
function createLabels(root, anchors) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.classList.add('callouts__lines');
  root.replaceChildren(svg);
  const items = [];
  for (const [chapter, list] of Object.entries(anchors)) {
    for (const item of list) {
      const label = document.createElement('span');
      label.className = 'callouts__label';
      label.textContent = item.text;
      root.append(label);
      const line = document.createElementNS(svg.namespaceURI, 'path');
      const dot = document.createElementNS(svg.namespaceURI, 'circle');
      dot.setAttribute('r', '3.5');
      svg.append(line, dot);
      items.push({ ...item, chapter, label, line, dot, size: null });
    }
  }
  const projected = new THREE.Vector3();
  return {
    update(active, camera, width, height) {
      for (const item of items) {
        const shown = item.chapter === active;
        for (const element of [item.label, item.line, item.dot]) element.classList.toggle('is-shown', shown);
        if (!shown) continue;
        item.size ??= { w: item.label.offsetWidth, h: item.label.offsetHeight };
        projected.copy(item.point).project(camera);
        const x = (projected.x + 1) / 2 * width;
        const y = (1 - projected.y) / 2 * height;
        // Подпись остаётся на экране и не заходит под шапку
        const lx = THREE.MathUtils.clamp(x + item.to[0] * height, 24, width - item.size.w - 24);
        const ly = THREE.MathUtils.clamp(y + item.to[1] * height, 96, height - item.size.h - 24);
        item.label.style.transform = `translate(${lx.toFixed(1)}px, ${ly.toFixed(1)}px)`;
        const below = ly > y;
        const ey = below ? ly - 6 : ly + item.size.h + 6;
        item.line.setAttribute('d', `M${lx.toFixed(1)} ${ey.toFixed(1)}h${item.size.w}M${lx.toFixed(1)} ${ey.toFixed(1)}L${x.toFixed(1)} ${y.toFixed(1)}`);
        item.dot.setAttribute('cx', x.toFixed(1));
        item.dot.setAttribute('cy', y.toFixed(1));
      }
    },
  };
}
