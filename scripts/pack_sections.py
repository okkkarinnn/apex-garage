"""Собирает картинки блоков после конфигуратора из PNG, которые сделал render_sections.py.

    python scripts/pack_sections.py <папка с PNG>

tunnel-<ливрея>-<ширина>.webp: четыре слоя машины друг под другом (кузов, заднее крыло,
переднее крыло, колёса) с прозрачным фоном. render_story_*: фото для трёх карточек.
Печатает верхний контур машины для sections.js.
"""
import sys
from pathlib import Path

from PIL import Image, ImageChops

IMAGES = Path(__file__).resolve().parent.parent / "assets" / "img"
LAYERS = ("body", "rear", "front", "wheels")


def main():
    folder = Path(sys.argv[1])
    for livery in ("orange", "ice", "gold"):
        layers = [Image.open(folder / f"tunnel_{livery}_{name}.png").convert("RGBA") for name in LAYERS]
        width, height = layers[0].size
        sheet = Image.new("RGBA", (width, height * len(layers)))
        for index, layer in enumerate(layers):
            sheet.paste(layer, (0, index * height))
        for size in (1600, 800):
            image = sheet
            if width != size:
                # Высота слоя обязана остаться целой, иначе слои поползут друг на друга
                image = sheet.resize((size, round(height * size / width) * len(layers)), Image.LANCZOS)
            image.save(IMAGES / f"tunnel-{livery}-{size}.webp", quality=80, alpha_quality=85, method=6)

    # Полоса на каждое из шести условий света, кадр у всех один
    shots = [Image.open(folder / f"story_livery_{i}.png").convert("RGB") for i in range(6)]
    photo = shots[0].copy()
    step = photo.width // len(shots)
    for index, shot in enumerate(shots):
        photo.paste(shot.crop((index * step, 0, (index + 1) * step, shot.height)), (index * step, 0))
    stories = {"livery": photo}
    for name in ("mount", "wheel"):
        stories[name] = Image.open(folder / f"story_{name}.png").convert("RGB")
    for name, image in stories.items():
        for size in (480, 800, 1200):
            copy = image.resize((size, size * 2 // 3), Image.LANCZOS)
            copy.save(IMAGES / f"render_story_{name}-{size}.webp", quality=80, method=6)
            copy.save(IMAGES / f"render_story_{name}-{size}.avif", quality=58, speed=2)

    # Верх силуэта без заднего крыла: 48 точек, доля высоты кадра от его низа
    silhouette = Image.new("L", (width, height))
    for name in ("body", "front", "wheels"):
        alpha = Image.open(folder / f"tunnel_orange_{name}.png").convert("RGBA").getchannel("A")
        silhouette = ImageChops.lighter(silhouette, alpha.point(lambda value: 255 * (value > 128)))
    points = []
    for index in range(48):
        box = silhouette.crop((index * width // 48, 0, (index + 1) * width // 48, height)).getbbox()
        points.append(round(1 - box[1] / height, 3) if box else 0)
    print("HULL =", points)
    for path in sorted([*IMAGES.glob("tunnel-*"), *IMAGES.glob("render_story_*")]):
        print(f"{path.stat().st_size / 1024:7.1f} KB  {path.name}")


if __name__ == "__main__":
    main()
