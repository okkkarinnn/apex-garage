#!/usr/bin/env bash
# Собирает ролики первого экрана из кадров render_hero.py, по 144 кадра 0001.png … 0144.png:
#   bash scripts/encode_video.sh <папка широких кадров> <папка вертикальных кадров>
# Вместо папки можно поставить "-", тогда этот ролик пропускается.
# Нужен ffmpeg с libx264. Другой путь к нему: FFMPEG=/путь/ffmpeg bash scripts/encode_video.sh …
set -euo pipefail
wide="${1:?Укажите папку широких кадров или -}"
tall="${2:?Укажите папку вертикальных кадров или -}"
out="$(cd "$(dirname "$0")/.." && pwd)/assets/video"
ffmpeg="${FFMPEG:-ffmpeg}"

encode() { # имя, качество, папка кадров
  [ "$3" = "-" ] && return
  "$ffmpeg" -y -loglevel error -framerate 24 -i "$3/%04d.png" \
    -c:v libx264 -profile:v high -pix_fmt yuv420p -preset veryslow -crf "$2" -g 48 \
    -colorspace bt709 -color_primaries bt709 -color_trc bt709 \
    -vf "scale=out_color_matrix=bt709:out_range=tv" -movflags +faststart -an "$out/$1"
}

encode hero.mp4 19 "$wide"
encode hero-mobile.mp4 22 "$tall"
ls -l "$out"
