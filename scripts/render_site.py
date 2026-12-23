"""Изображения для сайта: тёмная студия, одна и та же модель concept.glb.

Запуск из корня проекта:
    blender -b --factory-startup -P scripts/render_site.py -- --out <папка>
    blender -b --factory-startup -P scripts/render_site.py -- --out <папка> --draft --only front aero

Скрипт пишет PNG. Команда `python scripts/pack_images.py <папка>` переводит их в WebP и JPG
для assets/img. Мягкая тень для пола конфигуратора рендерится ракурсом shadow.
"""
import argparse
import math
import sys
import traceback
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

ROOT = Path(__file__).resolve().parent.parent
MODEL = ROOT / "assets" / "models" / "concept.glb"
TEXTURES = ROOT / "assets" / "textures"

# имя: (ширина, высота, камера, цель, фокус, ливрея)
VIEWS = {
    "front": (1600, 1200, (-3.5, 7.8, .80), (.12, .85, .34), 60, "orange"),
    "rear": (1200, 900, (-2.7, -5.8, 1.25), (-.10, -1.45, .46), 52, "orange"),
    "cockpit": (1200, 900, (-2.1, 3.0, 1.75), (-.08, .45, .62), 60, "orange"),
    "chassis": (1200, 900, (-3.7, 6.2, 1.45), (.10, 1.20, .32), 47, "orange"),
    "aero": (1200, 900, (-3.3, -5.0, 1.6), (-.15, -1.45, .46), 47, "orange"),
    "power": (1200, 900, (-6.4, -1.5, .95), (-.4, -.30, .40), 52, "orange"),
    "livery_orange": (640, 400, (-6.8, 3.6, 1.05), (0, .60, .36), 46, "orange"),
    "livery_ice": (640, 400, (-6.8, 3.6, 1.05), (0, .60, .36), 46, "ice"),
    "livery_gold": (640, 400, (-6.8, 3.6, 1.05), (0, .60, .36), 46, "gold"),
    "og": (1200, 630, (-5.4, 7.0, 1.2), (0, .55, .36), 54, "orange"),
}
# ливрея: (полоса на шинах и суппорты, свечение кромок)
TINTS = {"orange": ("#FF5A1F", "#FFB27A"), "ice": ("#2FA8E0", "#7FD6FF"),
         "gold": ("#D9A441", "#FFE2A0")}
SHADOW_SIZE = 8.0


def linear(hex_color):
    raw = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return [c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in raw]


def shader_of(material):
    return next(n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED")


def aim(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


def panel(name, location, target, size, power, color, body_only=True):
    data = bpy.data.lights.new(name, "AREA")
    data.shape = "RECTANGLE"
    data.size, data.size_y = size
    data.energy, data.color = power, color
    obj = bpy.data.objects.new(name, data)
    obj.location = location
    bpy.context.scene.collection.objects.link(obj)
    aim(obj, target)
    if body_only:
        # Свет только для машины: на глянцевом полу он давал бы белое пятно
        obj.light_linking.receiver_collection = bpy.data.collections["Car"]


def studio():
    scene = bpy.context.scene
    car = bpy.data.collections.new("Car")
    scene.collection.children.link(car)
    for obj in scene.objects:
        car.objects.link(obj)
    world = bpy.data.worlds.new("Dark")
    if world.node_tree is None:
        world.use_nodes = True
    background = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    background.inputs[0].default_value = (*linear("#0A0A0C"), 1)
    background.inputs[1].default_value = 2.2
    scene.world = world
    mesh = bpy.data.meshes.new("Floor")
    mesh.from_pydata([(-40, -40, 0), (40, -40, 0), (40, 40, 0), (-40, 40, 0)], [], [(0, 1, 2, 3)])
    floor = bpy.data.objects.new("StudioFloor", mesh)
    scene.collection.objects.link(floor)
    material = bpy.data.materials.new("Floor")
    if material.node_tree is None:
        material.use_nodes = True
    shader = shader_of(material)
    shader.inputs["Base Color"].default_value = (.012, .012, .014, 1)
    shader.inputs["Roughness"].default_value = .22
    mesh.materials.append(material)
    # Верхние полосы рисуют блики вдоль кузова, контровой отделяет силуэт от фона
    panel("TopLeft", (-1.9, .2, 3.6), (-.3, .2, .3), (.55, 6.5), 170, (1, .97, .93), False)
    panel("TopRight", (2.2, .0, 3.4), (.2, 0, .3), (.4, 6.0), 110, (.80, .90, 1))
    panel("SideLeft", (-6.5, 1.5, 1.5), (0, .3, .4), (5.0, .9), 170, (1, .95, .90))
    panel("Front", (-1.5, 8.5, 2.2), (0, 2, .3), (3.0, .8), 130, (1, .97, .94))
    panel("Back", (1.5, -7.5, 2.4), (0, -1.5, .6), (4.5, .7), 260, (.72, .86, 1))


def paint(livery):
    accent, glow = TINTS[livery]
    material = bpy.data.materials["Livery_Primary"]
    shader = shader_of(material)
    node = shader.inputs["Base Color"].links[0].from_node
    while node.type != "TEX_IMAGE":
        node = next(s for s in node.inputs if s.links).links[0].from_node
    node.image = bpy.data.images.load(str(TEXTURES / f"livery_{livery}.png"), check_existing=True)
    # Множитель свечения импортёр хранит в узле смешивания
    source = shader.inputs["Emission Color"].links[0].from_node
    if source.type in ("MIX", "MIX_RGB"):
        for socket in source.inputs:
            if socket.type == "RGBA" and not socket.links:
                socket.default_value = (*linear(glow), 1)
    shader = shader_of(bpy.data.materials["Accent"])
    shader.inputs["Base Color"].default_value = (*linear(accent), 1)
    shader.inputs["Emission Color"].default_value = (*linear(accent), 1)


def setup(samples):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    preferences = bpy.context.preferences.addons["cycles"].preferences
    try:
        preferences.compute_device_type = "OPTIX"
        preferences.get_devices()
        for device in preferences.devices:
            device.use = device.type == "OPTIX"
        scene.cycles.device = "GPU"
    except TypeError:
        scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = .02
    scene.cycles.use_denoising = True
    scene.cycles.denoising_use_gpu = True
    scene.cycles.max_bounces = 6
    scene.render.use_persistent_data = True
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = .55


def render_shadow(folder):
    """Контактная тень: вид на пол сверху, 0 вдали и 1 под днищем.

    Машина скрыта от камеры, но продолжает затенять пол.
    """
    size = 512
    scene = bpy.context.scene
    for obj in bpy.data.collections["Car"].objects:
        obj.visible_camera = False
    material = bpy.data.materials.new("Occlusion")
    if material.node_tree is None:
        material.use_nodes = True
    tree = material.node_tree
    tree.nodes.clear()
    occlusion = tree.nodes.new("ShaderNodeAmbientOcclusion")
    occlusion.inputs["Distance"].default_value = 1.4
    occlusion.samples = 32
    emission = tree.nodes.new("ShaderNodeEmission")
    output = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(occlusion.outputs["AO"], emission.inputs["Color"])
    tree.links.new(emission.outputs[0], output.inputs["Surface"])
    bpy.data.objects["StudioFloor"].data.materials[0] = material
    camera = scene.camera
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = SHADOW_SIZE
    camera.location, camera.rotation_euler = (0, 0, 10), (0, 0, 0)
    scene.render.use_persistent_data = False
    scene.cycles.samples = 64
    scene.view_settings.look = "None"
    scene.view_settings.view_transform = "Raw"
    scene.view_settings.exposure = 0
    scene.render.resolution_x = scene.render.resolution_y = size
    scene.render.resolution_percentage = 100
    path = str(folder / "shadow.png")
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    image = bpy.data.images.load(path)
    image.colorspace_settings.name = "Non-Color"
    data = np.empty(size * size * 4, np.float32)
    image.pixels.foreach_get(data)
    value = np.clip(1 - data.reshape(size, size, 4)[..., 0], 0, 1)
    print("Тень: минимум %.3f, максимум %.3f" % (value.min(), value.max()))
    # У края картинки тень обязана сойти на нет, иначе виден квадрат
    axis = np.abs(np.linspace(-1, 1, size))
    fade = np.clip((1 - np.maximum(axis[None], axis[:, None])) / .15, 0, 1)
    out = np.ones((size, size, 4), np.float32)
    out[..., :3] = (value * fade)[..., None]
    result = bpy.data.images.new("shadow_out", size, size)
    result.colorspace_settings.name = "Non-Color"
    result.pixels.foreach_set(out.ravel())
    result.filepath_raw = path
    result.file_format = "PNG"
    result.save()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument("--only", nargs="*")
    parser.add_argument("--draft", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    folder = Path(args.out).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(MODEL))
    studio()
    setup(32 if args.draft else 128)
    scene = bpy.context.scene
    camera = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
    scene.collection.objects.link(camera)
    scene.camera = camera
    for name in args.only or [*VIEWS, "shadow"]:
        if name == "shadow":
            continue
        width, height, location, target, lens, livery = VIEWS[name]
        paint(livery)
        camera.location, camera.data.lens = location, lens
        aim(camera, target)
        scene.render.resolution_x, scene.render.resolution_y = width, height
        scene.render.resolution_percentage = 50 if args.draft else 100
        scene.render.filepath = str(folder / f"{name}.png")
        bpy.ops.render.render(write_still=True)
        print("Готово:", name, flush=True)
    if not args.only or "shadow" in args.only:
        render_shadow(folder)
        print("Готово: shadow", flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
