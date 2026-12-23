# -*- coding: utf-8 -*-
"""Процедурная модель концепт-болида APEX/GARAGE для Blender.

Запуск из корня проекта:
    blender -b -P scripts/build_car.py

Единицы: метры. Нос смотрит в +Y, вверх направлена ось +Z, левый борт это -X.
Скрипт очищает сцену, строит болид, проверяет его и пишет assets/models/concept.glb.
"""

import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

# ---------------------------------------------------------------------------
# Параметры
# ---------------------------------------------------------------------------

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "assets" / "models" / "concept.glb"
MAX_BYTES = 3 * 1024 * 1024

FRONT_AXLE_Y = 1.75
REAR_AXLE_Y = -1.85          # колёсная база 3.6 м
FRONT_TRACK = 1.80           # колея между центрами колёс
REAR_TRACK = 1.70
FRONT_RADIUS, FRONT_WIDTH = 0.33, 0.36
REAR_RADIUS, REAR_WIDTH = 0.36, 0.42

FRONT_WING_PIVOT = Vector((0.0, 2.70, 0.20))
REAR_WING_PIVOT = Vector((0.0, -2.40, 0.95))
NOSE_SPLIT_Y = 1.35          # стык носового обтекателя и монокока

REQUIRED_OBJECTS = (
    "Body", "NoseCone", "FrontWing", "RearWing", "SidePod_L", "SidePod_R",
    "Wheel_FL", "Wheel_FR", "Wheel_RL", "Wheel_RR", "Cockpit", "Halo",
)

# Индексы слотов материалов одинаковы у всех объектов во время построения
LIVERY, CARBON, RUBBER, GLASS = range(4)
MATERIAL_NAMES = ("Livery_Primary", "Carbon", "Rubber", "Glass")

# Сечения монокока и носа: y, верх, низ, полуширина, степень суперэллипса
TUB = (
    (-2.30, 0.37, 0.21, 0.085, 2.4),
    (-1.80, 0.43, 0.17, 0.150, 2.6),
    (-1.20, 0.53, 0.12, 0.250, 2.8),
    (-0.60, 0.63, 0.09, 0.335, 3.0),
    (0.00, 0.665, 0.09, 0.355, 3.2),
    (0.55, 0.660, 0.12, 0.325, 3.2),
    (0.95, 0.640, 0.18, 0.270, 3.0),
    (1.35, 0.595, 0.24, 0.215, 2.9),
    (1.75, 0.525, 0.26, 0.172, 2.7),
    (2.20, 0.430, 0.245, 0.138, 2.5),
    (2.55, 0.355, 0.220, 0.112, 2.4),
    (2.72, 0.315, 0.215, 0.090, 2.3),
)


# ---------------------------------------------------------------------------
# Математика кривых
# ---------------------------------------------------------------------------

def interpolate(table, t):
    """Монотонная кубическая интерполяция строк таблицы по первому столбцу."""
    xs = [row[0] for row in table]
    if t <= xs[0]:
        return table[0][1:]
    if t >= xs[-1]:
        return table[-1][1:]
    k = max(i for i in range(len(xs) - 1) if xs[i] <= t)
    h = xs[k + 1] - xs[k]
    s = (t - xs[k]) / h
    result = []
    for col in range(1, len(table[0])):
        v = [row[col] for row in table]
        slopes = [(v[i + 1] - v[i]) / (xs[i + 1] - xs[i]) for i in range(len(xs) - 1)]

        def tangent(i):
            if i == 0:
                return slopes[0]
            if i == len(xs) - 1:
                return slopes[-1]
            a, b = slopes[i - 1], slopes[i]
            return 0.0 if a * b <= 0 else 2 * a * b / (a + b)

        m0, m1 = tangent(k), tangent(k + 1)
        result.append(
            (2 * s**3 - 3 * s**2 + 1) * v[k]
            + (s**3 - 2 * s**2 + s) * h * m0
            + (-2 * s**3 + 3 * s**2) * v[k + 1]
            + (s**3 - s**2) * h * m1
        )
    return tuple(result)


def catmull_rom(points, per_segment):
    """Сглаженная ломаная через заданные точки."""
    pts = [Vector(p) for p in points]
    pts = [2 * pts[0] - pts[1]] + pts + [2 * pts[-1] - pts[-2]]
    out = []
    for i in range(1, len(pts) - 2):
        p0, p1, p2, p3 = pts[i - 1:i + 3]
        for j in range(per_segment):
            t = j / per_segment
            out.append(0.5 * (2 * p1 + (p2 - p0) * t
                              + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t**2
                              + (3 * p1 - p0 - 3 * p2 + p3) * t**3))
    out.append(pts[-2])
    return out


def signed_power(value, power):
    return math.copysign(abs(value) ** power, value)


def tub_top(x, y):
    """Высота верхней поверхности монокока в точке (x, y)."""
    top, bottom, half_width, n = interpolate(TUB, y)
    ratio = min(abs(x) / half_width, 1.0)
    middle = (top + bottom) / 2
    return middle + (top - middle) * (1 - ratio**n) ** (1 / n)


def linspace(a, b, count):
    return [a + (b - a) * i / (count - 1) for i in range(count)]


# ---------------------------------------------------------------------------
# Построение геометрии в bmesh
# ---------------------------------------------------------------------------

def bridge(bm, ring_a, ring_b, material):
    """Соединяет два замкнутых кольца. material: индекс или функция от номера."""
    count = len(ring_a)
    for i in range(count):
        j = (i + 1) % count
        face = bm.faces.new((ring_a[i], ring_a[j], ring_b[j], ring_b[i]))
        face.material_index = material(i) if callable(material) else material


def cap(bm, ring, material):
    """Закрывает кольцо веером. material: индекс или функция от номера."""
    center = bm.verts.new(sum((v.co for v in ring), Vector()) / len(ring))
    for i, vert in enumerate(ring):
        face = bm.faces.new((vert, ring[(i + 1) % len(ring)], center))
        face.material_index = material(i) if callable(material) else material


def scaled_ring(bm, ring, scale, dy):
    center = sum((v.co for v in ring), Vector()) / len(ring)
    offset = Vector((0, dy, 0))
    return [bm.verts.new(center + (v.co - center) * scale + offset) for v in ring]


def section_ring(bm, y, cx, half_width, top, bottom, n, undercut, segments):
    """Кольцо-суперэллипс в плоскости XZ. undercut сужает нижнюю часть к центру."""
    middle, half_height = (top + bottom) / 2, (top - bottom) / 2
    side = 1 if cx >= 0 else -1
    ring = []
    for i in range(segments):
        a = 2 * math.pi * i / segments
        c = signed_power(math.cos(a), 2 / n)
        s = signed_power(math.sin(a), 2 / n)
        x = cx + half_width * c - side * undercut * max(0.0, -s) * (0.5 + 0.5 * c * side)
        ring.append(bm.verts.new((x, y, middle + half_height * s)))
    return ring


def loft(bm, sections, segments, material, front="flat", back="flat"):
    """Оболочка по сечениям (y, cx, полуширина, верх, низ, n, подрез).

    material(y, угол) возвращает индекс материала. Сечения идут от -Y к +Y.
    Торец: "flat" плоский, "round" скруглённый, "inlet" воздухозаборник.
    """
    rings = [section_ring(bm, *section, segments) for section in sections]
    for k in range(len(rings) - 1):
        y = (sections[k][0] + sections[k + 1][0]) / 2
        bridge(bm, rings[k], rings[k + 1],
               lambda i, y=y: material(y, 2 * math.pi * (i + 0.5) / segments))
    for ring, kind, sign in ((rings[0], back, -1), (rings[-1], front, 1)):
        y = ring[0].co.y

        def by_segment(i, y=y):
            return material(y, 2 * math.pi * (i + 0.5) / segments)

        if kind == "round":
            depth = 0.6 * (max(v.co.z for v in ring) - min(v.co.z for v in ring))
            source, previous = ring, ring
            for step in range(1, 6):
                a = step / 6 * math.pi / 2
                current = scaled_ring(bm, source, math.cos(a), sign * depth * math.sin(a))
                bridge(bm, previous, current, by_segment)
                previous = current
            cap(bm, previous, by_segment)
        elif kind == "inlet":
            lip = scaled_ring(bm, ring, 0.95, sign * 0.012)
            inner = scaled_ring(bm, ring, 0.88, 0.0)
            deep = scaled_ring(bm, ring, 0.62, -sign * 0.28)
            bridge(bm, ring, lip, CARBON)
            bridge(bm, lip, inner, CARBON)
            bridge(bm, inner, deep, CARBON)
            cap(bm, deep, CARBON)
        else:
            cap(bm, ring, CARBON)


def tube(bm, points, radius_a, radius_b, material, segments=12, up=(0, 0, 1)):
    """Труба эллиптического сечения вдоль пути (radius_b вдоль вектора up)."""
    pts = [Vector(p) for p in points]
    rings = []
    normal = Vector(up)
    for i, p in enumerate(pts):
        direction = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        flat = normal - direction * normal.dot(direction)
        if flat.length < 1e-4:
            flat = direction.orthogonal()
        normal = flat.normalized()
        side = direction.cross(normal)
        rings.append([
            bm.verts.new(p + side * radius_a * math.cos(2 * math.pi * k / segments)
                         + normal * radius_b * math.sin(2 * math.pi * k / segments))
            for k in range(segments)
        ])
    for a, b in zip(rings, rings[1:]):
        bridge(bm, a, b, material)
    cap(bm, rings[0], material)
    cap(bm, rings[-1], material)


def closed_tube(bm, points, radius, material, segments=10):
    """Замкнутая труба, путь обходит контур вокруг вертикальной оси."""
    pts = [Vector(p) for p in points]
    rings = []
    for i, p in enumerate(pts):
        direction = (pts[(i + 1) % len(pts)] - pts[i - 1]).normalized()
        side = direction.cross(Vector((0, 0, 1))).normalized()
        normal = side.cross(direction)
        rings.append([
            bm.verts.new(p + side * radius * math.cos(2 * math.pi * k / segments)
                         + normal * radius * math.sin(2 * math.pi * k / segments))
            for k in range(segments)
        ])
    for i, ring in enumerate(rings):
        bridge(bm, ring, rings[(i + 1) % len(rings)], material)


def plate(bm, outline, thickness, material, edge_material=None):
    """Пластина: контур из 3D-точек, выдавленный на вектор thickness."""
    half = Vector(thickness) / 2
    a = [bm.verts.new(Vector(p) - half) for p in outline]
    b = [bm.verts.new(Vector(p) + half) for p in outline]
    for ring in (a, b):
        face = bm.faces.new(ring)
        face.material_index = material
    bridge(bm, a, b, material if edge_material is None else edge_material)


def airfoil(chord, angle, thickness=0.11, camber=0.07, half_points=9):
    """Контур перевёрнутого профиля: (назад от передней кромки, вверх)."""
    upper, lower = [], []
    for i in range(half_points + 1):
        t = (1 - math.cos(math.pi * i / half_points)) / 2
        half = 5 * thickness * (0.2969 * math.sqrt(t) - 0.126 * t - 0.3516 * t**2
                                + 0.2843 * t**3 - 0.0986 * t**4)
        line = -4 * camber * t * (1 - t)
        upper.append((t, line + half))
        lower.append((t, line - half))
    contour = upper + lower[-1:0:-1]
    ca, sa = math.cos(angle), math.sin(angle)
    return [(chord * (t * ca - z * sa), chord * (t * sa + z * ca)) for t, z in contour]


def wing_element(bm, stations, material):
    """Крыло по станциям (x, y передней кромки, z, хорда, угол в градусах)."""
    rings = []
    for x, y, z, chord, angle in stations:
        rings.append([bm.verts.new((x, y - back, z + up))
                      for back, up in airfoil(chord, math.radians(angle))])
    for a, b in zip(rings, rings[1:]):
        bridge(bm, a, b, material)
    cap(bm, rings[0], material)
    cap(bm, rings[-1], material)


def lathe(bm, profile, segments, material, closed=False):
    """Тело вращения вокруг оси X. profile: точки (x, радиус)."""
    rings = [[bm.verts.new((x, r * math.cos(2 * math.pi * k / segments),
                            r * math.sin(2 * math.pi * k / segments)))
              for k in range(segments)] for x, r in profile]
    pairs = list(zip(rings, rings[1:]))
    if closed:
        pairs.append((rings[-1], rings[0]))
    for a, b in pairs:
        bridge(bm, a, b, material)
    if not closed:
        cap(bm, rings[0], material)
        cap(bm, rings[-1], material)


# ---------------------------------------------------------------------------
# Сцена, материалы и объекты
# ---------------------------------------------------------------------------

def clear_scene():
    """Удаляет объекты сцены и оставшиеся без пользователей данные."""
    if bpy.context.object and bpy.context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    for obj in list(bpy.context.scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for collection in (bpy.data.meshes, bpy.data.cameras, bpy.data.lights,
                       bpy.data.materials):
        for item in list(collection):
            if item.users == 0:
                collection.remove(item)


def srgb_to_linear(hex_color):
    channels = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
                 for c in channels) + (1.0,)


def make_material(name, color, roughness, metallic=0.0, alpha=1.0):
    material = bpy.data.materials.new(name)
    if material.node_tree is None:
        material.use_nodes = True
    shader = next(n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Base Color"].default_value = srgb_to_linear(color)
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Metallic"].default_value = metallic
    shader.inputs["Alpha"].default_value = alpha
    material.diffuse_color = srgb_to_linear(color)[:3] + (alpha,)
    return material


def make_materials():
    return [
        make_material("Livery_Primary", "#FF5A1F", 0.32, 0.15),
        make_material("Carbon", "#17181C", 0.45, 0.10),
        make_material("Rubber", "#0C0C0E", 0.90),
        make_material("Glass", "#9FC4D8", 0.05, 0.0, 0.30),
    ]


def add_object(name, bm, materials, origin=(0, 0, 0), sharp_angle=35):
    """Создаёт объект: пересчёт нормалей, перенос пивота, сглаживание."""
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bmesh.ops.translate(bm, verts=bm.verts[:], vec=-Vector(origin))
    for face in bm.faces:
        face.smooth = True
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for material in materials:
        mesh.materials.append(material)
    mesh.set_sharp_from_angle(angle=math.radians(sharp_angle))
    obj = bpy.data.objects.new(name, mesh)
    obj.location = origin
    bpy.context.scene.collection.objects.link(obj)
    return obj


def drop_unused_slots(obj):
    """Оставляет только те слоты материалов, которые назначены граням."""
    mesh = obj.data
    used = sorted({p.material_index for p in mesh.polygons})
    kept = [mesh.materials[i] for i in used]
    indices = [used.index(p.material_index) for p in mesh.polygons]
    mesh.materials.clear()
    for material in kept:
        mesh.materials.append(material)
    mesh.polygons.foreach_set("material_index", indices)
    mesh.update()


# ---------------------------------------------------------------------------
# Детали болида
# ---------------------------------------------------------------------------

def tub_material(y, angle):
    """Ливрея сверху, карбон снизу и на хвостовой части."""
    limit = 0.16
    return LIVERY if y > -1.75 and limit < angle < math.pi - limit else CARBON


def tub_sections(y_from, y_to, count):
    sections = []
    for y in linspace(y_from, y_to, count):
        top, bottom, half_width, n = interpolate(TUB, y)
        sections.append((y, 0.0, half_width, top, bottom, n, 0.0))
    return sections


def cockpit_outline(count, scale=1.0):
    """Контур проёма кокпита: каплевидный, шире у плеч гонщика."""
    points = []
    for i in range(count):
        a = 2 * math.pi * i / count
        y = 0.27 + 0.43 * scale * math.sin(a)
        width = 0.235 - 0.045 * math.sin(a)
        points.append((width * scale * signed_power(math.cos(a), 0.8), y))
    return points


def cut_cockpit(body):
    """Вырезает проём кокпита булевым модификатором и применяет его."""
    bm = bmesh.new()
    outline = cockpit_outline(56)
    rings = [[bm.verts.new((x * s, 0.27 + (y - 0.27) * s, z)) for x, y in outline]
             for z, s in ((0.24, 0.72), (0.32, 0.88), (0.45, 0.96), (0.60, 1.0), (0.90, 1.0))]
    for a, b in zip(rings, rings[1:]):
        bridge(bm, a, b, CARBON)
    cap(bm, rings[0], CARBON)
    cap(bm, rings[-1], CARBON)
    cutter = add_object("CockpitCutter", bm, list(body.data.materials))
    modifier = body.modifiers.new("CockpitOpening", "BOOLEAN")
    modifier.operation = "DIFFERENCE"
    modifier.solver = "EXACT"
    modifier.object = cutter
    bpy.context.view_layer.objects.active = body
    bpy.ops.object.modifier_apply(modifier=modifier.name)
    mesh = cutter.data
    bpy.data.objects.remove(cutter, do_unlink=True)
    bpy.data.meshes.remove(mesh)


def add_engine_cover(bm):
    table = (
        (-2.22, 0.46, 0.27, 0.060, 2.2),
        (-1.75, 0.60, 0.28, 0.105, 2.2),
        (-1.25, 0.75, 0.32, 0.155, 2.2),
        (-0.75, 0.89, 0.42, 0.185, 2.2),
        (-0.38, 0.945, 0.56, 0.155, 2.3),
        (-0.20, 0.945, 0.70, 0.125, 2.6),
    )
    sections = []
    for y in linspace(-2.22, -0.20, 34):
        top, bottom, half_width, n = interpolate(table, y)
        sections.append((y, 0.0, half_width, top, bottom, n, 0.0))
    loft(bm, sections, 40, lambda y, a: LIVERY if y > -2.0 else CARBON,
         front="inlet", back="round")
    # Киль за воздухозаборником
    ridge = [(0, y, interpolate(table, y)[0] - 0.02) for y in linspace(-0.85, -2.12, 12)]
    crest = catmull_rom([(0, -2.14, 0.72), (0, -1.75, 0.80), (0, -1.30, 0.865),
                         (0, -0.85, 0.885)], 5)
    plate(bm, ridge + crest, (0.012, 0, 0), CARBON)


def add_floor(bm):
    table = ((-2.10, 0.55), (-1.46, 0.60), (-1.32, 0.72), (-1.00, 0.80), (0.20, 0.81),
             (0.65, 0.74), (0.95, 0.52), (1.15, 0.28))
    ys = linspace(-2.10, 1.15, 48)
    right = [(interpolate(table, y)[0], y, 0.065) for y in ys]
    left = [(-x, y, z) for x, y, z in reversed(right)]
    plate(bm, right + left, (0, 0, 0.022), CARBON, LIVERY)
    for side in (-1, 1):
        # Бортик по краю днища и направляющие перед понтонами
        edge = [(side * (interpolate(table, y)[0] - 0.03), y, 0.115)
                for y in linspace(-0.95, 0.45, 14)]
        tube(bm, edge, 0.006, 0.045, CARBON, 8)
        for k, x in enumerate((0.40, 0.50, 0.60)):
            start = 1.02 - 0.12 * k
            fence = [(side * x, start, 0.07), (side * (x + 0.10), start - 0.42, 0.07),
                     (side * (x + 0.10), start - 0.42, 0.22), (side * x, start - 0.06, 0.25)]
            plate(bm, fence, (0.008, 0, 0), CARBON)
        # Диффузор: рёбра под задней частью
        for x in (0.16, 0.34, 0.52):
            plate(bm, [(side * x, -1.70, 0.06), (side * x, -2.34, 0.12),
                       (side * x, -2.34, 0.27), (side * x, -2.05, 0.18)],
                  (0.008, 0, 0), CARBON)
    ramp = [(-0.55, -1.72, 0.075), (0.55, -1.72, 0.075), (0.55, -2.05, 0.17),
            (0.55, -2.34, 0.275), (-0.55, -2.34, 0.275), (-0.55, -2.05, 0.17)]
    for quad in ((0, 1, 2, 5), (5, 2, 3, 4)):
        plate(bm, [ramp[i] for i in quad], (0, 0, 0.012), CARBON)


def add_suspension(bm):
    front, rear = FRONT_AXLE_Y, REAR_AXLE_Y
    for side in (-1, 1):
        arms = (
            # Передняя подвеска: внутренняя точка, внешняя точка
            ((0.14, front + 0.26, 0.42), (0.74, front + 0.02, 0.46)),
            ((0.16, front - 0.26, 0.47), (0.74, front - 0.02, 0.46)),
            ((0.12, front + 0.24, 0.29), (0.74, front + 0.02, 0.20)),
            ((0.15, front - 0.28, 0.29), (0.74, front - 0.02, 0.20)),
            ((0.15, front + 0.02, 0.48), (0.72, front, 0.23)),
            # Задняя подвеска
            ((0.14, rear + 0.36, 0.44), (0.66, rear + 0.02, 0.50)),
            ((0.09, rear - 0.22, 0.40), (0.66, rear - 0.02, 0.50)),
            ((0.16, rear + 0.32, 0.24), (0.66, rear + 0.02, 0.21)),
            ((0.09, rear - 0.24, 0.25), (0.66, rear - 0.02, 0.21)),
            ((0.12, rear + 0.10, 0.46), (0.64, rear, 0.24)),
        )
        for inner, outer in arms:
            tube(bm, [(side * inner[0], *inner[1:]), (side * outer[0], *outer[1:])],
                 0.021, 0.008, CARBON, 10)
        # Приводной вал
        tube(bm, [(side * 0.08, rear, 0.33), (side * 0.66, rear, REAR_RADIUS)],
             0.022, 0.022, CARBON, 12)
        # Зеркало на кронштейне
        z = tub_top(0.27, 0.62)
        tube(bm, catmull_rom([(side * 0.27, 0.62, z - 0.02), (side * 0.38, 0.62, z + 0.07),
                              (side * 0.46, 0.60, z + 0.10)], 4), 0.012, 0.005, CARBON, 8)
        loft(bm, [(y, side * 0.50, 0.085 * s, z + 0.10 + 0.032 * s, z + 0.10 - 0.032 * s, 3.0, 0.0)
                  for y, s in ((0.57, 1.0), (0.60, 1.0), (0.64, 0.88), (0.67, 0.55))],
             20, lambda y, a: LIVERY, front="round")


def add_rear_structure(bm):
    # Пилон «лебединая шея» держит заднее крыло сверху и сзади корпуса
    neck = catmull_rom([(0, -2.00, 0.38), (0, -2.10, 0.62), (0, -2.19, 0.86),
                        (0, -2.29, 0.985), (0, -2.40, 0.955)], 7)
    tube(bm, neck, 0.011, 0.034, CARBON, 12, up=(0, -1, 0))
    # Нижняя балка крыла и силовая структура
    stations = [(x, -2.10, 0.44, 0.17, 14) for x in linspace(-0.50, 0.50, 13)]
    wing_element(bm, stations, CARBON)
    loft(bm, [(y, 0.0, w, 0.335, 0.335 - h, 3.0, 0.0)
              for y, w, h in ((-2.52, 0.035, 0.07), (-2.40, 0.045, 0.09), (-2.25, 0.06, 0.11))],
         20, lambda y, a: CARBON, back="round")


def build_body(materials):
    bm = bmesh.new()
    loft(bm, tub_sections(-2.30, NOSE_SPLIT_Y, 58), 56, tub_material, back="round")
    body = add_object("Body", bm, materials)
    cut_cockpit(body)

    # Остальные элементы корпуса добавляются после выреза кокпита
    extra = bmesh.new()
    add_engine_cover(extra)
    add_floor(extra)
    add_suspension(extra)
    add_rear_structure(extra)
    bmesh.ops.recalc_face_normals(extra, faces=extra.faces[:])
    for face in extra.faces:
        face.smooth = True
    extra_mesh = bpy.data.meshes.new("BodyExtra")
    extra.to_mesh(extra_mesh)
    extra.free()

    merged = bmesh.new()
    merged.from_mesh(body.data)
    merged.from_mesh(extra_mesh)
    merged.to_mesh(body.data)
    merged.free()
    bpy.data.meshes.remove(extra_mesh)
    body.data.set_sharp_from_angle(angle=math.radians(35))
    return body


def build_nose(materials):
    bm = bmesh.new()
    loft(bm, tub_sections(NOSE_SPLIT_Y, 2.72, 30), 56, tub_material, front="round")
    return add_object("NoseCone", bm, materials)


def build_side_pod(name, side, materials):
    table = (
        (-1.85, 0.20, 0.075, 0.27, 0.13, 2.4, 0.00),
        (-1.45, 0.31, 0.140, 0.36, 0.10, 2.6, 0.03),
        (-1.05, 0.42, 0.205, 0.46, 0.09, 2.8, 0.07),
        (-0.55, 0.51, 0.255, 0.565, 0.09, 3.1, 0.13),
        (-0.05, 0.545, 0.265, 0.625, 0.12, 3.4, 0.19),
        (0.30, 0.55, 0.250, 0.635, 0.22, 3.6, 0.17),
        (0.50, 0.55, 0.225, 0.620, 0.34, 3.8, 0.09),
    )
    sections = []
    for y in linspace(-1.85, 0.50, 40):
        cx, half_width, top, bottom, n, undercut = interpolate(table, y)
        sections.append((y, side * cx, half_width, top, bottom, n, undercut))

    def material(y, angle):
        return LIVERY if 0.0 < angle < math.pi else CARBON

    bm = bmesh.new()
    loft(bm, sections, 48, material, front="inlet", back="round")
    return add_object(name, bm, materials)


def build_front_wing(materials):
    bm = bmesh.new()
    span = 0.94

    def droop(u):
        # Центральная секция чуть приподнята, как у реальных гоночных крыльев
        return 0.0175 * (1 + math.cos(math.pi * min(1.0, u / 0.32)))

    stations = []
    for x in linspace(-span, span, 41):
        u = abs(x)
        stations.append((x, 2.80 - 0.13 * (u / span) ** 2, 0.085 + droop(u), 0.22, 5))
    wing_element(bm, stations, CARBON)

    for side in (-1, 1):
        for level, (back, height, chord, angle) in enumerate((
                (0.195, 0.108, 0.150, 14), (0.320, 0.148, 0.135, 22), (0.425, 0.200, 0.115, 30))):
            stations = []
            for x in linspace(0.15, span, 22):
                t = (x - 0.15) / (span - 0.15)
                grow = 0.62 + 0.38 * math.sin(math.pi * min(1.0, 0.15 + 0.6 * t))
                stations.append((side * x, 2.80 - 0.13 * (x / span) ** 2 - back * (0.85 + 0.15 * t),
                                 height - 0.012 * level * (1 - t), chord * grow, angle))
            wing_element(bm, stations, LIVERY if level == 2 else CARBON)
        # Торцевая пластина с нижней полкой
        x = side * (span + 0.004)
        outline = catmull_rom([(x, 2.71, 0.055), (x, 2.67, 0.13), (x, 2.55, 0.215),
                               (x, 2.38, 0.275), (x, 2.17, 0.300)], 6)
        outline += catmull_rom([(x, 2.145, 0.27), (x, 2.13, 0.18), (x, 2.17, 0.055)], 5)
        plate(bm, outline, (0.012, 0, 0), CARBON, LIVERY)
        # Пилоны, которыми крыло держится за нос
        px = side * 0.055
        plate(bm, [(px, 2.75, 0.10), (px, 2.72, 0.255), (px, 2.55, 0.265), (px, 2.60, 0.10)],
              (0.012, 0, 0), CARBON)
    return add_object("FrontWing", bm, materials, FRONT_WING_PIVOT)


def build_rear_wing(materials):
    bm = bmesh.new()
    span = 0.52
    main, flap = [], []
    for x in linspace(-span, span, 25):
        u = abs(x) / span
        main.append((x, -2.27, 0.872 + 0.018 * u**2, 0.31, 7))
        flap.append((x, -2.565, 0.915 + 0.014 * u**2, 0.195, 24))
    wing_element(bm, main, CARBON)
    wing_element(bm, flap, LIVERY)
    for side in (-1, 1):
        x = side * (span + 0.005)
        outline = catmull_rom([(x, -2.20, 0.93), (x, -2.23, 0.80), (x, -2.36, 0.64),
                               (x, -2.52, 0.56)], 6)
        outline += catmull_rom([(x, -2.70, 0.57), (x, -2.79, 0.74), (x, -2.815, 1.015)], 6)
        outline += catmull_rom([(x, -2.50, 1.012), (x, -2.27, 0.990)], 3)
        plate(bm, outline, (0.014, 0, 0), CARBON, LIVERY)
        # Горизонтальные прорези на внешней стороне обозначены рёбрами
        for z in (0.66, 0.71, 0.76):
            tube(bm, [(x + side * 0.009, -2.50, z), (x + side * 0.009, -2.73, z + 0.02)],
                 0.004, 0.004, CARBON, 6)
    # Узел крепления в точке пивота
    plate(bm, [(0, -2.33, 0.85), (0, -2.35, 0.955), (0, -2.45, 0.955), (0, -2.49, 0.87)],
          (0.030, 0, 0), CARBON)
    return add_object("RearWing", bm, materials, REAR_WING_PIVOT)


def build_wheel(name, side, y, track, radius, width, materials):
    bm = bmesh.new()
    rim = radius * 0.70
    half = width / 2
    # Шина: тор с сечением-суперэллипсом, плоский протектор и округлые плечи
    middle, half_height = (radius + rim) / 2, (radius - rim) / 2
    profile = []
    for i in range(32):
        a = 2 * math.pi * i / 32
        profile.append((half * signed_power(math.cos(a), 2 / 4.5),
                        middle + half_height * signed_power(math.sin(a), 2 / 4.5)))
    lathe(bm, profile, 72, RUBBER, closed=True)
    # Цветное кольцо на внешней боковине
    face = side * (half - 0.0005)
    lathe(bm, [(face, radius * 0.812), (face + side * 0.003, radius * 0.816),
               (face + side * 0.003, radius * 0.834), (face, radius * 0.838)],
          72, LIVERY, closed=True)
    # Обод и вогнутый колёсный диск
    outer = side * (half - 0.012)
    lathe(bm, [(-side * (half - 0.03), rim * 0.55), (-side * (half - 0.02), rim * 1.01),
               (outer, rim * 1.01), (outer, rim * 0.955), (outer - side * 0.030, rim * 0.92),
               (outer - side * 0.075, rim * 0.40), (outer - side * 0.070, rim * 0.20)],
          72, CARBON)
    # Лопасти диска
    blades = 14
    for k in range(blades):
        a0 = 2 * math.pi * k / blades
        a1 = a0 + 0.24
        points = []
        for r, a, depth in ((rim * 0.22, a0, 0.052), (rim * 0.93, a1, 0.012),
                            (rim * 0.93, a1 + 0.13, 0.012), (rim * 0.22, a0 + 0.22, 0.052)):
            points.append((outer - side * depth, r * math.cos(a), r * math.sin(a)))
        plate(bm, points, (0.010, 0, 0), CARBON)
    # Центральная гайка
    lathe(bm, [(outer - side * 0.080, rim * 0.21), (outer - side * 0.040, rim * 0.20),
               (outer - side * 0.030, rim * 0.16)], 32, CARBON)
    lathe(bm, [(outer - side * 0.040, rim * 0.11), (outer - side * 0.012, rim * 0.10),
               (outer - side * 0.008, rim * 0.07)], 6, LIVERY)
    # Колесо построено вокруг нуля, переносим его на место в мировых координатах
    center = Vector((side * track / 2, y, radius))
    bmesh.ops.translate(bm, verts=bm.verts[:], vec=center)
    return add_object(name, bm, materials, center)


def build_cockpit(materials):
    bm = bmesh.new()
    # Мягкий кант по краю проёма
    rim = [(x, y, tub_top(x, y) + 0.004) for x, y in cockpit_outline(56, 1.01)]
    closed_tube(bm, rim, 0.017, CARBON)
    # Сиденье: сечения вдоль спинки
    loft(bm, [(y, 0.0, w, top, 0.27, 3.0, 0.0) for y, w, top in
              ((-0.08, 0.17, 0.60), (-0.02, 0.17, 0.56), (0.06, 0.16, 0.44),
               (0.18, 0.15, 0.35), (0.36, 0.13, 0.33))], 28, lambda y, a: RUBBER, front="round")
    # Подголовник
    loft(bm, [(y, 0.0, w, top, 0.60, 3.0, 0.0) for y, w, top in
              ((-0.22, 0.135, 0.76), (-0.14, 0.140, 0.765), (-0.08, 0.125, 0.74))],
         28, lambda y, a: CARBON, front="round")
    for side in (-1, 1):
        tube(bm, catmull_rom([(side * 0.12, -0.14, 0.69), (side * 0.185, 0.02, 0.685),
                              (side * 0.20, 0.18, 0.672)], 6), 0.026, 0.034, CARBON, 12)
    # Руль: прямоугольный штурвал с рукоятками
    loft(bm, [(y, 0.0, 0.095, 0.62, 0.52, 4.0, 0.0) for y in (0.415, 0.435)],
         24, lambda y, a: CARBON)
    for side in (-1, 1):
        tube(bm, catmull_rom([(side * 0.10, 0.42, 0.505), (side * 0.125, 0.41, 0.57),
                              (side * 0.10, 0.42, 0.635)], 5), 0.014, 0.014, RUBBER, 10)
    tube(bm, [(0, 0.43, 0.565), (0, 0.66, 0.50)], 0.02, 0.02, CARBON, 10)
    # Низкий ветровой щиток
    rows = []
    for height, shift, squeeze in ((-0.012, 0.0, 1.0), (0.035, -0.035, 0.96), (0.075, -0.085, 0.90)):
        row = []
        for a in linspace(math.radians(22), math.radians(158), 21):
            x = 0.205 * squeeze * math.cos(a)
            y = 0.52 + 0.225 * math.sin(a)
            fade = math.sin(a) ** 0.7
            row.append(bm.verts.new((x, y + shift * fade,
                                     tub_top(x, y) + (height * fade if height > 0 else height))))
        rows.append(row)
    for a, b in zip(rows, rows[1:]):
        for i in range(len(a) - 1):
            face = bm.faces.new((a[i], a[i + 1], b[i + 1], b[i]))
            face.material_index = GLASS
    return add_object("Cockpit", bm, materials)


def build_halo(materials):
    bm = bmesh.new()
    arch = [(-0.285, -0.21, 0.570), (-0.290, -0.12, 0.755), (-0.275, 0.12, 0.850),
            (-0.215, 0.38, 0.872), (-0.105, 0.545, 0.868), (0.0, 0.590, 0.866)]
    arch += [(-x, y, z) for x, y, z in reversed(arch[:-1])]
    tube(bm, catmull_rom(arch, 7), 0.025, 0.021, CARBON, 16)
    # Центральная стойка
    tube(bm, catmull_rom([(0, 0.585, 0.862), (0, 0.665, 0.790), (0, 0.735, 0.700),
                          (0, 0.790, 0.630)], 5), 0.015, 0.030, CARBON, 14, up=(0, 1, 0))
    return add_object("Halo", bm, materials)


# ---------------------------------------------------------------------------
# Проверка и экспорт
# ---------------------------------------------------------------------------

def build_car():
    materials = make_materials()
    body = build_body(materials)
    parts = [
        build_nose(materials),
        build_front_wing(materials),
        build_rear_wing(materials),
        build_side_pod("SidePod_L", -1, materials),
        build_side_pod("SidePod_R", 1, materials),
        build_wheel("Wheel_FL", -1, FRONT_AXLE_Y, FRONT_TRACK, FRONT_RADIUS, FRONT_WIDTH, materials),
        build_wheel("Wheel_FR", 1, FRONT_AXLE_Y, FRONT_TRACK, FRONT_RADIUS, FRONT_WIDTH, materials),
        build_wheel("Wheel_RL", -1, REAR_AXLE_Y, REAR_TRACK, REAR_RADIUS, REAR_WIDTH, materials),
        build_wheel("Wheel_RR", 1, REAR_AXLE_Y, REAR_TRACK, REAR_RADIUS, REAR_WIDTH, materials),
        build_cockpit(materials),
        build_halo(materials),
    ]
    # Корпус стоит в начале координат, поэтому локальные координаты деталей
    # совпадают с мировыми и пивоты не смещаются
    for part in parts:
        part.parent = body
    for obj in [body] + parts:
        drop_unused_slots(obj)
    bpy.context.view_layer.update()
    return [body] + parts


def validate(objects):
    """Сверяет сцену с ТЗ и возвращает список расхождений."""
    problems = []
    by_name = {obj.name: obj for obj in objects}
    for name in REQUIRED_OBJECTS:
        if name not in by_name:
            problems.append(f"нет объекта {name}")
    for name, pivot in (("FrontWing", FRONT_WING_PIVOT), ("RearWing", REAR_WING_PIVOT)):
        if name in by_name:
            offset = (by_name[name].matrix_world.translation - pivot).length
            if offset > 1e-4:
                problems.append(f"пивот {name} смещён на {offset:.4f} м")
    for obj in objects:
        if obj.modifiers:
            problems.append(f"{obj.name}: остались модификаторы")
        if any(abs(s - 1) > 1e-6 for s in obj.scale) or any(abs(r) > 1e-6 for r in obj.rotation_euler):
            problems.append(f"{obj.name}: трансформации не применены")
        if not obj.data.polygons:
            problems.append(f"{obj.name}: пустая сетка")
    used = {m.name for obj in objects for m in obj.data.materials}
    for name in MATERIAL_NAMES:
        if name not in used:
            problems.append(f"материал {name} не используется")

    corners = [obj.matrix_world @ v.co for obj in objects for v in obj.data.vertices]
    size = [max(c[i] for c in corners) - min(c[i] for c in corners) for i in range(3)]
    print(f"Габариты: ширина {size[0]:.2f} м, длина {size[1]:.2f} м, высота {size[2]:.2f} м")
    print(f"Вершин: {len(corners)}")
    for index, target, label in ((0, 2.0, "ширина"), (1, 5.6, "длина"), (2, 0.95, "высота")):
        if abs(size[index] - target) / target > 0.10:
            problems.append(f"{label} {size[index]:.2f} м отличается от {target} м более чем на 10 %")
    return problems


def export(objects):
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    # Старый файл удаляется, чтобы проверка не приняла его за новый
    OUTPUT.unlink(missing_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.export_scene.gltf(
        filepath=str(OUTPUT),
        export_format="GLB",
        use_selection=True,
        export_apply=True,
        export_yup=True,
        export_materials="EXPORT",
        export_texcoords=False,
        export_cameras=False,
        export_lights=False,
        export_animations=False,
    )
    if not OUTPUT.is_file():
        raise RuntimeError(f"файл {OUTPUT} не создан")
    size = OUTPUT.stat().st_size
    print(f"Экспорт: {OUTPUT} ({size / 1024:.0f} КБ)")
    if size >= MAX_BYTES:
        raise RuntimeError("GLB больше 3 МБ")


def main():
    clear_scene()
    objects = build_car()
    problems = validate(objects)
    if problems:
        raise RuntimeError("; ".join(problems))
    export(objects)
    print("Готово: все проверки пройдены")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"ОШИБКА: {error}", file=sys.stderr)
        # В фоновом режиме Blender иначе завершится с кодом 0
        if bpy.app.background:
            import traceback
            traceback.print_exc()
            sys.exit(1)
        raise
