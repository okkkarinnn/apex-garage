#!/usr/bin/env bash
# Собирает папку _site: только файлы, которые нужны посетителю.
#   bash scripts/make_site.sh [папка]
# Исходники (concept.glb, ливреи PNG, картинки Higgsfield, scripts, renders) остаются в репозитории.
set -euo pipefail
cd "$(dirname "$0")/.."
site="${1:-_site}"
if [ -e "$site" ] && [ ! -e "$site/.nojekyll" ]; then
  echo "Папка $site занята другими файлами" >&2
  exit 1
fi
rm -rf "$site"
mkdir -p "$site"/assets/{img,models,textures}

cp index.html 404.html styles.css app.js viewer.js sections.js .nojekyll "$site/"
cp -r vendor "$site/"
cp -r assets/fonts assets/video "$site/assets/"
cp assets/models/concept-web.glb "$site/assets/models/"
cp assets/textures/{studio.png,floor_shadow.webp} assets/textures/livery_*-{2048,4096}.webp "$site/assets/textures/"
cp assets/img/{favicon.png,logo.webp,og.jpg} assets/img/hero-poster* assets/img/render_* assets/img/tunnel-* "$site/assets/img/"

bytes=$(find "$site" -type f -exec cat {} + | wc -c)
echo "$site: $(find "$site" -type f | wc -l) файлов, $((bytes / 1024)) КБ"
if [ "$bytes" -gt $((25 * 1024 * 1024)) ]; then
  echo "Сайт больше 25 МБ" >&2
  exit 1
fi
