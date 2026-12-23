"""Собирает woff2 для сайта из полных шрифтов Google Fonts. Нужны fonttools и brotli.

    python scripts/build_fonts.py <папка с archivo.ttf, intertight.ttf, jetbrains.ttf>

Исходники: github.com/google/fonts, папки ofl/archivo, ofl/intertight, ofl/jetbrainsmono.
В Archivo нет кириллицы, поэтому для кириллических заголовков собран жирный Inter Tight.
"""
import sys
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

OUTPUT = Path(__file__).resolve().parent.parent / "assets" / "fonts"
LATIN = [*range(0x20, 0x7F), *range(0xA0, 0x180), 0x2BC, 0x2C6, 0x2DA, 0x2DC,
         *range(0x2010, 0x2028), 0x2030, 0x2032, 0x2033, 0x2039, 0x203A, 0x2044, 0x20AC, 0x2122,
         0x2190, 0x2191, 0x2192, 0x2193, 0x2212]
CYRILLIC = [*range(0x400, 0x460), 0x490, 0x491, 0x4B0, 0x4B1, 0x2116]
# имя файла: (исходник, диапазоны осей, символы)
FILES = {
    "archivo-latin": ("archivo.ttf", {"wght": (700, 800), "wdth": (100, 125)}, LATIN),
    "inter-tight-latin": ("intertight.ttf", {"wght": (400, 600)}, LATIN),
    "inter-tight-cyrillic": ("intertight.ttf", {"wght": (400, 800)}, CYRILLIC),
    "jetbrains-mono-latin": ("jetbrains.ttf", {"wght": 500}, LATIN),
    "jetbrains-mono-cyrillic": ("jetbrains.ttf", {"wght": 500}, CYRILLIC),
}


def main():
    folder = Path(sys.argv[1])
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for name, (source, axes, characters) in FILES.items():
        font = instancer.instantiateVariableFont(TTFont(folder / source), axes)
        options = subset.Options()
        options.flavor = "woff2"
        options.layout_features = ["kern", "mark", "mkmk", "ccmp", "locl", "liga", "calt", "tnum"]
        # Стрелочные лигатуры JetBrains Mono в числах не нужны
        if "jetbrains" in source:
            options.layout_features = ["kern", "mark", "mkmk", "ccmp", "locl"]
        worker = subset.Subsetter(options)
        worker.populate(unicodes=characters)
        worker.subset(font)
        path = OUTPUT / f"{name}.woff2"
        font.flavor = "woff2"
        font.save(path)
        print(f"{path.stat().st_size / 1024:6.1f} KB  {path.name}")


if __name__ == "__main__":
    main()
