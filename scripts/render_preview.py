"""Превью готового GLB в студии: Cycles, три источника света, семь ракурсов.

Рендерится именно экспортированный файл, поэтому ошибки экспорта тоже видны.
Запуск из корня проекта:
    blender -b --factory-startup -P scripts/render_preview.py
    blender -b --factory-startup -P scripts/render_preview.py -- --draft --out папка --only side_profile
"""
import argparse
import math
import sys
import traceback
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parent.parent
MODEL = ROOT / "assets" / "models" / "concept.glb"

# имя: (камера, цель, фокусное расстояние)
VIEWS = {
    "front_three_quarter": ((-5.0, 7.9, 1.70), (0.0, .66, .36), 58),
    "side_profile": ((-11.5, .38, .95), (0, .38, .46), 66),
    "rear_three_quarter": ((-4.7, -6.3, 1.9), (0, .15, .38), 58),
    "top_down": ((0, .38, 11.5), (0, .38, 0), 66),
    "rear_wing_detail": ((-1.75, -4.25, 1.45), (0, -2.0, .62), 62),
    "front_wing_detail": ((-1.80, 5.45, 1.00), (-.05, 2.75, .20), 50),
    "wheel_detail": ((-2.75, 3.15, .62), (-.82, 2.16, .34), 62),
}

# Дополнительные ракурсы: рендерятся только по --only
EXTRA_VIEWS = {
    "cockpit_detail": ((-1.5, 2.6, 2.05), (0, .62, .62), 60),
    "sidepod_detail": ((-3.3, 2.5, 1.35), (-.35, .15, .42), 58),
}


def look_at(obj, target, roll_top=False):
    direction = Vector(target) - obj.location
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    if roll_top:
        obj.rotation_euler = (0, 0, math.radians(90))


def area(name, location, target, size, power, color):
    data = bpy.data.lights.new(name, "AREA")
    data.shape = "RECTANGLE"
    data.size, data.size_y = size
    data.energy = power
    data.color = color
    obj = bpy.data.objects.new(name, data)
    obj.location = location
    bpy.context.scene.collection.objects.link(obj)
    look_at(obj, target)
    return obj


def studio():
    scene = bpy.context.scene
    world = bpy.data.worlds.new("Studio")
    scene.world = world
    if world.node_tree is None:
        world.use_nodes = True
    background = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    background.inputs[0].default_value = (.30, .32, .36, 1)
    background.inputs[1].default_value = .55
    # Циклорама: круглый пол плавно переходит в стену, линии горизонта нет
    profile = [(0, 0), (14, 0)] + [(14 + 5 * math.sin(a), 5 - 5 * math.cos(a)) for a in
                                   [math.pi / 2 * i / 12 for i in range(1, 13)]] + [(19, 9)]
    verts = [(r * math.cos(t), r * math.sin(t), z) for r, z in profile
             for t in [2 * math.pi * i / 96 for i in range(96)]]
    faces = [(k * 96 + i, k * 96 + (i + 1) % 96, (k + 1) * 96 + (i + 1) % 96, (k + 1) * 96 + i)
             for k in range(len(profile) - 1) for i in range(96)]
    mesh = bpy.data.meshes.new("Cyclorama")
    mesh.from_pydata(verts, [], faces)
    mesh.shade_smooth()
    floor = bpy.data.objects.new("Cyclorama", mesh)
    bpy.context.scene.collection.objects.link(floor)
    material = bpy.data.materials.new("StudioFloor")
    if material.node_tree is None:
        material.use_nodes = True
    shader = next(n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Base Color"].default_value = (.16, .165, .18, 1)
    shader.inputs["Roughness"].default_value = .32
    floor.data.materials.append(material)
    area("Key", (-4.5, 3.5, 5.0), (0, .3, .3), (6.5, 2.2), 900, (1, .96, .91))
    area("Fill", (6.0, 2.0, 3.0), (0, .3, .4), (5.0, 3.0), 320, (.82, .90, 1))
    area("Rim", (0.5, -6.5, 4.0), (0, -.4, .5), (6.0, 1.4), 750, (1, .98, .95))


def render(args):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(MODEL))
    studio()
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
    scene.cycles.samples = 40 if args.draft else 128
    scene.cycles.use_denoising = True
    scene.cycles.denoising_use_gpu = True
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = .02
    scene.cycles.max_bounces = 6
    scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
    scene.render.resolution_percentage = 60 if args.draft else 100
    scene.render.use_persistent_data = True
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = .35
    camera = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
    scene.collection.objects.link(camera)
    scene.camera = camera
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    if args.livery:
        material = bpy.data.materials["Livery_Primary"]
        shader = next(n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        texture = shader.inputs["Base Color"].links[0].from_node
        while texture.type != "TEX_IMAGE":
            texture = next(s for s in texture.inputs if s.links).links[0].from_node
        path = ROOT / "assets" / "textures" / f"livery_{args.livery}.png"
        texture.image = bpy.data.images.load(str(path))
    views = {**VIEWS, **EXTRA_VIEWS}
    for name in args.only or VIEWS:
        location, target, lens = views[name]
        camera.location = location
        camera.data.lens = lens
        look_at(camera, target, name == "top_down")
        scene.render.filepath = str(out / f"{name}{args.suffix}.png")
        bpy.ops.render.render(write_still=True)
        print("Готово:", scene.render.filepath)


if __name__ == "__main__":
    try:
        parser = argparse.ArgumentParser()
        parser.add_argument("--draft", action="store_true")
        parser.add_argument("--out", default=str(ROOT / "renders"))
        parser.add_argument("--only", nargs="*")
        parser.add_argument("--livery", choices=("orange", "gold", "ice"))
        parser.add_argument("--suffix", default="")
        render(parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []))
    except Exception:
        traceback.print_exc()
        sys.exit(1)
