"""Рендеры для блоков после конфигуратора: слои для аэротрубы и три карточки с историями.

Запуск из корня проекта:
    blender -b --factory-startup -P scripts/render_sections.py -- --out <папка>
    blender -b --factory-startup -P scripts/render_sections.py -- --out <папка> --draft --only wheel

Затем `python scripts/pack_sections.py <папка>` собирает из PNG картинки сайта.

Аэротруба: вид строго сбоку без перспективы. Кузов, крылья и ближние колёса лежат в разных
слоях, поэтому страница поворачивает крыло вокруг его оси так же, как 3D-модель.
"""
import argparse
import math
import sys
import traceback
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from render_site import MODEL, TINTS, aim, linear, paint, setup, shader_of, studio  # noqa: E402

# Кадр трубы в метрах: 6,2 вдоль машины, 1,344 по высоте, низ на 4 см ниже дороги.
# Середина кадра на 34 см впереди центра модели
TUNNEL = {"size": (1600, 347), "length": 6.2, "bottom": -.04, "center": .34}
# Шесть условий света: цвет и сила фона, затем цвет и множитель для всех ламп
LIGHTS = [("#0A0A0C", 2.2, "#FFFFFF", 1.0), ("#7A8694", 1.0, "#DCE6F2", .6),
          ("#4A2010", 1.5, "#FFA868", 1.3), ("#0C2238", 1.8, "#8CC8FF", 1.4),
          ("#1C241C", 1.6, "#E8FFD8", 1.3), ("#0A0A0C", 1.0, "#FFC890", .7)]


def descendants(name):
    root = bpy.data.objects[name]
    return {root, *root.children_recursive}


def tunnel(folder, camera, scale):
    scene = bpy.context.scene
    bpy.data.objects["StudioFloor"].hide_render = True
    scene.render.film_transparent = True
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = TUNNEL["length"]
    width, height = TUNNEL["size"]
    middle = TUNNEL["bottom"] + TUNNEL["length"] * height / width / 2
    camera.location = (-12, TUNNEL["center"], middle)
    aim(camera, (0, TUNNEL["center"], middle))
    scene.render.resolution_x, scene.render.resolution_y = width, height
    scene.render.resolution_percentage = scale
    # Ровный свет сбоку: в тёмной студии чёрный кузов слился бы с фоном страницы
    data = bpy.data.lights.new("TunnelSide", "AREA")
    data.shape, data.size, data.size_y, data.energy = "RECTANGLE", 8, 1.6, 260
    light = bpy.data.objects.new("TunnelSide", data)
    light.location = (-6, 0, 3.4)
    scene.collection.objects.link(light)
    aim(light, (0, 0, .4))
    meshes = {obj for obj in bpy.data.collections["Car"].objects if obj.type == "MESH"}
    rear, front = descendants("RearWing") & meshes, descendants("FrontWing") & meshes
    wheels = (descendants("Wheel_FL") | descendants("Wheel_RL")) & meshes
    layers = {"body": meshes - rear - front - wheels, "rear": rear, "front": front, "wheels": wheels}
    for livery in TINTS:
        paint(livery)
        for name, shown in layers.items():
            for obj in meshes:
                obj.visible_camera = obj in shown
            scene.render.filepath = str(folder / f"tunnel_{livery}_{name}.png")
            bpy.ops.render.render(write_still=True)
    for obj in meshes:
        obj.visible_camera = True
    bpy.data.objects.remove(light)
    scene.render.film_transparent = False
    bpy.data.objects["StudioFloor"].hide_render = False
    camera.data.type = "PERSP"


def shoot(folder, camera, name, location, target, lens, scale):
    scene = bpy.context.scene
    camera.location, camera.data.lens = location, lens
    aim(camera, target)
    scene.render.resolution_x, scene.render.resolution_y = 1200, 800
    scene.render.resolution_percentage = scale
    scene.render.filepath = str(folder / f"{name}.png")
    bpy.ops.render.render(write_still=True)


def lamp(name, location, target, size, power, color=(1, 1, 1)):
    data = bpy.data.lights.new(name, "AREA")
    data.size, data.energy, data.color = size, power, color
    obj = bpy.data.objects.new(name, data)
    obj.location = location
    bpy.context.scene.collection.objects.link(obj)
    aim(obj, target)
    return obj


def mount(folder, camera, scale):
    """Крепление заднего крыла: стойка «лебединая шея» крупно."""
    lamps = [lamp("MountKey", (-1.6, -1.2, 2.2), (0, -2.2, .9), .8, 45, (1, .96, .9)),
             lamp("MountRim", (1.6, -3.6, 1.7), (0, -2.2, .9), .7, 40, (.7, .86, 1))]
    shoot(folder, camera, "story_mount", (-1.55, -.55, 1.62), (-.06, -2.22, .84), 54, scale)
    for item in lamps:
        bpy.data.objects.remove(item)


def livery(folder, camera, scale):
    """Одна и та же камера при шести вариантах света. Полосы склеивает pack_sections.py."""
    world = bpy.context.scene.world
    background = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    lights = [obj for obj in bpy.context.scene.objects if obj.type == "LIGHT"]
    start = [(obj, obj.data.energy, tuple(obj.data.color)) for obj in lights]
    for index, (sky, strength, color, power) in enumerate(LIGHTS):
        background.inputs[0].default_value = (*linear(sky), 1)
        background.inputs[1].default_value = strength
        for obj, energy, _ in start:
            obj.data.energy, obj.data.color = energy * power, linear(color)
        shoot(folder, camera, f"story_livery_{index}", (-7.4, 1.9, 1.25), (0, .28, .40), 38, scale)
    background.inputs[0].default_value = (*linear("#0A0A0C"), 1)
    background.inputs[1].default_value = 2.2
    for obj, energy, color in start:
        obj.data.energy, obj.data.color = energy, color


def wheel(folder, camera, scale):
    """Руль глазами гонщика."""
    accent = bpy.data.materials["Accent"]
    # В модели восемь кнопок, девятая под экраном добавлена для этого кадра
    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=.0065, depth=.009,
                                        location=(0, .8455, .537), rotation=(math.pi / 2, 0, 0))
    button = bpy.context.object
    button.data.materials.append(accent)
    lamps = [lamp("WheelKey", (-.35, .25, 1.35), (0, .86, .55), .35, 9, (1, .95, .88)),
             lamp("WheelRim", (.5, .55, 1.1), (0, .86, .55), .25, 6, (.6, .82, 1))]
    camera.data.clip_start = .01
    shoot(folder, camera, "story_wheel", (.05, .40, .72), (0, .86, .550), 42, scale)
    for item in (*lamps, button):
        bpy.data.objects.remove(item)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument("--only", nargs="*", choices=("tunnel", "mount", "livery", "wheel"))
    parser.add_argument("--draft", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    folder = Path(args.out).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(MODEL))
    studio()
    setup(24 if args.draft else 128)
    scene = bpy.context.scene
    camera = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
    scene.collection.objects.link(camera)
    scene.camera = camera
    scene.render.image_settings.file_format = "PNG"
    paint("orange")
    for name, render in (("mount", mount), ("livery", livery), ("wheel", wheel), ("tunnel", tunnel)):
        if not args.only or name in args.only:
            render(folder, camera, 50 if args.draft else 100)
            print("Готово:", name, flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
