// Блоки после конфигуратора: аэротруба, круг по трассе, хронология, сравнение, подписка.
// Модуль загружает app.js, когда посетитель подходит к концу истории.
// Каждый блок запускается отдельно, когда до него остаётся около половины экрана.

const DEFAULT_SETUP = { rear: 12, front: 0 };
const clamp = (value, min = 0, max = 1) => Math.min(max, Math.max(min, value));
const smooth = (value) => { const t = clamp(value); return t * t * (3 - 2 * t); };
const bell = (value, width) => Math.exp(-((value / width) ** 2));
const mix = (a, b, share) => a + (b - a) * share;

// ---------------------------------------------------------------------------
// Трасса и время круга
// ---------------------------------------------------------------------------

// Двенадцать поворотов: вершина ломаной и радиус скругления, в единицах viewBox 1000 × 560
const CORNERS = [
  [900, 500, 55], [930, 330, 45], [780, 290, 34], [800, 150, 40], [660, 60, 60], [540, 190, 30],
  [440, 90, 45], [250, 70, 70], [170, 230, 40], [330, 310, 34], [250, 400, 30], [70, 500, 26],
];
const LAP_LENGTH = 5300; // метров
const BASE_LAP = 84.318; // секунд с настройкой по умолчанию
const SECTORS = [0, 0.38, 0.72, 1];
const STEPS = 1200;

// Прямые и дуги по порядку, от середины нижней прямой
function buildTrack() {
  const count = CORNERS.length;
  const bends = CORNERS.map(([x, y, radius], index) => {
    const [px, py] = CORNERS[(index + count - 1) % count];
    const [nx, ny] = CORNERS[(index + 1) % count];
    const into = Math.hypot(x - px, y - py);
    const out = Math.hypot(nx - x, ny - y);
    const a = [(x - px) / into, (y - py) / into];
    const b = [(nx - x) / out, (ny - y) / out];
    const cross = a[0] * b[1] - a[1] * b[0];
    const turn = Math.acos(clamp(a[0] * b[0] + a[1] * b[1], -1, 1));
    const cut = radius * Math.tan(turn / 2);
    const side = Math.sign(cross);
    const start = [x - a[0] * cut, y - a[1] * cut];
    return {
      radius, turn, side, start,
      end: [x + b[0] * cut, y + b[1] * cut],
      center: [start[0] - a[1] * radius * side, start[1] + a[0] * radius * side],
      apex: [x, y],
    };
  });
  const first = bends[0].start;
  const last = bends[count - 1].end;
  const origin = [mix(last[0], first[0], 0.45), mix(last[1], first[1], 0.45)];
  const parts = [];
  let path = `M${origin.map((v) => v.toFixed(1))}`;
  let from = origin;
  const straight = (to) => {
    parts.push({ length: Math.hypot(to[0] - from[0], to[1] - from[1]), radius: Infinity, from, to });
    path += `L${to.map((v) => v.toFixed(1))}`;
    from = to;
  };
  bends.forEach((bend) => {
    straight(bend.start);
    parts.push({ length: bend.radius * bend.turn, ...bend });
    path += `A${bend.radius} ${bend.radius} 0 0 ${bend.side > 0 ? 1 : 0} ${bend.end.map((v) => v.toFixed(1))}`;
    from = bend.end;
  });
  straight(origin);

  const total = parts.reduce((sum, part) => sum + part.length, 0);
  // Точка, направление и радиус на доле пути от 0 до 1
  const at = (share) => {
    let rest = (((share % 1) + 1) % 1) * total;
    let part = parts[0];
    for (part of parts) {
      if (rest <= part.length) break;
      rest -= part.length;
    }
    if (part.radius === Infinity) {
      const t = rest / part.length;
      return {
        x: mix(part.from[0], part.to[0], t),
        y: mix(part.from[1], part.to[1], t),
        angle: Math.atan2(part.to[1] - part.from[1], part.to[0] - part.from[0]),
        radius: Infinity,
      };
    }
    const angle = Math.atan2(part.start[1] - part.center[1], part.start[0] - part.center[0])
      + part.side * (rest / part.radius);
    return {
      x: part.center[0] + Math.cos(angle) * part.radius,
      y: part.center[1] + Math.sin(angle) * part.radius,
      angle: angle + part.side * (Math.PI / 2),
      radius: part.radius,
    };
  };
  return { path: `${path}Z`, at, bends, total };
}

// Условный круг. Прижимная сила ускоряет в поворотах, сопротивление крыльев
// тормозит на прямой: то же самое показывает табло конфигуратора
export function createLapModel(estimate) {
  const track = buildTrack();
  const metre = LAP_LENGTH / track.total;
  const step = LAP_LENGTH / STEPS;
  const radii = Array.from({ length: STEPS }, (_, index) => track.at(index / STEPS).radius * metre);
  const MASS = 822;
  const GRIP = 2.1;
  const G = 9.81;

  const run = ({ rear, front }) => {
    const { downforce, speed } = estimate(rear, front);
    const top = speed / 3.6;
    const wing = (0.35 * downforce) / MASS / (250 / 3.6) ** 2;
    const limit = radii.map((radius) => {
      if (radius === Infinity) return top;
      const rest = 1 - GRIP * G * radius * wing;
      return rest <= 0 ? top : Math.min(top, Math.sqrt((GRIP * G * radius) / rest));
    });
    // Два прохода по кругу: разгон вперёд и торможение назад. Второй виток замыкает круг
    const speeds = [...limit];
    for (let index = 0; index < STEPS * 2; index += 1) {
      const now = speeds[index % STEPS];
      const next = (index + 1) % STEPS;
      const push = Math.min(11, 900000 / (MASS * Math.max(now, 10))) * (1 - (now / top) ** 3);
      speeds[next] = Math.min(speeds[next], Math.sqrt(now ** 2 + 2 * Math.max(push, 0) * step));
    }
    for (let index = STEPS * 2; index > 0; index -= 1) {
      const now = speeds[index % STEPS];
      const before = (index - 1) % STEPS;
      const brake = 14 + 12 * wing * now ** 2;
      speeds[before] = Math.min(speeds[before], Math.sqrt(now ** 2 + 2 * brake * step));
    }
    const times = new Float64Array(STEPS + 1);
    for (let index = 0; index < STEPS; index += 1) {
      times[index + 1] = times[index] + (2 * step) / (speeds[index] + speeds[(index + 1) % STEPS]);
    }
    return times;
  };

  // Множитель подгоняет круг с настройкой по умолчанию к 1:24.318
  const scale = BASE_LAP / run(DEFAULT_SETUP)[STEPS];
  const cache = new Map();
  const lap = (setup) => {
    const key = `${setup.rear}/${setup.front}`;
    if (!cache.has(key)) {
      const times = run(setup).map((value) => value * scale);
      cache.set(key, {
        times,
        time: Math.round(times[STEPS] * 1000) / 1000,
        sectors: [1, 2, 3].map((index) => times[SECTORS[index] * STEPS] - times[SECTORS[index - 1] * STEPS]),
      });
    }
    return cache.get(key);
  };
  return { track, lap };
}

const formatLap = (seconds) => {
  const minutes = Math.floor(seconds / 60);
  return `${minutes}:${(seconds - minutes * 60).toFixed(3).padStart(6, '0')}`;
};
const formatDelta = (value, decimals = 3) => {
  const text = Math.abs(value).toFixed(decimals);
  if (Number(text) === 0) return (0).toFixed(decimals);
  return `${value > 0 ? '+' : '−'}${text}`;
};

// ---------------------------------------------------------------------------
// 05. Аэротруба
// ---------------------------------------------------------------------------

// Картинка машины: кадр 6,2 × 1,344 м, низ на 4 см ниже дороги, четыре слоя друг под другом.
// Оси крыльев взяты из модели: метры от левого края кадра и от дороги. См. scripts/render_sections.py
const CAR = { length: 6.2, height: 6.2 * (347 / 1600), below: 0.04 };
const LAYERS = [
  { row: 0 },
  { row: 1, wing: 'rear', pivot: [5.84, 0.95] },
  { row: 2, wing: 'front', pivot: [0.74, 0.2] },
  { row: 3 },
];
// Верх силуэта без заднего крыла, доля высоты кадра. Печатает scripts/pack_sections.py
const HULL = [0, 0, 0.184, 0.271, 0.297, 0.32, 0.34, 0.464, 0.513, 0.522, 0.519, 0.481, 0.458, 0.47, 0.513,
  0.524, 0.524, 0.628, 0.689, 0.689, 0.686, 0.683, 0.674, 0.66, 0.726, 0.752, 0.755, 0.726, 0.718, 0.706,
  0.686, 0.666, 0.657, 0.657, 0.657, 0.654, 0.651, 0.648, 0.64, 0.631, 0.622, 0.6, 0.56, 0.5, 0.42, 0.34, 0, 0];
const COLUMNS = 96;
const HEAT_STEPS = 8;
const [OVER, SIDE, FLOOR] = [0, 1, 2]; // линия над машиной, вдоль борта, под днищем
const LOADED_FROM = 20; // градусов: с этого угла поток меняется
const COLD = [127, 214, 255];
const HOT = [255, 90, 31];

function hullAt(metres, blur) {
  let sum = 0;
  let weight = 0;
  for (let offset = -2; offset <= 2; offset += 0.5) {
    const place = ((metres + offset * blur) / CAR.length) * HULL.length - 0.5;
    const index = Math.floor(place);
    const top = mix(HULL[index] ?? 0, HULL[index + 1] ?? 0, place - index);
    const share = Math.exp(-(offset ** 2) / 2);
    sum += share * Math.max(0, top * CAR.height - CAR.below);
    weight += share;
  }
  return sum / weight;
}

function initTunnel({ find, panel, reducedMotion }) {
  const section = find('#tunnel');
  const canvas = find('[data-flow]', section);
  const pause = find('[data-flow-toggle]', section);
  const slider = find('[data-tunnel-rear]', section);
  const output = find('[data-tunnel-value]', section);
  const note = find('[data-tunnel-note]', section);
  const context = canvas.getContext('2d');
  // still: дорога, тонкие линии и машина. ready: готовый кадр, он целиком копируется на экран
  const still = document.createElement('canvas');
  const back = still.getContext('2d');
  const ready = document.createElement('canvas');
  const front = ready.getContext('2d');
  const sheets = new Map();
  // Цвета линий по нагреву: тонкие неподвижные, тусклые и яркие бегущие
  const palette = (alpha) => Array.from({ length: HEAT_STEPS }, (_, heat) => {
    const color = COLD.map((value, channel) => Math.round(mix(value, HOT[channel], heat / (HEAT_STEPS - 1))));
    return `rgba(${color.join()}, ${Math.min(1, alpha * (1 + heat * 0.07)).toFixed(3)})`;
  });
  const TRAIL = palette(0.2);
  const DIM = palette(0.3);
  const BRIGHT = palette(0.72);
  const view = { width: 0, height: 0, ratio: 1, scale: 1, left: 0, ground: 0 };
  const wings = { rear: panel.setup().rear, front: panel.setup().front };
  let target = panel.setup();
  let load = 0;
  let lines = [];
  let hull = [];
  // Память под линии и отрезки выделяется один раз, в цикле анимации объекты не создаются
  let paths = new Float32Array(0);
  let heats = new Uint8Array(0);
  let parts = new Float32Array(0);
  let kinds = new Uint8Array(0);
  let count = 0;
  let frame = 0;
  let last = 0;
  let clock = 0;
  let visible = false;
  let shaped = false;
  let painted = false;
  let paused = reducedMotion.matches;

  const seed = () => {
    const amount = reducedMotion.matches ? 60 : window.innerWidth < 768 ? 160 : 400;
    if (lines.length === amount) return;
    // Зёрна линий постоянные, чтобы рисунок потока не прыгал при смене размера
    let state = 28;
    const random = () => { state = (state * 16807) % 2147483647; return state / 2147483647; };
    lines = Array.from({ length: amount }, (_, index) => ({
      kind: index % 12 === 5 ? FLOOR : index % 8 === 3 ? SIDE : OVER,
      height: random(),
      phase: random(),
      speed: mix(0.16, 0.27, random()),
      length: mix(0.08, 0.2, random()),
      trail: index % (amount < 400 ? 4 : 7) === 0,
      bright: random() > 0.55,
    }));
    const cells = amount * COLUMNS;
    paths = new Float32Array(cells);
    heats = new Uint8Array(cells);
    parts = new Float32Array(cells * 4);
    kinds = new Uint8Array(cells);
  };

  // Форма всех линий для текущих углов. Условная картина обтекания, а не расчёт CFD
  const shape = () => {
    const tilt = wings.rear / 35;
    const nose = (wings.front / 5) * 0.06;
    const ceiling = (view.ground / view.scale) * 1.12;
    load = clamp((wings.rear - LOADED_FROM) / 15) ** 0.6;
    for (let column = 0; column < COLUMNS; column += 1) {
      const x = ((column / (COLUMNS - 1)) * view.width - view.left) / view.scale;
      const wake = smooth((x - 5.1) / 1.6);
      const rise = smooth((x - 5.2) / 1.5);
      const press = 0.5 * load * bell(x - 4.5, 1);
      const lift = 0.16 * tilt + 0.42 * load;
      const noseHere = nose * bell(x - 1, 0.5);
      const heatWing = bell(x - 5.5, x > 5.5 ? 1.9 : 0.8);
      const heatDeck = 0.85 * bell(x - 4.3, 0.9);
      for (let row = 0; row < lines.length; row += 1) {
        const line = lines[row];
        let y;
        if (line.kind === FLOOR) {
          y = 0.02 + 0.1 * line.height + wake * (0.16 + 0.3 * tilt) * (0.4 + line.height);
        } else if (line.kind === SIDE) {
          y = 0.12 + 0.5 * line.height + 0.05 * Math.sin(x * 1.1 + line.phase * 6) + wake * 0.2 * tilt;
        } else {
          const free = 0.03 + ceiling * line.height ** 1.6;
          const level = clamp(free / 0.7) * 2;
          const base = level < 1 ? 0 : 1;
          const body = mix(hull[base][column], hull[base + 1][column], level - base) * Math.exp(-free * 0.35);
          let gap = free * (1 - body / ceiling);
          // Нагруженное крыло подсасывает воздух: линии над задней палубой прижимаются к кузову
          gap *= 1 - press * Math.exp(-gap / 0.5);
          y = body + gap;
          if (rise > 0) y += lift * bell(y - 0.95, 0.75) * rise;
          if (noseHere) y += noseHere * bell(free, 0.4);
        }
        const cell = row * COLUMNS + column;
        paths[cell] = y;
        heats[cell] = load && Math.round(clamp(1.25 * load * Math.max(
          heatWing * bell(y - (0.95 + wake * 0.35), 0.42),
          heatDeck * bell(y - 0.85, 0.24),
        )) * (HEAT_STEPS - 1));
      }
    }
  };

  // Кладёт в общий список отрезки одной линии от доли from до to
  const trace = (row, from, to, shade) => {
    const phase = lines[row].phase * 40 - clock * 6;
    const first = Math.max(0, Math.ceil(from * (COLUMNS - 1)));
    const final = Math.min(COLUMNS - 1, Math.floor(to * (COLUMNS - 1)));
    const step = view.width / (COLUMNS - 1);
    let px = 0;
    let py = 0;
    for (let column = first; column <= final; column += 1) {
      const cell = row * COLUMNS + column;
      const x = column * step;
      let y = paths[cell];
      const behind = clamp(((x - view.left) / view.scale - 5.4) / 1.5);
      // За машиной поток дрожит, с нагруженным крылом сильнее
      if (behind) y += behind * (0.012 + 0.05 * load) * bell(y - 0.8, 0.6) * Math.sin(column * 0.55 + phase);
      y = view.ground - y * view.scale;
      if (column > first) {
        const at = count * 4;
        parts[at] = px;
        parts[at + 1] = py;
        parts[at + 2] = x;
        parts[at + 3] = y;
        kinds[count] = shade * HEAT_STEPS + heats[cell];
        count += 1;
      }
      px = x;
      py = y;
    }
  };
  // Один росчерк на каждый цвет: соседние отрезки одной линии не разрываются
  const stroke = (surface, colors, shade, width) => {
    surface.lineWidth = width;
    for (let heat = 0; heat < HEAT_STEPS; heat += 1) {
      const kind = shade * HEAT_STEPS + heat;
      let x = -1;
      let y = -1;
      let used = false;
      for (let index = 0; index < count; index += 1) {
        if (kinds[index] !== kind) continue;
        const at = index * 4;
        if (!used) surface.beginPath();
        if (!used || parts[at] !== x || parts[at + 1] !== y) surface.moveTo(parts[at], parts[at + 1]);
        x = parts[at + 2];
        y = parts[at + 3];
        surface.lineTo(x, y);
        used = true;
      }
      if (!used) continue;
      surface.strokeStyle = colors[heat];
      surface.stroke();
    }
  };

  const drawCar = () => {
    const sheet = sheets.get(target.livery);
    if (!sheet) return;
    const row = sheet.height / LAYERS.length;
    const width = CAR.length * view.scale;
    const height = CAR.height * view.scale;
    const top = view.ground + CAR.below * view.scale - height;
    for (const layer of LAYERS) {
      back.save();
      if (layer.wing) {
        const x = view.left + layer.pivot[0] * view.scale;
        const y = view.ground - layer.pivot[1] * view.scale;
        back.translate(x, y);
        back.rotate((-wings[layer.wing] * Math.PI) / 180);
        back.translate(-x, -y);
      }
      back.drawImage(sheet, 0, layer.row * row, sheet.width, row, view.left, top, width, height);
      back.restore();
    }
  };

  const drawStill = () => {
    back.clearRect(0, 0, view.width, view.height);
    back.fillStyle = 'rgba(255, 255, 255, 0.14)';
    back.fillRect(0, Math.round(view.ground), view.width, 1);
    count = 0;
    for (let row = 0; row < lines.length; row += 1) {
      if (lines[row].trail && lines[row].kind !== SIDE) trace(row, 0, 1, 0);
    }
    stroke(back, TRAIL, 0, 1);
    drawCar();
  };

  const draw = () => {
    front.clearRect(0, 0, view.width, view.height);
    front.drawImage(still, 0, 0, view.width, view.height);
    count = 0;
    for (let row = 0; row < lines.length; row += 1) {
      const line = lines[row];
      const head = ((line.phase + clock * line.speed) % 1) * (1 + line.length);
      trace(row, head - line.length, head, line.bright && line.kind === OVER ? 1 : 0);
    }
    stroke(front, DIM, 0, 1);
    stroke(front, BRIGHT, 1, 1.25);
    context.drawImage(ready, 0, 0);
  };

  const tick = (now) => {
    frame = 0;
    const delta = Math.min(0.05, (now - last) / 1000);
    last = now;
    const gapRear = target.rear - wings.rear;
    const gapFront = target.front - wings.front;
    const moving = Math.abs(gapRear) + Math.abs(gapFront) > 0.02;
    if (moving) {
      const share = reducedMotion.matches ? 1 : 1 - Math.exp(-delta * 9);
      wings.rear += gapRear * share;
      wings.front += gapFront * share;
      shaped = false;
    }
    if (!shaped) {
      shape();
      shaped = true;
      const starting = !painted && !moving;
      painted = false;
      // Первый запуск разбит на два кадра, чтобы не держать прокрутку
      if (starting) {
        request();
        return;
      }
    }
    if (!painted) {
      drawStill();
      painted = true;
    }
    if (!paused) clock += delta;
    draw();
    if (moving || !paused) request();
  };
  function request() {
    if (frame || !visible || document.hidden || !view.width) return;
    frame = requestAnimationFrame(tick);
  }
  const wake = () => {
    if (!frame) last = performance.now();
    request();
  };

  const resize = ([entry]) => {
    const width = Math.round(entry.contentRect.width);
    const height = Math.round(entry.contentRect.height);
    if (!width || !height || (width === view.width && height === view.height)) return;
    view.width = width;
    view.height = height;
    view.ratio = Math.min(window.devicePixelRatio, 1.5);
    const car = Math.min(width * 0.96, 1040);
    view.scale = car / CAR.length;
    view.left = (width - car) * 0.4;
    view.ground = height * 0.88;
    for (const surface of [context, back, front]) {
      surface.canvas.width = Math.round(width * view.ratio);
      surface.canvas.height = Math.round(height * view.ratio);
    }
    back.setTransform(view.ratio, 0, 0, view.ratio, 0, 0);
    front.setTransform(view.ratio, 0, 0, view.ratio, 0, 0);
    context.globalCompositeOperation = 'copy';
    // Контур кузова зависит только от размера сцены: три степени сглаживания
    hull = [0.12, 0.42, 0.95].map((blur) => Float32Array.from({ length: COLUMNS }, (_, column) => (
      hullAt(((column / (COLUMNS - 1)) * width - view.left) / view.scale, blur))));
    seed();
    shaped = false;
    if (!visible) return;
    // Смена размера стирает холст, поэтому видимый кадр рисуется сразу
    shape();
    drawStill();
    draw();
    shaped = true;
    painted = true;
  };

  const loadSheet = async (livery) => {
    if (sheets.has(livery)) return;
    sheets.set(livery, null);
    try {
      // createImageBitmap раскодирует картинку вне главного потока, прокрутка её не ждёт
      const file = await fetch(`assets/img/tunnel-${livery}-${window.innerWidth < 768 ? 800 : 1600}.webp`);
      if (!file.ok) throw new Error(file.statusText);
      sheets.set(livery, await createImageBitmap(await file.blob()));
    } catch {
      // Без картинки остаются линии потока, при следующей смене настройки будет новая попытка
      sheets.delete(livery);
      return;
    }
    if (livery !== target.livery) return;
    painted = false;
    wake();
  };

  const update = (setup) => {
    if (setup.livery !== target.livery) painted = false;
    target = setup;
    loadSheet(setup.livery);
    slider.value = setup.rear;
    slider.style.setProperty('--fill', setup.rear / 35);
    slider.setAttribute('aria-valuetext', `${setup.rear} degrees`);
    output.textContent = `${setup.rear}°`;
    canvas.setAttribute('aria-label', `Side view of the car in the wind tunnel, rear wing at ${setup.rear} degrees`);
    const text = setup.rear > LOADED_FROM
      ? 'Past 20° the rear deck loads up. Orange marks where downforce grows.'
      : 'Up to 20° the air leaves the rear deck clean. Turn the wing further to load it.';
    if (note.textContent !== text) note.textContent = text;
    wake();
  };

  const showPause = () => { pause.textContent = paused ? 'Play airflow' : 'Pause airflow'; };
  pause.hidden = reducedMotion.matches;
  pause.addEventListener('click', () => {
    paused = !paused;
    showPause();
    wake();
  });

  new ResizeObserver(resize).observe(canvas);
  // Вне экрана цикл стоит. Запас в 10% экрана, чтобы первый кадр был готов заранее
  new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    if (visible) {
      wake();
      return;
    }
    cancelAnimationFrame(frame);
    frame = 0;
  }, { rootMargin: '10% 0px' }).observe(canvas);
  // Во вкладке на фоне цикл тоже стоит
  document.addEventListener('visibilitychange', () => {
    cancelAnimationFrame(frame);
    frame = 0;
    wake();
  });
  panel.onChange(update);
  showPause();
  update(target);
  canvas.flowState = { lines: () => lines.length, heats: () => heats, wings, clock: () => clock };
}

// ---------------------------------------------------------------------------
// 06. Круг по трассе
// ---------------------------------------------------------------------------

function initLap({ find, findAll, panel }, { track, lap }) {
  const PLAY = 12; // секунд на экране длится круг с настройкой по умолчанию
  const section = find('#lap');
  const svg = find('[data-track]', section);
  const button = find('[data-run]', section);
  const time = find('[data-lap-time]', section);
  const delta = find('[data-lap-delta]', section);
  const status = find('[data-lap-status]', section);
  const splits = findAll('[data-sector]', section);
  let current = panel.setup();
  let result = lap(current);
  let share = 0;
  let last = 0;
  let frame = 0;
  let focused = false;

  const add = (name, attributes, text) => {
    const element = document.createElementNS('http://www.w3.org/2000/svg', name);
    for (const [key, value] of Object.entries(attributes)) element.setAttribute(key, value);
    if (text) element.textContent = text;
    svg.append(element);
    return element;
  };
  // Точка рядом с трассой: смещение вправо по ходу движения
  const beside = (place, offset) => [
    place.x - Math.sin(place.angle) * offset,
    place.y + Math.cos(place.angle) * offset,
  ];
  add('path', { d: track.path, class: 'track__road' });
  add('path', { d: track.path, class: 'track__line' });
  track.bends.forEach((bend, index) => {
    // Номер стоит снаружи поворота, на луче от центра дуги через вершину
    const [dx, dy] = [bend.apex[0] - bend.center[0], bend.apex[1] - bend.center[1]];
    const length = Math.hypot(dx, dy);
    const reach = bend.radius + 38;
    add('text', {
      x: (bend.center[0] + (dx / length) * reach).toFixed(1),
      y: (bend.center[1] + (dy / length) * reach).toFixed(1),
      class: 'track__corner',
    }, index + 1);
  });
  [1, 2, 3].forEach((number) => {
    const place = track.at(SECTORS[number - 1]);
    const [x1, y1] = beside(place, -17);
    const [x2, y2] = beside(place, 17);
    add('line', { x1, y1, x2, y2, class: 'track__mark' });
    const [x, y] = beside(place, number === 1 ? -44 : 46);
    add('text', { x: x.toFixed(1), y: y.toFixed(1), class: 'track__sector' }, `S${number}`);
  });
  const car = add('g', { class: 'track__car' });
  car.innerHTML = '<circle r="20" class="track__halo"/><circle r="9"/>';

  // Точки трассы посчитаны заранее: в анимации остаётся только сдвиг через transform
  const xs = new Float32Array(STEPS + 1);
  const ys = new Float32Array(STEPS + 1);
  for (let index = 0; index <= STEPS; index += 1) ({ x: xs[index], y: ys[index] } = track.at(index / STEPS));
  const place = (step) => {
    const index = Math.min(STEPS - 1, Math.floor(step));
    const x = mix(xs[index], xs[index + 1], step - index);
    const y = mix(ys[index], ys[index + 1], step - index);
    car.style.transform = `translate(${x.toFixed(2)}px, ${y.toFixed(2)}px)`;
  };
  // Номер точки трассы, до которой машина доехала к моменту seconds
  const travelled = (times, seconds) => {
    let low = 0;
    let high = STEPS;
    while (high - low > 1) {
      const middle = (low + high) >> 1;
      if (times[middle] <= seconds) low = middle;
      else high = middle;
    }
    return low + (seconds - times[low]) / (times[high] - times[low]);
  };

  // Время и секторы: на ходу до текущего момента, на месте итоговые
  const showTime = () => {
    const running = frame !== 0;
    const seconds = running ? result.time * share : result.time;
    time.textContent = formatLap(seconds);
    let start = 0;
    splits.forEach((split, index) => {
      const end = start + result.sectors[index];
      const text = seconds < start ? '–' : (Math.min(end, seconds) - start).toFixed(3);
      if (split.textContent !== text) split.textContent = text;
      split.parentElement.classList.toggle('is-active', running && seconds >= start && seconds < end);
      start = end;
    });
    place(running ? travelled(result.times, seconds) : 0);
  };
  const showSetup = () => {
    result = lap(current);
    const gap = result.time - BASE_LAP;
    const same = current.rear === DEFAULT_SETUP.rear && current.front === DEFAULT_SETUP.front;
    delta.textContent = same ? 'This is the base setup' : `${formatDelta(gap)} s against the base setup`;
    delta.dataset.sign = same ? '' : gap > 0 ? 'plus' : 'minus';
    showTime();
  };

  const tick = (now) => {
    share += ((now - last) / 1000 / PLAY) * (BASE_LAP / result.time);
    last = now;
    frame = share < 1 ? requestAnimationFrame(tick) : 0;
    showTime();
    if (frame) return;
    button.disabled = false;
    button.textContent = 'Run lap';
    // Отключённая кнопка теряет фокус, после круга он возвращается
    if (focused && document.activeElement === document.body) button.focus({ preventScroll: true });
    status.textContent = `Lap time ${formatLap(result.time)}. ${delta.textContent}.`;
  };
  // На время круга кнопка отключена, второй круг поверх первого не запустить
  button.addEventListener('click', () => {
    if (frame) return;
    focused = document.activeElement === button;
    button.disabled = true;
    button.textContent = 'Lap running';
    status.textContent = 'Lap started.';
    share = 0;
    last = performance.now();
    frame = requestAnimationFrame(tick);
  });
  // Настройку можно менять и на ходу: круг досчитывается с новой скоростью
  panel.onChange((setup) => {
    current = setup;
    showSetup();
  });
  showSetup();
}

// ---------------------------------------------------------------------------
// 07. Хронология
// ---------------------------------------------------------------------------

function initTimeline({ find, findAll, reducedMotion }) {
  if (reducedMotion.matches) return;
  const list = find('[data-timeline]');
  list.classList.add('is-live');
  // Этап загорается один раз, когда на экране видно больше половины его высоты
  const observer = new IntersectionObserver((entries) => {
    for (const { isIntersecting, target } of entries) {
      if (!isIntersecting) continue;
      target.classList.add('is-active');
      observer.unobserve(target);
    }
  }, { threshold: 0.6, rootMargin: '0px 0px -12% 0px' });
  findAll('li', list).forEach((stage) => observer.observe(stage));
}

// ---------------------------------------------------------------------------
// 09. Сравнение настроек
// ---------------------------------------------------------------------------

const LIVERIES = { orange: 'Signal Orange', ice: 'Ice Blue', gold: 'Gold' };

function initCompare({ find, findAll, panel, store, estimate, number }, { lap }) {
  const section = find('#compare');
  const table = find('[data-compare-table]', section);
  const hint = find('[data-compare-hint]', section);
  const saved = find('[data-saved]', section);
  const selects = findAll('[data-compare-select]', section);
  const save = find('[data-compare-save]', section);
  const status = find('[data-compare-status]', section);
  // Строка: чтение значения, запись, запись разницы
  const rows = {
    downforce: [(item) => estimate(item.rear, item.front).downforce, (v) => `${number(v)} kg`, (v) => `${formatDelta(v, 0)} kg`],
    speed: [(item) => estimate(item.rear, item.front).speed, (v) => `${number(v)} km/h`, (v) => `${formatDelta(v, 0)} km/h`],
    lap: [(item) => lap(item).time, formatLap, (v) => `${formatDelta(v)} s`],
    rear: [(item) => item.rear, (v) => `${v}°`, (v) => `${formatDelta(v, 0)}°`],
    front: [(item) => item.front, (v) => `${v}°`, (v) => `${formatDelta(v, 1)}°`],
  };
  const chosen = ['', ''];
  let shown = '';

  const showCurrent = () => {
    const setup = panel.setup();
    for (const [name, [read, write]] of Object.entries(rows)) {
      const cell = find(`[data-current="${name}"]`, section);
      if (cell) cell.textContent = write(read(setup));
    }
  };

  const showTable = () => {
    const list = store.list();
    const setups = chosen.map((id) => (id === 'current' ? panel.setup() : list.find((item) => String(item.id) === id)));
    if (setups.some((item) => !item)) return;
    // Строки пересчитываются, только если изменилась одна из двух выбранных настроек
    const key = setups.map((item) => `${item.rear}/${item.front}`).join(' ');
    if (key === shown) return;
    shown = key;
    for (const [name, [read, write, difference]] of Object.entries(rows)) {
      const row = find(`[data-row="${name}"]`, table);
      // Разница считается от показанных чисел, иначе она расходилась бы с ними на единицу
      const round = name === 'downforce' || name === 'speed' ? Math.round : (value) => value;
      const [a, b] = setups.map((item) => round(read(item)));
      const [cellA, cellB] = findAll('td', row);
      cellA.textContent = write(a);
      const text = difference(b - a);
      const gap = document.createElement('span');
      gap.className = 'compare__gap';
      gap.dataset.sign = text.startsWith('+') ? 'plus' : text.startsWith('−') ? 'minus' : '';
      gap.textContent = gap.dataset.sign ? text : 'Same';
      cellB.replaceChildren(write(b), gap);
    }
  };

  const showList = () => {
    const list = store.list();
    const ready = list.length >= 2;
    hint.hidden = ready;
    table.hidden = !ready;
    saved.hidden = list.length === 0;
    saved.replaceChildren(...list.map((item) => {
      const row = document.createElement('li');
      const text = document.createElement('p');
      const name = document.createElement('strong');
      name.textContent = `Setup ${item.id}`;
      text.append(name, ` ${LIVERIES[item.livery]}, rear ${item.rear}°, front ${item.front}°`);
      const remove = document.createElement('button');
      remove.type = 'button';
      remove.className = 'button button--quiet';
      remove.textContent = 'Remove';
      remove.setAttribute('aria-label', `Remove setup ${item.id}`);
      remove.addEventListener('click', () => {
        const index = [...saved.children].indexOf(row);
        store.remove(item.id);
        status.textContent = `Setup ${item.id} removed.`;
        // Кнопка исчезла вместе со строкой, фокус переходит к соседней
        const next = saved.children[Math.min(index, saved.children.length - 1)];
        (next?.querySelector('button') ?? save).focus();
      });
      row.append(text, remove);
      return row;
    }));
    if (!ready) return;
    const ids = [...list.map((item) => String(item.id)), 'current'];
    selects.forEach((select, index) => {
      if (!ids.includes(chosen[index])) {
        chosen[index] = ids.find((id) => id !== chosen[1 - index]);
      }
      select.replaceChildren(...ids.map((id) => new Option(id === 'current' ? 'Current setup' : `Setup ${id}`, id)));
      select.value = chosen[index];
    });
    showTable();
  };

  selects.forEach((select, index) => {
    select.addEventListener('change', () => {
      chosen[index] = select.value;
      showTable();
    });
  });
  save.addEventListener('click', () => { status.textContent = store.save(panel.setup()); });
  panel.onChange(() => {
    showCurrent();
    showTable();
  });
  store.onChange(showList);
  showCurrent();
  showList();
}

// ---------------------------------------------------------------------------
// 10. Подписка
// ---------------------------------------------------------------------------

function initPaddock({ find, isEmail, keepInView }) {
  const form = find('[data-paddock]');
  const { email, sheet } = form.elements;
  const error = find('#paddock-email-error');
  const status = find('[data-paddock-status]');
  const address = 'paddock@apexgarage.example';
  form.noValidate = true;

  const validate = () => {
    const value = email.value.trim();
    const message = !value ? 'Enter your email address.'
      : isEmail(value) ? '' : 'Enter a full email address, like name@company.com.';
    error.textContent = message;
    error.hidden = !message;
    email.setAttribute('aria-invalid', String(Boolean(message)));
    return !message;
  };
  // Проверка при уходе с поля и при отправке. Пустое поле до отправки не ругается
  email.addEventListener('blur', () => {
    if (email.value.trim() || email.getAttribute('aria-invalid') === 'true') validate();
  });
  keepInView(email);
  form.addEventListener('submit', (event) => {
    event.preventDefault();
    status.textContent = '';
    if (!validate()) {
      email.focus();
      return;
    }
    const subject = 'Paddock pass request';
    const body = [
      'Please add me to the APEX/GARAGE paddock list.',
      '',
      `Email: ${email.value.trim()}`,
      `Send me the spec sheet: ${sheet.checked ? 'yes' : 'no'}`,
    ].join('\r\n');
    window.location.href = `mailto:${address}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
    status.textContent = `Your email app should open with the message filled in. If it doesn't, write to ${address}.`;
  });
}

// ---------------------------------------------------------------------------

export function initSections(tools) {
  let model;
  const lapModel = () => { model ??= createLapModel(tools.estimate); return model; };
  const blocks = {
    '#tunnel': () => initTunnel(tools),
    '#lap': () => initLap(tools, lapModel()),
    '#timeline': () => initTimeline(tools),
    '#compare': () => initCompare(tools, lapModel()),
    '#paddock': () => initPaddock(tools),
  };
  const observer = new IntersectionObserver((entries) => {
    entries.filter((entry) => entry.isIntersecting).forEach(({ target }) => {
      observer.unobserve(target);
      blocks[`#${target.id}`]();
      target.classList.add('is-started');
    });
  }, { rootMargin: '60% 0px' });
  Object.keys(blocks).forEach((selector) => observer.observe(tools.find(selector)));
}
