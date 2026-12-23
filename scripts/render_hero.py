# -*- coding: utf-8 -*-
"""Рендер ролика первого экрана: болид на мокрой ночной трассе.

Все кадры:         blender -b -P scripts/render_hero.py -- --frames <папка>
Один кадр:         blender -b -P scripts/render_hero.py -- --frames <папка> --only 40
Вертикальный кадр: blender -b -P scripts/render_hero.py -- --frames <папка 2> --vertical
Сборка роликов:    bash scripts/encode_video.sh <папка> <папка 2>

Машина стоит на месте, а трасса едет ей навстречу. Окружение повторяется каждые
PERIOD метров, поэтому последний кадр переходит в первый без стыка.
Готовые кадры пропускаются, прерванный рендер можно запустить снова.
"""

import argparse
import math
import random
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parent.parent
CAR = ROOT / "assets" / "models" / "concept.glb"

WIDTH, HEIGHT = 1920, 1080
VERTICAL = 1080, 1920       # отдельный кадр для телефона, машина целиком
FPS = 24
FRAMES = 144                 # 6 секунд
PERIOD = 40.0                # путь за цикл, м
COPIES = range(-2, 4)        # сколько повторов окружения построить
RAIN_FALLS = 8               # сколько своих высот слой дождя пролетает за цикл

ORANGE = (1.0, 0.13, 0.02)
ICE = (0.16, 0.55, 1.0)
WHITE = (0.75, 0.88, 1.0)


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--frames", required=True, help="папка для кадров PNG")
    parser.add_argument("--only", type=int, help="отрендерить один кадр")
    parser.add_argument("--samples", type=int, help="по умолчанию 96, для вертикального кадра 40")
    parser.add_argument("--scale", type=int, default=100, help="размер кадра в процентах")
    parser.add_argument("--vertical", action="store_true", help="кадр 9:16 для телефона")
    return parser.parse_args(argv)


# ---------------------------------------------------------------------------
# Материалы
# ---------------------------------------------------------------------------

def new_material(name):
    material = bpy.data.materials.new(name)
    if material.node_tree is None:
        material.use_nodes = True
    return material


def principled(material):
    return next(n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED")


def plain(name, color, roughness, metallic=0.0):
    material = new_material(name)
    shader = principled(material)
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Metallic"].default_value = metallic
    return material


def emissive(name, color, strength):
    material = plain(name, (0, 0, 0), 1.0)
    shader = principled(material)
    shader.inputs["Emission Color"].default_value = (*color, 1)
    shader.inputs["Emission Strength"].default_value = strength
    return material


def wet_asphalt():
    """Мокрый асфальт с лужами. Шум свёрнут в кольцо, чтобы повторяться по Y."""
    material = plain("WetAsphalt", (0.010, 0.011, 0.013), 0.2)
    tree = material.node_tree
    nodes, links = tree.nodes, tree.links
    shader = principled(material)

    coords = nodes.new("ShaderNodeTexCoord")
    split = nodes.new("ShaderNodeSeparateXYZ")
    links.new(coords.outputs["Object"], split.inputs[0])

    def math_node(operation, a, b=None):
        node = nodes.new("ShaderNodeMath")
        node.operation = operation
        for socket, value in zip(node.inputs, (a, b)):
            if value is None:
                continue
            if isinstance(value, (int, float)):
                socket.default_value = value
            else:
                links.new(value, socket)
        return node.outputs[0]

    angle = math_node("MULTIPLY", split.outputs["Y"], 2 * math.pi / PERIOD)
    radius = PERIOD / (2 * math.pi)
    ring = nodes.new("ShaderNodeCombineXYZ")
    links.new(split.outputs["X"], ring.inputs[0])
    links.new(math_node("MULTIPLY", math_node("COSINE", angle), radius), ring.inputs[1])
    links.new(math_node("MULTIPLY", math_node("SINE", angle), radius), ring.inputs[2])

    def noise(scale, detail):
        node = nodes.new("ShaderNodeTexNoise")
        node.inputs["Scale"].default_value = scale
        node.inputs["Detail"].default_value = detail
        links.new(ring.outputs[0], node.inputs["Vector"])
        return node.outputs[0]

    puddles = nodes.new("ShaderNodeMapRange")
    links.new(noise(0.55, 3), puddles.inputs["Value"])
    puddles.inputs["From Min"].default_value = 0.42
    puddles.inputs["From Max"].default_value = 0.60
    puddles.inputs["To Min"].default_value = 0.04
    puddles.inputs["To Max"].default_value = 0.30
    links.new(puddles.outputs[0], shader.inputs["Roughness"])

    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Distance"].default_value = 0.012
    links.new(noise(26, 4), bump.inputs["Height"])
    # Лужи гладкие, шероховатость проявляется только на сухих участках
    links.new(math_node("MULTIPLY", puddles.outputs[0], 1.1), bump.inputs["Strength"])
    links.new(bump.outputs[0], shader.inputs["Normal"])
    return material


# ---------------------------------------------------------------------------
# Геометрия
# ---------------------------------------------------------------------------

def add_box(bm, center, size):
    result = bmesh.ops.create_cube(bm, size=1)
    for vert in result["verts"]:
        vert.co = Vector(center) + Vector(c * s for c, s in zip(vert.co, size))


def mesh_object(name, bm, material, parent=None):
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(material)
    obj = bpy.data.objects.new(name, mesh)
    obj.parent = parent
    bpy.context.scene.collection.objects.link(obj)
    return obj


def build_street(track, vertical):
    """Окружение одного периода, повторённое вдоль трассы."""
    rng = random.Random(28)
    boxes = {key: [] for key in ("wall", "orange", "ice", "white", "arch", "paint", "metal")}

    for side in (-1, 1):
        # Слева едет камера, поэтому ограждение и фасады там дальше
        near = 4.8 if side < 0 else 0.0
        x = side * (6.2 + near)
        boxes["wall"].append(((x, PERIOD / 2, 0.45), (0.25, PERIOD, 0.9)))
        for i in range(8):
            y = 5.0 * i
            boxes["orange" if i % 4 == 0 else "ice"].append(
                ((x - side * 0.14, y + 1.6, 0.82), (0.03, 3.0, 0.035)))
        # Фасады и вертикальные неоновые трубки за ограждением
        y = 0.0
        while y < PERIOD - 0.5:
            width = min(rng.uniform(4.0, 7.5), PERIOD - y)
            height = rng.uniform(7, 15)
            front = side * (rng.uniform(10.0, 12.5) + near)
            boxes["wall"].append(((front + side * 2, y + width / 2, height / 2),
                                  (4, width - 0.4, height)))
            color = rng.choice(("ice", "ice", "orange", "white"))
            boxes[color].append(((front - side * 0.08, y + rng.uniform(0.8, width - 0.8),
                                  rng.uniform(2.4, 4.6)), (0.06, 0.09, rng.uniform(1.6, 3.6))))
            for _ in range(5):
                boxes[rng.choice(("white", "ice", "orange"))].append(
                    ((front - side * 0.05, y + rng.uniform(0.6, width - 0.6),
                      rng.uniform(1.6, height - 1)), (0.04, rng.uniform(0.2, 0.7), 0.12)))
            y += width
        boxes["paint"].append(((side * 4.6, PERIOD / 2, 0.003), (0.14, PERIOD, 0.004)))

    # Световые арки над трассой
    for i in range(4):
        y = 10.0 * i + 3.0
        boxes["arch"].append(((0, y, 5.2), (7.0, 0.10, 0.06)))
        boxes["metal"].append(((-2.4, y, 5.34), (17.6, 0.22, 0.20)))
        for x in (-11.2, 6.4):
            boxes["metal"].append(((x, y, 2.6), (0.16, 0.16, 5.4)))

    materials = {
        "wall": plain("Wall", (0.018, 0.020, 0.024), 0.55),
        "metal": plain("Metal", (0.03, 0.032, 0.036), 0.4, 0.6),
        "paint": plain("Paint", (0.35, 0.36, 0.38), 0.35),
        "orange": emissive("NeonOrange", ORANGE, 26),
        "ice": emissive("NeonIce", ICE, 18),
        "white": emissive("LampWhite", WHITE, 22),
    }
    materials["arch"] = materials["white"]
    for key, items in boxes.items():
        bm = bmesh.new()
        for copy in COPIES:
            for center, size in items:
                add_box(bm, (center[0], center[1] + copy * PERIOD, center[2]), size)
        street = mesh_object(f"Street_{key}", bm, materials[key], track)
        if vertical and key in ("arch", "metal"):
            # В высоком кадре арки проходят за заголовком: оставлены только их отражения
            street.visible_camera = False

    bm = bmesh.new()
    y0, y1 = COPIES[0] * PERIOD, (COPIES[-1] + 1) * PERIOD
    bm.faces.new([bm.verts.new(p) for p in
                  ((-40, y0, 0), (40, y0, 0), (40, y1, 0), (-40, y1, 0))])
    mesh_object("Asphalt", bm, wet_asphalt(), track)


def build_rain():
    """Капли дождя: тонкие полоски, повторяющиеся по высоте."""
    rng = random.Random(7)
    height = 5.0
    bm = bmesh.new()
    for _ in range(620):
        x, y, z = rng.uniform(-5.5, 5.5), rng.uniform(-9, 6), rng.uniform(0, height)
        length = rng.uniform(0.04, 0.09)
        # Запаса по высоте хватает на весь цикл
        for copy in range(-1, RAIN_FALLS + 2):
            add_box(bm, (x, y, z + copy * height), (0.0022, 0.0022, length))
    rain = mesh_object("Rain", bm, emissive("RainDrops", (0.55, 0.72, 1.0), 0.35))
    return rain, height


# ---------------------------------------------------------------------------
# Свет, камера, анимация
# ---------------------------------------------------------------------------

def area_light(name, location, target, size, color, power, glossy=True):
    data = bpy.data.lights.new(name, "AREA")
    data.shape = "RECTANGLE"
    data.size, data.size_y = size
    data.color = color
    data.energy = power
    obj = bpy.data.objects.new(name, data)
    obj.location = location
    obj.rotation_euler = (Vector(target) - Vector(location)).to_track_quat("-Z", "Y").to_euler()
    obj.visible_camera = False
    obj.visible_glossy = glossy
    bpy.context.scene.collection.objects.link(obj)


def animate(track, rain, rain_height):
    """Линейное движение от кадра 1 до кадра FRAMES + 1, который равен первому."""
    bpy.context.view_layer.update()
    start, end = 1, FRAMES + 1

    def key(obj, path, index, values):
        for frame, value in zip((start, end), values):
            getattr(obj, path)[index] = value
            obj.keyframe_insert(path, index=index, frame=frame)
        # Иначе Blender сгладит ключи и машина будет тормозить на стыке цикла
        for layer in obj.animation_data.action.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    for curve in bag.fcurves:
                        # Движение продолжается за края: размытие первого кадра как у остальных
                        curve.extrapolation = "LINEAR"
                        for point in curve.keyframe_points:
                            point.interpolation = "LINEAR"

    key(track, "location", 1, (0.0, -PERIOD))
    key(rain, "location", 2, (0.0, -rain_height * RAIN_FALLS))
    for name, radius in (("Wheel_FL", 0.33), ("Wheel_FR", 0.33),
                         ("Wheel_RL", 0.36), ("Wheel_RR", 0.36)):
        wheel = bpy.data.objects[name]
        wheel.rotation_mode = "XYZ"
        # Тормоза остаются на месте, вращаются только шина, обод и ступица
        for part in list(wheel.children):
            if part.name.startswith(("Disc_", "BrakeDuct_")):
                matrix = part.matrix_world.copy()
                part.parent = None
                part.matrix_world = matrix
        # Целое число оборотов за цикл: последний кадр совпадает с первым
        key(wheel, "rotation_euler", 0, (0.0, -2 * math.pi * round(PERIOD / (2 * math.pi * radius))))


def build_camera(vertical):
    scene = bpy.context.scene
    data = bpy.data.cameras.new("HeroCamera")
    data.lens = 42
    if vertical:
        # Машина занимает почти всю ширину и стоит в нижней трети, над ней место заголовку.
        # Сдвиг объектива вместо наклона камеры: здания остаются вертикальными
        data.sensor_fit = "HORIZONTAL"
        data.lens = 51
        data.shift_y = 0.30
    camera = bpy.data.objects.new("HeroCamera", data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    data.dof.use_dof = True
    data.dof.aperture_fstop = 5.6

    # Камера плавно качается туда и обратно и к концу цикла возвращается
    # Ключи с запасом по краям сохраняют плавность на стыке цикла
    for frame in range(-7, FRAMES + 10, 4):
        phase = 2 * math.pi * (frame - 1) / FRAMES
        azimuth = math.radians(47 + 7 * math.cos(phase))
        distance = 9.0 - 0.45 * math.sin(phase)
        position = Vector((-distance * math.sin(azimuth), 0.4 + distance * math.cos(azimuth),
                           0.62 + 0.10 * math.sin(phase)))
        # На широком кадре прицел сдвинут влево от машины, чтобы оставить место заголовку
        forward = (Vector((0, 0.1, 0.62)) - position).normalized()
        right = forward.cross(Vector((0, 0, 1))).normalized()
        target = Vector((0, 0.1, 0.62)) - right * 0.42 if vertical else Vector((0, 0.1, 0.95)) - right * 1.25
        camera.location = position
        camera.rotation_mode = "QUATERNION"
        camera.rotation_quaternion = (target - position).to_track_quat("-Z", "Y")
        data.dof.focus_distance = (Vector((-0.6, 1.3, 0.4)) - position).length
        camera.keyframe_insert("location", frame=frame)
        camera.keyframe_insert("rotation_quaternion", frame=frame)
        data.dof.keyframe_insert("focus_distance", frame=frame)


def setup_glow(scene):
    """Мягкое свечение ярких ламп в композиторе."""
    tree = bpy.data.node_groups.new("HeroGlow", "CompositorNodeTree")
    tree.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    layers = tree.nodes.new("CompositorNodeRLayers")
    glare = tree.nodes.new("CompositorNodeGlare")
    output = tree.nodes.new("NodeGroupOutput")
    glare.inputs["Type"].default_value = "Bloom"
    glare.inputs["Threshold"].default_value = 1.2
    glare.inputs["Strength"].default_value = 0.35
    glare.inputs["Size"].default_value = 0.6
    tree.links.new(layers.outputs["Image"], glare.inputs["Image"])
    tree.links.new(glare.outputs["Image"], output.inputs[0])
    scene.compositing_node_group = tree


def setup_render(scene, args):
    scene.render.engine = "CYCLES"
    preferences = bpy.context.preferences.addons["cycles"].preferences
    for backend in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
        try:
            preferences.compute_device_type = backend
        except TypeError:
            continue
        preferences.refresh_devices()
        devices = [d for d in preferences.devices if d.type == backend]
        if devices:
            for device in preferences.devices:
                device.use = device.type == backend
            scene.cycles.device = "GPU"
            print(f"Рендер на GPU: {backend}, {devices[0].name}")
            break
    cycles = scene.cycles
    # В вертикальном кадре машина мельче, поэтому хватает меньшего числа проходов
    cycles.samples = args.samples or (40 if args.vertical else 96)
    cycles.use_adaptive_sampling = True
    cycles.adaptive_threshold = 0.05 if args.vertical else 0.03
    cycles.use_denoising = True
    cycles.denoising_use_gpu = True
    cycles.denoising_prefilter = "ACCURATE"
    cycles.max_bounces = 5
    cycles.diffuse_bounces = 2
    cycles.glossy_bounces = 3
    cycles.sample_clamp_indirect = 4
    cycles.caustics_reflective = False
    cycles.caustics_refractive = False

    render = scene.render
    render.resolution_x, render.resolution_y = VERTICAL if args.vertical else (WIDTH, HEIGHT)
    render.resolution_percentage = args.scale
    render.fps = FPS
    render.use_motion_blur = True
    render.motion_blur_shutter = 0.45
    render.use_persistent_data = True
    scene.frame_start, scene.frame_end = 1, FRAMES
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = 0.35


def build_scene(args):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.preferences.addon_enable(module="cycles")
    scene = bpy.context.scene
    bpy.ops.import_scene.gltf(filepath=str(CAR))

    world = bpy.data.worlds.new("Night")
    if world.node_tree is None:
        world.use_nodes = True
    background = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    background.inputs["Color"].default_value = (0.010, 0.016, 0.030, 1)
    background.inputs["Strength"].default_value = 0.6
    scene.world = world

    track = bpy.data.objects.new("Track", None)
    scene.collection.objects.link(track)
    build_street(track, args.vertical)
    rain, rain_height = build_rain()
    animate(track, rain, rain_height)

    # Постоянный свет: холодный контур сзади, мягкое заполнение, тёплый отблеск
    area_light("RimIce", (3.6, -4.2, 2.8), (0, -0.6, 0.6), (3.0, 0.8), (0.45, 0.75, 1.0), 150)
    area_light("KeySoft", (-3.4, 1.0, 3.4), (0, 0.4, 0.5), (3.5, 1.2), (0.85, 0.92, 1.0), 110, glossy=False)
    area_light("KickWarm", (-1.5, 6.0, 0.9), (0, 2.0, 0.3), (1.6, 0.5), (1.0, 0.42, 0.16), 30)

    build_camera(args.vertical)
    setup_render(scene, args)
    setup_glow(scene)
    return scene


def render_frames(scene, folder, only):
    folder.mkdir(parents=True, exist_ok=True)
    scene.render.image_settings.file_format = "PNG"
    numbers = [only] if only else range(1, FRAMES + 1)
    for frame in numbers:
        path = folder / f"{frame:04d}.png"
        if path.exists() and not only:
            continue
        # Кадр пишется под временным именем: прерванная запись не станет готовым кадром
        partial = folder / f"part_{frame:04d}.png"
        scene.frame_set(frame)
        scene.render.filepath = str(partial)
        bpy.ops.render.render(write_still=True)
        partial.replace(path)
        print(f"Кадр {frame} из {FRAMES} готов", flush=True)


def main():
    args = parse_args()
    folder = Path(args.frames).resolve()
    render_frames(build_scene(args), folder, args.only)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        traceback.print_exc()
        # Иначе фоновый Blender завершится с кодом 0
        sys.exit(1)
