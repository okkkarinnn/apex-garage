#!/usr/bin/env bash
# Собирает ролики первого экрана из 144 кадров render_hero.py:
#   bash scripts/encode_video.sh <папка с кадрами 0001.png … 0144.png>
# Нужен ffmpeg с libx264. Другой путь к нему: FFMPEG=/путь/ffmpeg bash scripts/encode_video.sh …
set -euo pipefail
frames="${1:?Укажите папку с кадрами}"
out="$(cd "$(dirname "$0")/.." && pwd)/assets/video"
ffmpeg="${FFMPEG:-ffmpeg}"

encode() { # имя, качество, фильтр
  "$ffmpeg" -y -loglevel error -framerate 24 -i "$frames/%04d.png" \
    -c:v libx264 -profile:v high -pix_fmt yuv420p -preset veryslow -crf "$2" -g 48 \
    -colorspace bt709 -color_primaries bt709 -color_trc bt709 \
    -vf "$3scale=out_color_matrix=bt709:out_range=tv" -movflags +faststart -an "$out/$1"
}

encode hero.mp4 19 ""
# Телефон держат вертикально, поэтому из кадра вырезана часть с машиной без уменьшения
encode hero-mobile.mp4 21 "crop=810:1080:688:0,"
ls -l "$out"
