"""Ливрея: общая UV-развёртка кузова, запекание координат и рисунок в трёх палитрах.

Рисунок задан в координатах машины, а не в UV. Поэтому полосы непрерывно идут через швы
и через соседние детали: Cycles запекает мировую позицию и нормаль каждого текселя,
а цвет вычисляется по ним.
"""
import math
import shutil

import bpy
import numpy as np

from .common import join, pchip
from .materials import principled, save_image, srgb
from .monocoque import POD, POD_Y

SIZE = 4096
PALETTES = {
    # основа, узор на основе, полоса, вторая полоса, линия кромки, знак
    "orange": ("#0E0E10", "#17171B", "#FF5A1F", "#C93A08", "#FFB27A", "#F2F3F5"),
    "gold": ("#14110C", "#1F1A12", "#D9A441", "#A87420", "#FFE2A0", "#F7F1E3"),
    "ice": ("#E9EEF2", "#DCE4EA", "#2FA8E0", "#0F6FA8", "#7FD6FF", "#10202C"),
}


def rgb(hex_color):
    return np.array([int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)], np.float32)


def unwrap(objects):
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        if not obj.data.uv_layers:
            obj.data.uv_layers.new(name="UVMap")
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=.02,
                             margin_method="SCALED", area_weight=0.0, correct_aspect=True,
                             scale_to_bounds=False)
    bpy.ops.object.mode_set(mode="OBJECT")


def merged_copy(objects):
    """Одна временная копия кузова: запекается за один проход вместо сорока."""
    bpy.context.view_layer.update()
    copies = []
    for obj in objects:
        mesh = obj.data.copy()
        mesh.transform(obj.matrix_world)
        copy = bpy.data.objects.new("BakeCopy", mesh)
        bpy.context.scene.collection.objects.link(copy)
        copies.append(copy)
    return join(copies, "BakeCopy")


def bake_geometry(obj, output, offset):
    """Запекает Position или Normal в float-картинку. offset отличает пустые тексели."""
    image = bpy.data.images.new(f"bake_{output}", SIZE, SIZE, alpha=False, float_buffer=True)
    image.colorspace_settings.name = "Non-Color"
    image.generated_color = (0, 0, 0, 1)
    material = bpy.data.materials.new("Bake")
    if material.node_tree is None:
        material.use_nodes = True
    tree = material.node_tree
    tree.nodes.clear()
    geometry = tree.nodes.new("ShaderNodeNewGeometry")
    add = tree.nodes.new("ShaderNodeVectorMath")
    add.inputs[1].default_value = (offset,) * 3
    emission = tree.nodes.new("ShaderNodeEmission")
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    target = tree.nodes.new("ShaderNodeTexImage")
    target.image = image
    tree.nodes.active = target
    tree.links.new(geometry.outputs[output], add.inputs[0])
    tree.links.new(add.outputs[0], emission.inputs["Color"])
    tree.links.new(emission.outputs[0], out.inputs["Surface"])
    obj.data.materials.clear()
    obj.data.materials.append(material)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 1
    scene.cycles.use_denoising = False
    scene.render.bake.margin = 10
    scene.render.bake.margin_type = "EXTEND"
    scene.render.bake.use_clear = True
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.bake(type="EMIT")
    data = np.empty(SIZE * SIZE * 4, np.float32)
    image.pixels.foreach_get(data)
    data = data.reshape(SIZE, SIZE, 4)[..., :3]
    bpy.data.materials.remove(material)
    bpy.data.images.remove(image)
    covered = data.min(axis=-1) > .5
    return data - offset, covered


def step(value, soft):
    """Сглаженная ступенька: 0 при value < 0, 1 при value > 0."""
    return np.clip(value / soft + .5, 0, 1)


def band(value, half, soft):
    return step(half - np.abs(value), soft)


# Основная полоса, левый борт: нижняя и верхняя границы по высоте
LEFT = np.array([  # y, низ, верх
    (3.05, .180, .262), (2.50, .235, .345), (1.95, .300, .440), (1.30, .315, .500),
    (.80, .300, .520), (.20, .285, .500), (-.35, .300, .560), (-.90, .400, .690),
    (-1.50, .560, .860), (-1.95, .600, .900), (-2.45, .760, 1.05)])
# Правый борт: полоса уже и выше, рисунок намеренно несимметричен
RIGHT = np.array([
    (3.05, .180, .262), (2.90, .195, .284), (2.55, .315, .342), (1.95, .420, .455), (1.30, .470, .520),
    (.80, .480, .540), (.20, .450, .520), (-.35, .470, .570), (-.90, .560, .690),
    (-1.50, .660, .830), (-1.95, .690, .840), (-2.45, .860, 1.00)])


def paint(position, normal):
    """Возвращает маски слоёв для массива точек."""
    x, y, z = position.T
    nx, ny, nz = normal.T
    soft = .0014
    left = x < 0
    ax = np.abs(x)
    order = np.argsort(LEFT[:, 0])

    def edge(table, column):
        return np.interp(y, table[order, 0], table[order, column])

    low = np.where(left, edge(LEFT, 1), edge(RIGHT, 1))
    high = np.where(left, edge(LEFT, 2), edge(RIGHT, 2))
    stripe = np.minimum(step(z - low, soft), step(high - z, soft))
    # Второй тон: тонкая полоса под основной, с просветом
    under = band(z - (low - .022), .0065, soft)
    # Верх носа: стрела, сходящаяся к кончику и смещённая влево
    top = nz > .55
    spine = -.018
    arrow = band(x - spine, np.clip(.012 + (3.02 - y) * .030, .010, .060), soft)
    arrow *= step(y - 1.28 - np.abs(x - spine) * 1.2, soft) * top
    stripe = np.where(top & (y > 1.15) & (ax < .24), 0, stripe)
    stripe = np.maximum(stripe, arrow)
    # Косые насечки на верхней плоскости понтонов
    pod_top = top & (ax > .30) & (y < .80) & (y > -1.0)
    # Целые полосы: каждая следующая тоньше предыдущей, обрывков у жабр нет
    along = (y + ax * .9) / .115
    number, slash = np.floor(along), along % 1
    wide = np.clip((number - 7) * .10, 0, .46)
    hatch = np.minimum(step(slash - .10, .02), step(.10 + wide - slash, .02))
    hatch = hatch * (number >= 8) * left * pod_top
    hatch = hatch * (ax < pchip(POD_Y, POD[:, 2, 0], np.clip(y, -1.34, .79)) - .035)
    # Кромки понтонов: линия идёт по плечу и вокруг воздухозаборника
    pod = (ax > .28) & (y < .84) & (y > -1.20) & (z > .06)
    shoulder = pchip(POD_Y, POD[:, 3, 1], np.clip(y, -1.34, .79)) + .012
    line = band(z - shoulder, .0035, soft) * pod * (np.abs(nx) > .35) * (y < .765)
    lip_y = .80 + (z - .50) * .42 - .034
    line = np.maximum(line, band(y - lip_y, .0035, soft) * (ax > .36) * (z > .36) * (z < .64)
                      * (np.abs(ny) < .8))
    # Шеврон на кожухе: знак APEX/GARAGE, вершина вверх, внутри второй уголок
    cy, cz = -.93, .565
    dy, dz = y - cy, z - cz
    slope = np.abs(dy) * 1.15
    outer = np.minimum(band(dz + slope - .060, .0135, soft), step(.085 - np.abs(dy), soft))
    inner = np.minimum(band(dz + slope - .012, .0090, soft), step(.048 - np.abs(dy), soft))
    chevron = np.maximum(outer, inner) * (ax < .24) * (np.abs(nx) > .3)
    # Треугольный узор тон в тон
    a = y * 14 + z * 8
    b = y * 14 - z * 8
    c = z * 16 + ax * 9
    cell = (np.floor(a) + np.floor(b) + np.floor(c)) % 3 == 0
    pattern = cell * np.clip((1.1 - y) / 1.6, 0, 1)
    # Тень второй полосой в нижней трети основной
    tone = stripe * step(low + (high - low) * .26 - z, soft) * ~top
    return dict(pattern=pattern, stripe=stripe, tone=tone, under=under * ~top, hatch=hatch,
                chevron=chevron, line=line)


def compose(layers, palette):
    base, weave, main, second, glow, sign = (rgb(c) for c in palette)

    def over(color, layer, mask):
        return color + (layer - color) * mask[:, None].astype(np.float32)

    color = np.repeat(base[None], len(layers["line"]), axis=0)
    color = over(color, weave, layers["pattern"])
    color = over(color, main, layers["stripe"])
    color = over(color, second, layers["tone"])
    color = over(color, main, layers["under"])
    color = over(color, main, layers["hatch"])
    color = over(color, sign, layers["chevron"])
    return over(color, glow, layers["line"])


def build(objects, textures):
    unwrap(objects)
    hidden = [obj for obj in bpy.context.scene.objects if not obj.hide_render]
    copy = merged_copy(objects)
    for obj in hidden:
        obj.hide_render = True
    position, covered = bake_geometry(copy, "Position", 10.0)
    normal, _ = bake_geometry(copy, "Normal", 3.0)
    for obj in hidden:
        obj.hide_render = False
    mesh = copy.data
    bpy.data.objects.remove(copy)
    bpy.data.meshes.remove(mesh)
    print(f"Ливрея: занято {covered.mean() * 100:.0f} % развёртки")
    layers = {}
    points, normals = position[covered], normal[covered]
    for start in range(0, len(points), 2_000_000):
        part = paint(points[start:start + 2_000_000], normals[start:start + 2_000_000])
        for key, value in part.items():
            layers.setdefault(key, []).append(value.astype(np.float32))
    layers = {key: np.concatenate(value) for key, value in layers.items()}
    images = {}
    for name, palette in PALETTES.items():
        canvas = np.empty((SIZE, SIZE, 3), np.float32)
        canvas[:] = rgb(palette[0])
        canvas[covered] = compose(layers, palette)
        images[name] = save_image(f"livery_{name}", canvas, textures / f"livery_{name}.png", "sRGB")
    # Базовая текстура совпадает с основной палитрой
    shutil.copyfile(textures / "livery_orange.png", textures / "livery_base.png")
    # Свечение кромок: нейтральная маска 2048, цвет задаёт множитель материала
    glow = np.zeros((SIZE, SIZE, 3), np.float32)
    glow[covered] = layers["line"][:, None]
    glow = glow.reshape(SIZE // 2, 2, SIZE // 2, 2, 3).mean(axis=(1, 3))
    emissive = save_image("livery_emissive", glow, textures / "livery_emissive.png", "sRGB")

    material = bpy.data.materials["Livery_Primary"]
    tree, shader = material.node_tree, principled(material)
    base = tree.nodes.new("ShaderNodeTexImage")
    base.image = images["orange"]
    light = tree.nodes.new("ShaderNodeTexImage")
    light.image = emissive
    tree.links.new(base.outputs["Color"], shader.inputs["Base Color"])
    tint = tree.nodes.new("ShaderNodeMix")
    tint.data_type, tint.blend_type = "RGBA", "MULTIPLY"
    colors = [s for s in tint.inputs if s.type == "RGBA"]
    next(s for s in tint.inputs if s.type == "VALUE").default_value = 1.0
    colors[1].default_value = (*srgb(PALETTES["orange"][4]), 1)
    tree.links.new(light.outputs["Color"], colors[0])
    result = next(s for s in tint.outputs if s.type == "RGBA")
    tree.links.new(result, shader.inputs["Emission Color"])
    shader.inputs["Emission Strength"].default_value = 2.0
