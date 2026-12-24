// Логика страницы APEX/GARAGE. Анимации на GSAP и ScrollTrigger, 3D-сцена в viewer.js.

const find = (selector, root = document) => root.querySelector(selector);
const findAll = (selector, root = document) => [...root.querySelectorAll(selector)];

const { gsap, ScrollTrigger } = window;
const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
const wideScreen = window.matchMedia('(min-width: 900px)');
const touchScreen = window.matchMedia('(pointer: coarse)');
// Без GSAP страница остаётся полностью рабочей, только без анимаций
const canAnimate = () => Boolean(gsap && ScrollTrigger) && !reducedMotion.matches;
// Закреплённая сцена работает на любой ширине, без неё остаётся только режим без анимаций
const isSticky = canAnimate;

if (gsap && ScrollTrigger) gsap.registerPlugin(ScrollTrigger);

const number = (value, decimals = 0) => value.toLocaleString('en-US', {
  minimumFractionDigits: decimals,
  maximumFractionDigits: decimals,
});

// ---------------------------------------------------------------------------
// Шапка и меню
// ---------------------------------------------------------------------------

function initHeader() {
  const header = find('[data-header]');
  const button = find('[data-menu-button]');
  const menu = find('[data-menu]');

  const update = () => header.classList.toggle('is-scrolled', window.scrollY > 40);
  update();
  window.addEventListener('scroll', update, { passive: true });

  // Под открытым меню страница не прокручивается и недоступна для фокуса
  const behind = findAll('main, .footer, .skip-link');
  const setMenu = (open) => {
    button.setAttribute('aria-expanded', String(open));
    button.setAttribute('aria-label', open ? 'Close menu' : 'Open menu');
    header.classList.toggle('is-open', open);
    document.documentElement.classList.toggle('is-locked', open);
    behind.forEach((element) => { element.inert = open; });
  };
  button.addEventListener('click', () => setMenu(button.getAttribute('aria-expanded') !== 'true'));
  menu.addEventListener('click', (event) => {
    if (event.target.closest('a')) setMenu(false);
  });
  header.addEventListener('keydown', (event) => {
    if (!header.classList.contains('is-open')) return;
    if (event.key === 'Escape') {
      setMenu(false);
      button.focus();
    }
    if (event.key === 'Tab') {
      // Фокус ходит по кругу: логотип, кнопка, ссылки меню
      const stops = findAll('a, button', header);
      const edge = event.shiftKey ? stops[0] : stops.at(-1);
      if (document.activeElement === edge) {
        event.preventDefault();
        (event.shiftKey ? stops.at(-1) : stops[0]).focus();
      }
    }
  });
  // На широком экране меню всегда видно, запирать страницу незачем
  wideScreen.addEventListener('change', () => setMenu(false));
}

// ---------------------------------------------------------------------------
// Видео первого экрана
// ---------------------------------------------------------------------------

function initHeroVideo() {
  const videos = { tall: find('[data-hero-video="tall"]'), wide: find('[data-hero-video="wide"]') };
  const toggle = find('[data-hero-toggle]');
  if (reducedMotion.matches || navigator.connection?.saveData) return;

  // Тот же запрос стоит в стилях первого экрана: видно один ролик, и загружается только он
  const upright = window.matchMedia('(max-width: 899px) and (orientation: portrait)');
  let video = null;
  let onScreen = true;
  let pausedByUser = false;
  const play = () => {
    if (onScreen && !pausedByUser) video?.play().catch(() => { /* Автозапуск запрещён: остаётся постер */ });
  };
  const choose = () => {
    video?.pause();
    video = upright.matches ? videos.tall : videos.wide;
    if (!video.src) {
      video.src = video.dataset.src;
      const chosen = video;
      chosen.addEventListener('playing', () => {
        chosen.classList.add('is-playing');
        toggle.hidden = false;
      }, { once: true });
    }
    play();
  };
  const start = () => {
    choose();
    upright.addEventListener('change', choose);
    new IntersectionObserver(([entry]) => {
      onScreen = entry.isIntersecting;
      if (onScreen) play();
      else video.pause();
    }).observe(find('.hero__media'));
  };
  if (document.readyState === 'complete') start();
  else window.addEventListener('load', start, { once: true });

  toggle.addEventListener('click', () => {
    pausedByUser = !video.paused;
    if (pausedByUser) video.pause();
    else play();
    toggle.textContent = pausedByUser ? 'Play video' : 'Pause video';
  });
}

// ---------------------------------------------------------------------------
// Текст: появление по словам, подсветка манифеста, счётчики
// ---------------------------------------------------------------------------

function splitWords(element) {
  const text = element.textContent.trim();
  element.setAttribute('aria-label', text);
  if (!/^H[1-6]$/.test(element.tagName)) element.setAttribute('role', 'text');
  // После косой черты тоже можно перенести строку: APEX/ GARAGE
  element.replaceChildren(...text.split(/(\s+|(?<=\/))/).filter(Boolean).map((word) => {
    if (!word.trim()) return ' ';
    const span = document.createElement('span');
    span.className = 'word';
    span.setAttribute('aria-hidden', 'true');
    const inner = document.createElement('span');
    inner.textContent = word;
    span.append(inner);
    return span;
  }));
  return findAll('.word > span', element);
}

function initText() {
  if (!canAnimate()) return;
  findAll('[data-words]').forEach((element) => {
    gsap.from(splitWords(element), {
      yPercent: 105,
      duration: 0.8,
      ease: 'power3.out',
      stagger: 0.07,
      scrollTrigger: { trigger: element, start: 'top 88%', once: true },
    });
  });

  const manifesto = find('[data-manifesto]');
  gsap.fromTo(splitWords(manifesto), { opacity: 0.4 }, {
    opacity: 1,
    ease: 'none',
    stagger: 0.1,
    scrollTrigger: { trigger: manifesto, start: 'top 78%', end: 'bottom 48%', scrub: 0.6 },
  });

  findAll('[data-count]').forEach((element) => {
    const target = Number(element.dataset.count);
    const decimals = Number(element.dataset.decimals ?? 0);
    const state = { value: 0 };
    const write = () => { element.textContent = number(state.value, decimals); };
    ScrollTrigger.create({
      trigger: element,
      start: 'top 90%',
      once: true,
      onEnter: () => gsap.to(state, { value: target, duration: 0.9, ease: 'power3.out', onStart: write, onUpdate: write }),
    });
  });
}

// ---------------------------------------------------------------------------
// Настройки машины: ссылка, панель, табло
// ---------------------------------------------------------------------------

const LIVERY_NAMES = ['orange', 'ice', 'gold'];

function readSetup() {
  const params = new URLSearchParams(window.location.hash.slice(1));
  const setup = {};
  if (LIVERY_NAMES.includes(params.get('livery'))) setup.livery = params.get('livery');
  for (const [name, min, max] of [['rear', 0, 35], ['front', -5, 5]]) {
    const value = Number.parseFloat(params.get(name));
    if (Number.isFinite(value)) setup[name] = Math.min(max, Math.max(min, value));
  }
  return Object.keys(setup).length ? setup : null;
}

// Условная модель: крутые крылья прижимают сильнее и тормозят на прямой
function estimate(rear, front) {
  const downforce = 1450 + 22 * rear - 0.28 * rear ** 2 + 34 * front;
  const drag = 0.90 + 0.0105 * rear + 0.008 * front;
  return { downforce, speed: 352 * Math.cbrt(0.90 / drag) };
}

// Сохранённые настройки. Если браузер не даёт localStorage, они живут до закрытия страницы
function createStore() {
  const KEY = 'apex-garage-setups';
  const LIMIT = 6;
  const listeners = [];
  const isSetup = (item) => Number.isInteger(item?.id) && LIVERY_NAMES.includes(item.livery)
    && item.rear >= 0 && item.rear <= 35 && item.front >= -5 && item.front <= 5;
  const read = () => {
    try {
      const data = JSON.parse(window.localStorage.getItem(KEY) ?? '[]');
      return Array.isArray(data) ? data.filter(isSetup).slice(0, LIMIT) : [];
    } catch {
      return [];
    }
  };
  // Список читается один раз, при первом обращении: сохранение или открытие блока сравнения
  let items = null;
  const list = () => { items ??= read(); return items; };
  const write = (next) => {
    items = next;
    try {
      window.localStorage.setItem(KEY, JSON.stringify(items));
    } catch {
      // Хранилище закрыто или переполнено: список остаётся в памяти
    }
    listeners.forEach((listener) => listener());
  };
  // Вторая вкладка могла изменить список
  window.addEventListener('storage', (event) => {
    if (event.key !== KEY && event.key !== null) return;
    items = null;
    listeners.forEach((listener) => listener());
  });
  return {
    list,
    // Возвращает фразу для строки статуса
    save({ livery, rear, front }) {
      const same = list().find((item) => item.livery === livery && item.rear === rear && item.front === front);
      if (same) return `Already saved as Setup ${same.id}.`;
      if (items.length >= LIMIT) return 'Six setups are saved. Remove one in section 09 first.';
      const id = Math.max(0, ...items.map((item) => item.id)) + 1;
      write([...items, { id, livery, rear, front }]);
      return items.length < 2 ? `Saved as Setup ${id}. Save one more to compare.` : `Saved as Setup ${id}. Compare it in section 09.`;
    },
    remove: (id) => write(list().filter((item) => item.id !== id)),
    onChange: (listener) => listeners.push(listener),
  };
}

function initPanel(store) {
  const panel = find('[data-panel]');
  const rear = find('[data-rear]');
  const front = find('[data-front]');
  const status = find('[data-readout-status]');
  const copyStatus = find('[data-copy-status]');
  const shown = { downforce: 0, speed: 0 };
  const listeners = [];
  let announce = 0;

  // Деления: длинные с числом каждые 5°, короткие каждый градус
  findAll('[data-scale]').forEach((scale) => {
    const [min, max] = scale.dataset.scale.split(',').map(Number);
    for (let value = min; value <= max; value += 1) {
      const tick = document.createElement('span');
      tick.style.setProperty('--at', (value - min) / (max - min));
      if (value % 5 === 0) {
        tick.className = 'is-major';
        tick.dataset.value = String(value);
      }
      scale.append(tick);
    }
  });

  const setup = () => ({
    livery: panel.elements.livery.value,
    rear: Number(rear.value),
    front: Number(front.value),
  });

  const write = () => {
    find('[data-downforce]').textContent = number(shown.downforce);
    find('[data-speed]').textContent = number(shown.speed);
  };
  const update = (animate = true) => {
    const state = setup();
    const target = estimate(state.rear, state.front);
    for (const input of [rear, front]) {
      const share = (input.value - input.min) / (input.max - input.min);
      input.style.setProperty('--fill', share);
      input.setAttribute('aria-valuetext', `${input.value} degrees`);
    }
    find('[data-rear-value]').textContent = `${state.rear}°`;
    find('[data-front-value]').textContent = `${state.front}°`;
    if (animate && canAnimate()) {
      gsap.to(shown, { ...target, duration: 0.6, ease: 'power3.out', overwrite: true, onUpdate: write });
    } else {
      Object.assign(shown, target);
      write();
    }
    // Скринридер слышит только итог, а не каждый шаг счётчика
    window.clearTimeout(announce);
    if (animate) {
      announce = window.setTimeout(() => {
        status.textContent = `Downforce ${number(target.downforce)} kilograms, straight-line estimate ${number(target.speed)} kilometres per hour`;
      }, 700);
    }
    listeners.forEach((listener) => listener(state));
  };

  const apply = (state) => {
    if (state.livery) panel.elements.livery.value = state.livery;
    if (state.rear !== undefined) rear.value = state.rear;
    if (state.front !== undefined) front.value = state.front;
    update(false);
  };

  panel.addEventListener('input', () => {
    copyStatus.textContent = '';
    update();
  });
  panel.addEventListener('submit', (event) => event.preventDefault());
  // Ползунок в аэротрубе меняет ту же настройку. Он работает и до загрузки sections.js
  find('[data-tunnel-rear]').addEventListener('input', (event) => {
    rear.value = event.target.value;
    copyStatus.textContent = '';
    update();
  });

  find('[data-copy]').addEventListener('click', async () => {
    const state = setup();
    const params = new URLSearchParams({ livery: state.livery, rear: state.rear, front: state.front });
    window.history.replaceState(null, '', `#${params}`);
    try {
      await navigator.clipboard.writeText(window.location.href);
      copyStatus.textContent = 'Link copied.';
    } catch {
      copyStatus.textContent = 'Copy the link from the address bar.';
    }
  });

  // Сохранённые настройки сравнивает блок 09
  find('[data-save]').addEventListener('click', () => { copyStatus.textContent = store.save(setup()); });

  const scrollToConfigurator = () => find('#configurator').scrollIntoView({ behavior: 'instant' });
  const saved = readSetup();
  apply(saved ?? {});
  if (saved) {
    // Раскладка сцены и шрифты меняют высоту страницы, поэтому прокрутка после загрузки
    window.addEventListener('load', () => requestAnimationFrame(scrollToConfigurator), { once: true });
  }
  window.addEventListener('hashchange', () => {
    const next = readSetup();
    if (!next) return;
    apply(next);
    scrollToConfigurator();
  });

  return { setup, onChange: (listener) => listeners.push(listener) };
}

// ---------------------------------------------------------------------------
// Путь болида: закреплённая сцена истории и конфигуратора
// ---------------------------------------------------------------------------

// Позы камеры: азимут, высота, расстояние, точка прицела, сдвиг машины по ширине кадра
const POSES = {
  intro: { az: 196, el: 5, dist: 11.5, tx: 0, ty: 0.5, tz: 0, shift: 0 },
  chassis: { az: 212, el: 13, dist: 7.8, tx: 0, ty: 0.42, tz: -1.0, shift: 0.23 },
  aero: { az: 322, el: 12, dist: 6.4, tx: 0, ty: 0.52, tz: 1.55, shift: -0.17 },
  power: { az: 303, el: 6, dist: 7.7, tx: -0.3, ty: 0.46, tz: 0.75, shift: 0.3 },
  config: { az: 233, el: 9, dist: 12.2, tx: 0, ty: 0.34, tz: 0, shift: -0.115 },
  compact: { az: 224, el: 11, dist: 8.7, tx: 0, ty: 0.36, tz: 0, shift: 0 },
};
const CHAPTERS = ['chassis', 'aero', 'power'];

// Телефон: полный оборот за время истории. Начало и конец совпадают с позой конфигуратора.
// Расстояние подбирает сцена по габаритам модели (frameCar в viewer.js).
// Боком машина стоит напротив текста: в истории справа, в конфигураторе слева
function phonePose(progress, landscape, inConfig) {
  const pose = { az: 224 + 360 * progress, el: 13, shift: 0, rise: 0.03, room: 1 };
  if (landscape) Object.assign(pose, { shift: inConfig ? -0.24 : 0.21, rise: -0.06, room: 0.52 });
  return pose;
}

function initJourney(panel) {
  const journey = find('[data-journey]');
  const holder = find('[data-viewer]');
  const canvas = find('[data-canvas]');
  const stage = find('[data-stage]');
  const compactStage = find('[data-config-stage]');
  const story = find('#story');
  const config = find('#configurator');
  const status = find('[data-viewer-status]');
  let viewer = null;
  let context = null;
  let placed = false;
  let dragEnabled = false;
  let failed = false;

  // Раскладку меняем сразу, не дожидаясь модели: высота страницы не должна прыгать
  const layout = () => {
    const sticky = isSticky() && !failed;
    document.documentElement.classList.toggle('is-sticky', sticky);
    const parent = sticky ? stage : compactStage;
    if (holder.parentElement !== parent) parent.append(holder);
    placed = false;
    viewer?.moved();
    direct();
  };

  // Без 3D липкая сцена пуста: возвращаем обычную раскладку, где у каждой главы свой рендер.
  // Страница становится короче, поэтому читаемый раздел удерживаем на прежнем месте
  const showStaticStory = () => {
    const reading = findAll('main > section, [data-chapter], #configurator')
      .filter((element) => element.getBoundingClientRect().top <= window.innerHeight / 2).pop();
    const before = reading?.getBoundingClientRect().top ?? 0;
    failed = true;
    layout();
    if (reading) {
      const top = window.scrollY + reading.getBoundingClientRect().top - Math.max(before, 0);
      window.scrollTo({ top, behavior: 'instant' });
    }
    if (window.ScrollTrigger) ScrollTrigger.refresh();
  };

  const setDrag = (enabled) => {
    dragEnabled = enabled;
    holder.classList.toggle('is-interactive', enabled);
    canvas.tabIndex = enabled ? 0 : -1;
    if (!viewer) return;
    viewer.controls.enabled = enabled;
    if (enabled || !canAnimate()) return;
    // Вне конфигуратора машина возвращается к позе истории
    const turned = { ...viewer.user };
    gsap.to(turned, { az: 0, el: 0, duration: 0.6, ease: 'power3.out', onUpdate: () => {
      if (!dragEnabled) viewer.setOrbit(turned.az, turned.el);
    } });
  };

  function direct() {
    context?.revert();
    context = null;
    const pinned = isSticky() && !failed;
    // Тексты на телефоне сменяются и до загрузки модели
    if (!viewer) {
      if (pinned && !wideScreen.matches) context = gsap.context(directCompact);
      return;
    }
    if (!pinned) {
      Object.assign(viewer.pose, POSES.compact, { rise: 0, room: 1 });
      viewer.setFramed(!wideScreen.matches);
      viewer.setChapter('');
      setDrag(true);
      viewer.snap();
      return;
    }
    context = gsap.context(wideScreen.matches ? directWide : directCompact);
    ScrollTrigger.refresh();
    // Первая поза ставится сразу, иначе машина приехала бы издалека
    if (!placed) viewer.snap();
    placed = true;
  }

  // Телефон: угол машины привязан к прокрутке истории
  function directCompact() {
    const landscape = window.matchMedia('(orientation: landscape)');
    const chapters = findAll('[data-chapter]');
    const state = { progress: 0, config: false };
    const update = () => {
      if (viewer) Object.assign(viewer.pose, phonePose(state.progress, landscape.matches, state.config));
      const active = state.config ? -1 : Math.min(2, Math.floor(state.progress * 3));
      chapters.forEach((chapter, index) => chapter.classList.toggle('is-active', index === active));
      viewer?.invalidate();
    };
    // В конфигураторе вьюер ниже ростом и стоит над настройками, см. .is-config в styles.css
    const enterConfig = (inConfig) => {
      if (state.config === inConfig) return;
      const middle = () => {
        const box = holder.getBoundingClientRect();
        return box.top + box.height / 2;
      };
      const before = middle();
      state.config = inConfig;
      journey.classList.toggle('is-config', inConfig);
      update();
      viewer?.moved();
      viewer?.settle(before - middle());
    };
    viewer?.setChapter('');
    viewer?.setFramed(true);
    setDrag(true);
    ScrollTrigger.create({
      trigger: story,
      start: 'top top',
      end: 'bottom bottom',
      onUpdate: ({ progress }) => { state.progress = progress; update(); },
      onRefresh: ({ progress }) => { state.progress = progress; update(); },
    });
    ScrollTrigger.create({
      trigger: config,
      start: 'top 42%',
      endTrigger: journey,
      end: 'bottom top',
      onToggle: ({ isActive, progress }) => enterConfig(isActive || progress === 1),
      onRefresh: ({ isActive, progress }) => enterConfig(isActive || progress === 1),
    });
    update();
    return () => journey.classList.remove('is-config');
  }

  // Широкий экран: у каждой главы своя поза и подписи к деталям
  function directWide() {
    setDrag(false);
    viewer.setFramed(false);
    Object.assign(viewer.pose, POSES.intro, { rise: 0, room: 1 });
    // Единица времени равна 1vh прокрутки: каждая глава высотой 200vh.
    // Сглаживает движение сама сцена (FOLLOW в viewer.js), поэтому scrub без задержки
    const timeline = gsap.timeline({
      defaults: { duration: 100, ease: 'power2.inOut' },
      onUpdate: viewer.invalidate,
      scrollTrigger: { trigger: journey, start: 'top bottom', endTrigger: config, end: 'top top', scrub: true },
    });
    CHAPTERS.forEach((name, index) => {
      const at = index * 200;
      timeline.to(viewer.pose, POSES[name], at);
      // Пока читают главу, камера едва заметно плывёт
      timeline.to(viewer.pose, { az: POSES[name].az + 6, ease: 'none' }, at + 100);
    });
    timeline.to(viewer.pose, POSES.config, 600);

    let current = '';
    findAll('[data-chapter]').forEach((chapter) => {
      ScrollTrigger.create({
        trigger: chapter,
        start: 'top 12%',
        end: 'bottom 88%',
        onToggle: ({ isActive }) => {
          const name = chapter.dataset.chapter;
          if (isActive) current = name;
          else if (current === name) current = '';
          viewer.setChapter(current);
        },
      });
    });
    ScrollTrigger.create({
      trigger: config,
      start: 'top 25%',
      end: 'bottom 40%',
      onToggle: ({ isActive }) => setDrag(isActive),
    });
  }

  // Мышь и палец обрабатывает OrbitControls, стрелки добавлены для клавиатуры
  canvas.addEventListener('keydown', (event) => {
    const step = { ArrowLeft: [-10, 0], ArrowRight: [10, 0], ArrowUp: [0, 5], ArrowDown: [0, -5] }[event.key];
    if (!step || !dragEnabled || !viewer) return;
    event.preventDefault();
    viewer.setOrbit(viewer.user.az + step[0], viewer.user.el + step[1]);
  });

  const load = async () => {
    status.textContent = 'Loading the car';
    try {
      const { createViewer } = await import('./viewer.js?v=3');
      viewer = await createViewer({
        canvas,
        callouts: find('[data-callouts]'),
        compact: !wideScreen.matches,
        livery: panel.setup().livery,
        onProgress: (percent) => { status.textContent = `Loading the car, ${percent}%`; },
      });
      viewer.controls.addEventListener('start', () => holder.classList.add('is-dragging'));
      viewer.controls.addEventListener('end', () => holder.classList.remove('is-dragging'));
      let livery = viewer.firstLivery;
      const showLivery = (name, animate) => {
        livery = name;
        viewer.setLivery(name, animate).catch(() => {
          status.textContent = "This livery didn't load. Check your connection and choose it again.";
        });
      };
      panel.onChange((next) => {
        viewer.setWings(next.rear, next.front);
        if (next.livery !== livery) showLivery(next.livery, canAnimate());
      });
      // Пока модель грузилась, настройки могли измениться
      const latest = panel.setup();
      viewer.setWings(latest.rear, latest.front);
      if (latest.livery !== livery) showLivery(latest.livery, false);
      viewer.moved();
      direct();
      canvas.viewerState = viewer;
      holder.classList.add('is-ready');
      status.textContent = '';
    } catch (error) {
      console.warn('3D model is unavailable:', error);
      holder.classList.add('is-failed');
      showStaticStory();
      status.textContent = "The 3D car can't be shown in this browser. The renders and numbers on this page still work.";
    }
  };

  layout();
  wideScreen.addEventListener('change', layout);
  reducedMotion.addEventListener('change', () => window.location.reload());
  // Модель грузится, когда до сцены остаётся примерно две трети экрана
  const observer = new IntersectionObserver(([entry]) => {
    if (!entry.isIntersecting) return;
    observer.disconnect();
    load();
  }, { rootMargin: '65% 0px' });
  observer.observe(isSticky() ? journey : config);
}

// ---------------------------------------------------------------------------
// Лайтбокс
// ---------------------------------------------------------------------------

function initLightbox() {
  const dialog = find('[data-lightbox]');
  const image = find('[data-lightbox-image]');
  const modern = find('[data-lightbox-source]');
  const figure = find('figure', dialog);
  const caption = find('[data-lightbox-caption]');
  const count = find('[data-lightbox-count]');
  const items = findAll('[data-gallery] .shot');
  const buttons = findAll('button', dialog);
  let current = 0;
  let opener = null;

  const show = (index) => {
    current = (index + items.length) % items.length;
    const source = find('img', items[current]);
    // Те же файлы, что в галерее, но браузер выбирает размер под весь экран
    modern.srcset = find('source', items[current]).srcset;
    image.srcset = source.srcset;
    image.src = source.src;
    image.alt = source.alt;
    caption.textContent = find('.shot__caption', items[current]).textContent;
    count.textContent = `${current + 1} of ${items.length}`;
  };

  items.forEach((item, index) => {
    item.addEventListener('click', () => {
      opener = item;
      show(index);
      document.documentElement.classList.add('is-locked');
      dialog.showModal();
      find('[data-lightbox-close]').focus();
    });
  });
  find('[data-lightbox-close]').addEventListener('click', () => dialog.close());
  find('[data-lightbox-prev]').addEventListener('click', () => show(current - 1));
  find('[data-lightbox-next]').addEventListener('click', () => show(current + 1));
  dialog.addEventListener('keydown', (event) => {
    if (event.key === 'ArrowLeft') show(current - 1);
    if (event.key === 'ArrowRight') show(current + 1);
    if (event.key === 'Tab') {
      // Фокус ходит только по кнопкам окна
      event.preventDefault();
      const step = event.shiftKey ? -1 : 1;
      const index = buttons.indexOf(document.activeElement);
      buttons[(index + step + buttons.length) % buttons.length].focus();
    }
  });
  // Листание свайпом: горизонтальный жест длиннее 48 px
  let swipe = null;
  figure.addEventListener('pointerdown', (event) => { swipe = { x: event.clientX, y: event.clientY }; });
  figure.addEventListener('pointerup', (event) => {
    if (!swipe) return;
    const x = event.clientX - swipe.x;
    const y = event.clientY - swipe.y;
    swipe = null;
    if (Math.abs(x) > 48 && Math.abs(x) > Math.abs(y) * 1.5) show(current + (x < 0 ? 1 : -1));
  });
  figure.addEventListener('pointercancel', () => { swipe = null; });
  dialog.addEventListener('click', (event) => {
    if (event.target === dialog) dialog.close();
  });
  dialog.addEventListener('close', () => {
    document.documentElement.classList.remove('is-locked');
    opener?.focus();
  });
}

// ---------------------------------------------------------------------------
// Форма для партнёров
// ---------------------------------------------------------------------------

const isEmail = (value) => /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(value);

// Экранная клавиатура выезжает не сразу, после этого поле ставим в видимую часть
function keepInView(field) {
  field.addEventListener('focus', () => {
    if (!touchScreen.matches) return;
    window.setTimeout(() => {
      if (document.activeElement === field) field.scrollIntoView({ block: 'center', behavior: reducedMotion.matches ? 'auto' : 'smooth' });
    }, 300);
  });
}

function initForm() {
  const form = find('[data-form]');
  const status = find('[data-form-status]');
  const address = 'partners@apexgarage.example';
  const fields = findAll('input, select, textarea', form);
  const emptyMessages = {
    name: 'Enter your name.',
    company: 'Enter your company name.',
    email: 'Enter your email address.',
    package: 'Select a package.',
    message: 'Tell us what you have in mind.',
  };
  // Проверку и тексты ошибок берём на себя, браузерные подсказки выключаем
  form.noValidate = true;

  const validate = (field) => {
    const value = field.value.trim();
    let message = '';
    if (!value) message = emptyMessages[field.name];
    else if (field.type === 'email' && !isEmail(value)) {
      message = 'Enter a full email address, like name@company.com.';
    }
    const error = document.getElementById(`${field.id}-error`);
    error.textContent = message;
    error.hidden = !message;
    field.setAttribute('aria-invalid', String(Boolean(message)));
    return !message;
  };

  fields.forEach((field) => {
    field.addEventListener('input', () => {
      if (field.getAttribute('aria-invalid') === 'true') validate(field);
    });
    keepInView(field);
  });

  findAll('[data-package]').forEach((button) => {
    button.addEventListener('click', () => {
      form.elements.package.value = button.dataset.package;
      validate(form.elements.package);
      const next = fields.find((field) => !field.value.trim()) ?? form.elements.package;
      form.scrollIntoView({ behavior: reducedMotion.matches ? 'auto' : 'smooth', block: 'center' });
      next.focus({ preventScroll: true });
    });
  });

  form.addEventListener('submit', (event) => {
    event.preventDefault();
    status.textContent = '';
    const invalid = fields.filter((field) => !validate(field));
    if (invalid.length) {
      invalid[0].focus();
      return;
    }
    const data = Object.fromEntries(fields.map((field) => [field.name, field.value.trim()]));
    const subject = `${data.package} package request from ${data.company}`;
    const body = [
      `Name: ${data.name}`,
      `Company: ${data.company}`,
      `Email: ${data.email}`,
      `Package: ${data.package}`,
      '',
      data.message,
    ].join('\r\n');
    window.location.href = `mailto:${address}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
    status.textContent = `Your email app should open with the request filled in. If it doesn't, write to ${address}.`;
  });
}

/* ---------- Поворот телефона ---------- */

// После поворота высота страницы другая, а прокрутка в пикселях прежняя, и вместо
// конфигуратора на экране оказался бы другой раздел. Запоминаем, что стояло
// на линии взгляда, и возвращаем это место
function initRotation() {
  const LINE = 0.65;
  const places = findAll('main > section, #story, #configurator, .config__head, .readouts, .liveries, .panel input[type="range"]');
  let width = window.innerWidth;
  let place = null;

  const remember = () => {
    // Браузер сам сдвигает прокрутку во время поворота, это место не запоминаем
    if (window.innerWidth !== width) return;
    const line = window.innerHeight * LINE;
    const element = places.filter((item) => item.getBoundingClientRect().top <= line).pop();
    if (!element) {
      place = null;
      return;
    }
    const box = element.getBoundingClientRect();
    place = { element, part: Math.min(1, (line - box.top) / (box.height || 1)) };
  };

  const restore = () => {
    if (canAnimate()) ScrollTrigger.refresh();
    if (place && window.scrollY > 0) {
      const box = place.element.getBoundingClientRect();
      const top = window.scrollY + box.top + box.height * place.part - window.innerHeight * LINE;
      window.scrollTo({ top, behavior: 'instant' });
    }
    if (canAnimate()) ScrollTrigger.update();
    width = window.innerWidth;
  };

  window.addEventListener('scroll', remember, { passive: true });
  window.addEventListener('resize', () => {
    if (window.innerWidth === width) return;
    if (touchScreen.matches) requestAnimationFrame(restore);
    else width = window.innerWidth;
  });
}

/* ---------- Блоки после конфигуратора ---------- */

// Код блоков загружается, когда до первого из них остаётся полтора экрана
function loadSections(panel, store) {
  const observer = new IntersectionObserver((entries) => {
    if (!entries.some((entry) => entry.isIntersecting)) return;
    observer.disconnect();
    import('./sections.js?v=2').then(({ initSections }) => initSections({
      find, findAll, number, estimate, isEmail, keepInView, reducedMotion, panel, store,
    })).catch((error) => console.warn('Sections are unavailable:', error));
  }, { rootMargin: '150% 0px' });
  findAll('.entry').forEach((section) => observer.observe(section));
}

initHeader();
initHeroVideo();
const store = createStore();
const panel = initPanel(store);
initJourney(panel);
initRotation();
loadSections(panel, store);
initText();
initLightbox();
initForm();
// Стили и шрифты меняют высоту страницы, точки прокрутки пересчитываются
if (canAnimate()) document.fonts?.ready.then(() => ScrollTrigger.refresh());
window.addEventListener('load', () => {
  if (canAnimate()) ScrollTrigger.refresh();
  // Ссылка сразу на раздел: до загрузки стилей он стоял в другом месте
  if (/^#[a-z]+$/.test(window.location.hash)) find(window.location.hash)?.scrollIntoView({ behavior: 'instant' });
}, { once: true });
