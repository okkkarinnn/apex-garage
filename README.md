# APEX/GARAGE — Concept 2028

Одностраничный сайт-конфигуратор вымышленного гоночного болида на сезон 2028.
Посетитель крутит 3D-модель, меняет ливрею и углы крыльев и видит, как меняются
условные показатели. Команда APEX/GARAGE Racing и все цифры на сайте вымышлены.

Для запуска сборка не нужна: HTML, CSS и JavaScript-модули, все библиотеки и шрифты лежат
в проекте.

## Запуск

Модули и GLB не загружаются по `file://`, поэтому нужен локальный сервер.
Из корня проекта:

```bash
npx serve
```

или

```bash
python -m http.server 8000
```

Во втором случае сайт откроется на <http://localhost:8000>.

## Публикация на GitHub Pages

Код лежит в <https://github.com/okkkarinnn/apex-garage>. Почта `partners@apexgarage.example`
условная, замените её на настоящую. Если сайт переедет на другой адрес, поправьте `og:url` и
`og:image` в `index.html`: соцсетям нужен полный адрес, поэтому только эти ссылки абсолютные.

1. Откройте в репозитории **Settings → Pages** и в поле **Source** выберите **GitHub Actions**.
2. Если первый запуск успел упасть до этой настройки, откройте вкладку **Actions**, выберите
   **Deploy to GitHub Pages** и нажмите **Run workflow**.
3. Адрес появится вверху страницы **Settings → Pages** и в завершённом запуске на вкладке
   **Actions**: `https://okkkarinnn.github.io/apex-garage/`.

Дальше сайт обновляется сам после каждого `git push` в `main`. На бесплатном тарифе Pages
работает только для публичных репозиториев.

Публикуется не весь репозиторий. `scripts/make_site.sh` собирает папку `_site` из файлов, которые
нужны посетителю, и останавливается, если она больше 25 МБ. Проверить её локально:

```bash
bash scripts/make_site.sh
python -m http.server 8000 --directory _site
```

Если репозиторий называется иначе, поменяйте путь `/apex-garage/` в `404.html`.

## Версии файлов

GitHub Pages и браузеры хранят файлы в кеше. После правки увеличьте номер в ссылке на файл,
иначе часть посетителей увидит старую версию:

| Файл | Где стоит номер |
| --- | --- |
| `styles.css?v=5`, `app.js?v=5` | `index.html` |
| `hero.mp4?v=2`, `hero-mobile.mp4?v=2`, `hero-poster-mobile.*?v=2` | `index.html` |
| `viewer.js?v=3`, `sections.js?v=2` | `app.js` |
| `concept-web.glb?v=1`, `studio.png?v=1`, `three.bundle.min.js?v=2` | `viewer.js` |

После правки `viewer.js` или `sections.js` поднимите и номер `app.js`: ссылка на него лежит внутри.

## Блоки после конфигуратора

Код блоков 05–10 лежит в `sections.js` и загружается, когда посетитель подходит к ним. Аэротруба,
время круга и сравнение берут углы крыльев из конфигуратора. Формула прижимной силы и скорости
одна на весь сайт: `estimate` в `app.js`. Модель круга: `createLapModel` в `sections.js`.
Сохранённые настройки (до шести) хранит `localStorage`, ключ `apex-garage-setups`.

## Пересборка ассетов

Если `blender` нет в PATH, укажите полный путь к исполняемому файлу. Для версии из Steam это
`<библиотека Steam>/steamapps/common/Blender/blender.exe`.

### Блоки после конфигуратора

```bash
blender -b --factory-startup -P scripts/render_sections.py -- --out <папка>
python scripts/pack_sections.py <папка>
```

Получаются слои машины для аэротрубы (`tunnel-*`) и фото трёх карточек (`render_story_*`).
Вторая команда печатает контур машины `HULL`: при смене модели перенесите его в `sections.js`.

### Модель

```bash
blender -b --factory-startup -P scripts/build_car.py
blender -b --factory-startup -P scripts/build_web_model.py
blender -b --factory-startup -P scripts/render_preview.py
```

Первая команда собирает болид из блоков `scripts/modeling/`, запекает три ливреи и записывает
исходную модель `concept.glb`. Вторая делает из неё облегчённую `concept-web.glb` для сайта:
детали объединены по материалам, геометрия сжата Draco. Третья рендерит семь превью в `renders/`.

### Видео первого экрана

```bash
blender -b -P scripts/render_hero.py -- --frames <папка 1>
blender -b -P scripts/render_hero.py -- --frames <папка 2> --vertical
bash scripts/encode_video.sh <папка 1> <папка 2>
```

Нужны видеокарта и ffmpeg. На RTX 3050 Laptop широкий ролик рендерится около 12 минут,
вертикальный около 18. Готовые кадры пропускаются, поэтому после правок сцены укажите новую
папку. Последняя команда собирает `hero.mp4` (1920×1080) и `hero-mobile.mp4` (1080×1920).

### Картинки

```bash
blender -b --factory-startup -P scripts/render_site.py -- --out <папка>
python scripts/pack_images.py <папка>
```

Второй команде нужен Pillow. Она делает WebP и AVIF нескольких размеров и ливреи для сайта.
Файлы `poster.png` и `poster_mobile.png` в той же папке, первые кадры роликов, станут постерами.

### Шрифты, three.js и отражения

- `scripts/build_fonts.py` вырезает из вариативных шрифтов латиницу и кириллицу. Нужны
  `fonttools` и `brotli`.
- `scripts/three-entry.js` перечисляет, что нужно от three.js. Команда сборки
  `three.bundle.min.js` записана в начале файла.
- `scripts/bake_environment.html` считает отражения студии. Откройте страницу через локальный
  сервер, скачайте `studio.png` и положите его в `assets/textures/`.

В Archivo нет кириллицы. Если заголовок написать по-русски, его наберёт жирный Inter Tight.

## Структура

| Путь | Назначение |
| --- | --- |
| `index.html` | Страница и стили первого экрана |
| `styles.css`, `app.js` | Остальные стили и логика |
| `viewer.js` | 3D-сцена болида, загружается при подходе к ней |
| `404.html`, `.nojekyll`, `.github/workflows/pages.yml` | Публикация на GitHub Pages |
| `assets/` | Шрифты, картинки, модели, текстуры, видео |
| `vendor/` | Локальные копии three.js, декодера Draco и GSAP |
| `scripts/` | Модель, рендер, упаковка ассетов, сборка `_site` |
| `scripts/build_car_v1_primitives.py` | Первая версия модели, хранится для истории |
| `renders/` | Превью модели и скриншоты сайта |
| `TEST_NOTES.md` | Журнал работы и замеры |

## Ассеты и источники

| Ассет | Файл | Источник |
| --- | --- | --- |
| Модель для сайта | `assets/models/concept-web.glb` | `scripts/build_web_model.py`, Blender |
| Исходная модель | `assets/models/concept.glb` | `scripts/build_car.py`, Blender; не публикуется |
| Ливреи | `assets/textures/livery_*` | `scripts/build_car.py`; PNG исходные, WebP для сайта |
| Отражения студии | `assets/textures/studio.png` | `scripts/bake_environment.html` |
| Видео первого экрана | `assets/video/` | `scripts/render_hero.py`, Blender Cycles |
| Картинки сайта | `assets/img/render_*`, `hero-poster*`, `og.jpg` | `scripts/render_site.py`, Blender Cycles |
| I1–I6 и I8 | `assets/img/i1-hero.webp` … `i6-carbon.webp`, `i8-social.jpg` | Higgsfield, Nano Banana 3; не публикуются |
| I7, эмблема | `assets/img/i7-logo.webp`, `logo.webp`, `favicon.png` | Higgsfield, Nano Banana 3; фон убран, цвет приведён к `#FF5A1F` |
| three.js | `vendor/three/` | npm-пакет `three` 0.188, MIT; декодер Draco, Apache 2.0 |
| GSAP и ScrollTrigger | `vendor/gsap/` | npm-пакет `gsap`, стандартная бесплатная лицензия GSAP |
| Archivo, Inter Tight, JetBrains Mono | `assets/fonts/` | SIL Open Font License, тексты лицензий рядом |
