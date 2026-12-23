"""Готовит изображения сайта: PNG из render_site.py в WebP и AVIF нескольких размеров.

    python scripts/pack_images.py <папка с PNG>

Нужен Pillow с поддержкой AVIF. В той же папке ищет poster.png, первый кадр видео:
из него получаются широкий и вертикальный постеры первого экрана.
"""
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
IMAGES = ROOT / "assets" / "img"
TEXTURES = ROOT / "assets" / "textures"
WEBP, AVIF = 80, 58
RENDERS = {"front": (480, 800, 1200, 1600), "rear": (480, 800, 1200), "cockpit": (480, 800, 1200),
           "chassis": (480, 800, 1200), "aero": (480, 800, 1200), "power": (480, 800, 1200)}
# Вертикальный кадр вырезан там же, где и hero-mobile.mp4
MOBILE_CROP = (688, 0, 688 + 810, 1080)


def resized(image, width):
    if image.width == width:
        return image
    return image.resize((width, round(image.height * width / image.width)), Image.LANCZOS)


def save(image, name, avif=True):
    image.save(IMAGES / f"{name}.webp", quality=WEBP, method=6)
    if avif:
        image.save(IMAGES / f"{name}.avif", quality=AVIF, speed=2)


def main():
    folder = Path(sys.argv[1])

    def source(name):
        return Image.open(folder / f"{name}.png").convert("RGB")

    for name, widths in RENDERS.items():
        image = source(name)
        for width in widths:
            save(resized(image, width), f"render_{name}-{width}")
    for name in ("orange", "ice", "gold"):
        save(resized(source(f"livery_{name}"), 480), f"render_livery_{name}", avif=False)
        # Ливреи модели: полный размер для больших экранов, половинный для телефонов
        texture = Image.open(TEXTURES / f"livery_{name}.png").convert("RGB")
        for size in (4096, 2048):
            resized(texture, size).save(TEXTURES / f"livery_{name}-{size}.webp",
                                        quality=WEBP, method=6)
    source("og").save(IMAGES / "og.jpg", quality=86, optimize=True, progressive=True)
    source("shadow").convert("L").save(TEXTURES / "floor_shadow.webp", quality=90)
    poster = source("poster")
    save(poster, "hero-poster")
    save(resized(poster, 1280), "hero-poster-1280")
    save(poster.crop(MOBILE_CROP), "hero-poster-mobile")

    for path in sorted([*IMAGES.glob("*"), *TEXTURES.glob("*.webp")]):
        print(f"{path.stat().st_size / 1024:7.1f} KB  {path.relative_to(ROOT).as_posix()}")


if __name__ == "__main__":
    main()
