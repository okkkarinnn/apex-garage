"""Общие инструменты моделирования: кривые, лофты, трубы, пластины, профили крыла.

Оси: +Y вперёд, +Z вверх, метры. Левая сторона болида (L) это X < 0.
"""
import math

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

ROOT_NAME = "ApexCar"


# ---------- кривые ----------

def pchip(xs, ys, x):
    """Монотонная кубическая интерполяция: плавно и без выбросов между станциями."""
    xs, ys = np.asarray(xs, float), np.asarray(ys, float)
    if xs[0] > xs[-1]:
        xs, ys = xs[::-1], ys[::-1]
    h = np.diff(xs)
    slope = np.diff(ys) / h
    m = np.empty_like(ys)
    m[0], m[-1] = slope[0], slope[-1]
    for i in range(1, len(xs) - 1):
        a, b = slope[i - 1], slope[i]
        if a * b <= 0:
            m[i] = 0.0
        else:
            w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
            m[i] = (w1 + w2) / (w1 / a + w2 / b)
    x = np.clip(np.asarray(x, float), xs[0], xs[-1])
    i = np.clip(np.searchsorted(xs, x, side="right") - 1, 0, len(h) - 1)
    t = (x - xs[i]) / h[i]
    return ((2 * t**3 - 3 * t**2 + 1) * ys[i] + (t**3 - 2 * t**2 + t) * h[i] * m[i]
            + (-2 * t**3 + 3 * t**2) * ys[i + 1] + (t**3 - t**2) * h[i] * m[i + 1])


def catmull(points, count, closed=False):
    """Центростремительный сплайн через точки, отсчёты равномерны по длине."""
    p = np.asarray(points, float)
    n = len(p)
    if closed:
        p = np.vstack([p[-1], p, p[0], p[1]])
        spans = n
    else:
        p = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
        spans = n - 1
    dense = []
    for s in range(spans):
        p0, p1, p2, p3 = p[s:s + 4]
        t0 = 0.0
        t1 = t0 + max(np.linalg.norm(p1 - p0), 1e-6) ** 0.5
        t2 = t1 + max(np.linalg.norm(p2 - p1), 1e-6) ** 0.5
        t3 = t2 + max(np.linalg.norm(p3 - p2), 1e-6) ** 0.5
        t = np.linspace(t1, t2, 24, endpoint=False)[:, None]
        a1 = (t1 - t) / (t1 - t0) * p0 + (t - t0) / (t1 - t0) * p1
        a2 = (t2 - t) / (t2 - t1) * p1 + (t - t1) / (t2 - t1) * p2
        a3 = (t3 - t) / (t3 - t2) * p2 + (t - t2) / (t3 - t2) * p3
        b1 = (t2 - t) / (t2 - t0) * a1 + (t - t0) / (t2 - t0) * a2
        b2 = (t3 - t) / (t3 - t1) * a2 + (t - t1) / (t3 - t1) * a3
        dense.append((t2 - t) / (t2 - t1) * b1 + (t - t1) / (t2 - t1) * b2)
    dense = np.vstack(dense + [p[1][None] if closed else p[-2][None]])
    length = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(dense, axis=0), axis=1))])
    want = np.linspace(0, length[-1], count, endpoint=not closed)
    return np.stack([np.interp(want, length, dense[:, k]) for k in range(p.shape[1])], axis=1)


# ---------- создание объектов ----------

def make(name, verts, faces, material, smooth_angle=30.0, fix_normals=True, merge=0.0):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(map(float, v)) for v in verts], [], faces)
    if merge or fix_normals:
        bm = bmesh.new()
        bm.from_mesh(mesh)
        if merge:
            bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=merge)
        if fix_normals:
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(mesh)
        bm.free()
    mesh.materials.append(bpy.data.materials[material])
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    shade(obj, smooth_angle)
    return obj


def shade(obj, angle=30.0):
    obj.data.shade_smooth()
    obj.data.set_sharp_from_angle(angle=math.radians(angle))


def apply_modifiers(obj, angle=30.0):
    bpy.context.view_layer.update()
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = bpy.data.meshes.new_from_object(evaluated)
    old = obj.data
    obj.modifiers.clear()
    obj.data = mesh
    bpy.data.meshes.remove(old)
    mesh.name = obj.name
    shade(obj, angle)
    return obj


def subdivide(obj, levels=1, angle=40.0):
    mod = obj.modifiers.new("Subdivision", "SUBSURF")
    mod.levels = mod.render_levels = levels
    return apply_modifiers(obj, angle)


def bevel(obj, width=0.003, segments=2, angle=30.0):
    mod = obj.modifiers.new("Bevel", "BEVEL")
    mod.width, mod.segments = width, segments
    mod.limit_method, mod.angle_limit = "ANGLE", math.radians(angle)
    mod.harden_normals = False
    return apply_modifiers(obj, 40.0)


def join(objects, name):
    """Склеивает объекты в один с сохранением разных материалов."""
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    if len(objects) > 1:
        bpy.ops.object.join()
    result = objects[0]
    result.name = result.data.name = name
    return result


def mirrored(obj, name):
    """Зеркальная копия относительно плоскости X = 0."""
    mesh = obj.data.copy()
    mesh.transform(Matrix.Scale(-1, 4, Vector((1, 0, 0))))
    mesh.flip_normals()
    copy = bpy.data.objects.new(name, mesh)
    mesh.name = name
    bpy.context.scene.collection.objects.link(copy)
    return copy


def pair(obj, base):
    """Правая деталь уже построена при X > 0: переименовывает её и добавляет левую."""
    obj.name = obj.data.name = f"{base}_R"
    return [obj, mirrored(obj, f"{base}_L")]


def empty(name, location=(0, 0, 0)):
    obj = bpy.data.objects.new(name, None)
    obj.location = location
    obj.empty_display_size = 0.1
    bpy.context.scene.collection.objects.link(obj)
    return obj


def attach(children, parent):
    """Назначает родителя; геометрия, построенная в мировых координатах, не сдвигается."""
    offset = Matrix.Translation(-Vector(parent.location))
    for obj in children:
        if obj.type == "MESH":
            obj.data.transform(offset)
        obj.parent = parent


# ---------- формы ----------

def loft(name, rings, material, closed=True, caps=(True, True), subdiv=0, angle=40.0,
         mirror=False):
    """Натягивает поверхность на кольца точек одинаковой длины."""
    rings = [np.asarray(r, float) for r in rings]
    count = len(rings[0])
    verts = np.vstack(rings).tolist()
    faces = []
    for i in range(len(rings) - 1):
        for j in range(count if closed else count - 1):
            k = (j + 1) % count
            faces.append((i * count + j, i * count + k, (i + 1) * count + k, (i + 1) * count + j))
    if caps[0]:
        faces.append(tuple(range(count))[::-1])
    if caps[1]:
        faces.append(tuple(range((len(rings) - 1) * count, len(rings) * count)))
    if mirror:
        total = len(verts)
        verts += [(-x, y, z) for x, y, z in verts]
        faces += [tuple(total + i for i in reversed(f)) for f in faces]
    obj = make(name, verts, faces, material, angle, merge=1e-5 if mirror else 0.0)
    return subdivide(obj, subdiv, angle) if subdiv else obj


def tube(name, path, radii, material, sides=12, closed=False, up=(0, 0, 1), caps=True,
         samples=None, angle=40.0):
    """Труба эллиптического сечения. radii: (a, b) или список пар по точкам пути.

    a откладывается поперёк `up`, b вдоль него.
    """
    path = np.asarray(path, float)
    radii = np.asarray(radii, float)
    if radii.ndim == 1:
        radii = np.repeat(radii[None], len(path), axis=0)
    if samples:
        joined = catmull(np.hstack([path, radii]), samples, closed)
        path, radii = joined[:, :3], joined[:, 3:]
    n = len(path)
    if closed:
        tangent = np.roll(path, -1, axis=0) - np.roll(path, 1, axis=0)
    else:
        tangent = np.gradient(path, axis=0)
    tangent /= np.linalg.norm(tangent, axis=1)[:, None]
    up = np.asarray(up, float)
    rings = []
    theta = np.linspace(0, 2 * np.pi, sides, endpoint=False)
    for i in range(n):
        side = np.cross(tangent[i], up)
        if np.linalg.norm(side) < 1e-3:
            side = np.cross(tangent[i], (0.0, 1.0, 0.0))
        side /= np.linalg.norm(side)
        lift = np.cross(side, tangent[i])
        rings.append(path[i] + radii[i, 0] * np.cos(theta)[:, None] * side
                     + radii[i, 1] * np.sin(theta)[:, None] * lift)
    if closed:
        rings.append(rings[0])
        obj = loft(name, rings, material, caps=(False, False), angle=angle)
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(obj.data)
        bm.free()
        shade(obj, angle)
        return obj
    return loft(name, rings, material, caps=(caps, caps), angle=angle)


def plate(name, outline, thickness, material, axis="X", offset=0.0, edge=0.003, segments=2,
          warp=None):
    """Пластина по контуру (u, v). axis: нормаль. X: (y, z), Y: (x, z), Z: (x, y).

    warp(u, v) задаёт дополнительный сдвиг вдоль нормали.
    """
    outline = [tuple(map(float, p)) for p in outline]
    n = len(outline)
    verts = []
    for side in (-0.5, 0.5):
        for u, v in outline:
            w = offset + side * thickness + (warp(u, v) if warp else 0.0)
            verts.append({"X": (w, u, v), "Y": (u, w, v), "Z": (u, v, w)}[axis])
    faces = [tuple(range(n))[::-1], tuple(range(n, 2 * n))]
    faces += [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    obj = make(name, verts, faces, material)
    return bevel(obj, edge, segments) if edge else obj


def rounded(points, radius, steps=5):
    """Скругляет углы многоугольника дугами Безье."""
    pts = [np.asarray(p, float) for p in points]
    result = []
    for i, p in enumerate(pts):
        a, b = pts[i - 1] - p, pts[(i + 1) % len(pts)] - p
        la, lb = np.linalg.norm(a), np.linalg.norm(b)
        r = min(radius, la * 0.45, lb * 0.45)
        s, e = p + a / la * r, p + b / lb * r
        for t in np.linspace(0, 1, steps):
            result.append(tuple((1 - t) ** 2 * s + 2 * t * (1 - t) * p + t * t * e))
    return result


def lathe(name, profile, material, center=(0, 0, 0), segments=96, closed=True, angle=30.0):
    """Тело вращения вокруг оси X. profile: точки (x, r)."""
    rings = []
    for a in np.linspace(0, 2 * np.pi, segments, endpoint=False):
        rings.append([(center[0] + x, center[1] + r * math.cos(a), center[2] + r * math.sin(a))
                      for x, r in profile])
    rings.append(rings[0])
    obj = loft(name, rings, material, closed=closed, caps=(False, False), angle=angle)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=1e-7)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(obj.data)
    bm.free()
    shade(obj, angle)
    return obj


def box(name, center, size, material, rotation=None, edge=0.003, segments=2):
    sx, sy, sz = (s / 2 for s in size)
    corners = [Vector((x, y, z)) for x in (-sx, sx) for y in (-sy, sy) for z in (-sz, sz)]
    if rotation is not None:
        corners = [rotation @ c for c in corners]
    verts = [c + Vector(center) for c in corners]
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    obj = make(name, verts, faces, material)
    return bevel(obj, edge, segments) if edge else obj


def cylinder(name, start, end, radius, material, sides=16, edge=0.0):
    obj = tube(name, [start, end], (radius, radius), material, sides=sides)
    return bevel(obj, edge, 2) if edge else obj


def wing(name, stations, material, points=14, samples=34, mirror=False, thickness=0.11):
    """Элемент крыла с перевёрнутым профилем.

    stations: (x, y передней кромки, z передней кромки, хорда, угол атаки, прогиб).
    """
    s = np.asarray(stations, float)
    xs = np.linspace(s[0, 0], s[-1, 0], samples)
    columns = [pchip(s[:, 0], s[:, k], xs) for k in range(1, 6)]
    t = (1 - np.cos(np.linspace(0, np.pi, points))) / 2
    half = 5 * thickness * (0.2969 * np.sqrt(t) - 0.126 * t - 0.3516 * t**2
                            + 0.2843 * t**3 - 0.1015 * t**4)
    half[-1] = 0.006
    rings = []
    for x, y, z, chord, angle, camber in zip(xs, *columns):
        a = math.radians(angle)
        belly = -camber * 4 * t * (1 - t)
        u = np.concatenate([t[::-1], t[1:]]) * chord
        v = np.concatenate([(belly + half)[::-1], (belly - half)[1:]]) * chord
        rings.append(np.stack([np.full_like(u, x), y - u * math.cos(a) + v * math.sin(a),
                               z + u * math.sin(a) + v * math.cos(a)], axis=1))
    return loft(name, rings, material, angle=50.0, mirror=mirror)


# ---------- посадка деталей на поверхность ----------

class Surface:
    """Поиск точки и нормали на готовых деталях, чтобы болты и жабры не висели в воздухе."""

    def __init__(self, objects):
        bpy.context.view_layer.update()
        verts, faces = [], []
        for obj in objects:
            base = len(verts)
            matrix = obj.matrix_world
            verts += [matrix @ v.co for v in obj.data.vertices]
            faces += [tuple(base + i for i in p.vertices) for p in obj.data.polygons]
        self.tree = BVHTree.FromPolygons(verts, faces)

    def hit(self, origin, direction):
        direction = Vector(direction).normalized()
        point, normal, _, _ = self.tree.ray_cast(Vector(origin), direction)
        if point is None:
            raise RuntimeError(f"Луч из {tuple(origin)} не попал в поверхность")
        return point, (-normal if normal.dot(direction) > 0 else normal)


def bolt(name, point, normal, radius=0.006, height=0.003, material="Steel"):
    """Винт с внутренним шестигранником: цилиндр с фаской и углублением."""
    normal = Vector(normal).normalized()
    ref = Vector((0, 0, 1)) if abs(normal.z) < 0.9 else Vector((1, 0, 0))
    u = normal.cross(ref).normalized()
    v = normal.cross(u)
    rings = []
    for r, h, n in ((radius, -0.002, 12), (radius, height * 0.7, 12), (radius * 0.85, height, 12),
                    (radius * 0.5, height, 6), (radius * 0.45, height * 0.2, 6)):
        ring = []
        for i in range(12):
            a = 2 * math.pi * (i // 2 * 2 if n == 6 else i) / 12
            if n == 6 and i % 2:
                b = a + math.pi / 3
                c = (Vector((math.cos(a), math.sin(a))) + Vector((math.cos(b), math.sin(b)))) / 2
            else:
                c = Vector((math.cos(a), math.sin(a)))
            ring.append(tuple(Vector(point) + (u * c.x + v * c.y) * r + normal * h))
        rings.append(ring)
    return loft(name, rings, material, angle=30.0)


def grille(name, polygon, y_of, spacing=0.018, bar=0.0016, material="Steel"):
    """Ромбическая сетка, обрезанная по контуру (x, z). y_of(x, z) задаёт глубину."""
    poly = np.asarray(polygon, float)
    parts = []
    for direction in ((1, 1), (1, -1)):
        d = np.array(direction) / math.sqrt(2)
        nrm = np.array([-d[1], d[0]])
        level = poly @ nrm
        for c in np.arange(level.min() + spacing / 2, level.max(), spacing):
            hits = []
            for i in range(len(poly)):
                a, b = level[i] - c, level[(i + 1) % len(poly)] - c
                if a * b < 0:
                    p = poly[i] + (poly[(i + 1) % len(poly)] - poly[i]) * a / (a - b)
                    hits.append(float(p @ d))
            hits.sort()
            for s, e in zip(hits[::2], hits[1::2]):
                if e - s > 0.004:
                    ends = [nrm * c + d * s, nrm * c + d * e]
                    parts.append(tube("bar", [(p[0], y_of(*p), p[1]) for p in ends],
                                      (bar, bar), material, sides=5))
    return join(parts, name)
