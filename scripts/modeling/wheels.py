"""Колёса: шина с протектором, обод с пятью двойными спицами, ступица, диск, суппорт."""
import math

import bpy
import numpy as np

from .common import (attach, bevel, bolt, box, cylinder, empty, join, lathe, loft, make, shade)

# имя: (центр, радиус шины, ширина шины)
WHEELS = {
    "FL": ((-.820, 2.20, .33), .33, .36), "FR": ((.820, 2.20, .33), .33, .36),
    "RL": ((-.790, -1.40, .36), .36, .42), "RR": ((.790, -1.40, .36), .36, .42),
}
SEGMENTS = 160


def tyre(name, center, radius, width):
    """Профиль шины плюс косые канавки: шаг геометрии в плечевых рядах."""
    h, bead = width / 2, radius * .735
    side = [(h * .80, bead - .004), (h * .90, bead), (h * .955, bead + .008), (h * .985, bead + .022),
            (h * .995, bead + .030), (h * .985, bead + .034), (h * 1.0, bead + (radius - bead) * .52),
            (h * .985, radius - .034), (h * .968, radius - .026), (h * .965, radius - .020),
            (h * .925, radius - .010), (h * .86, radius - .0045)]
    crown = [(h * .74, radius - .0022), (h * .60, radius - .0012), (h * .46, radius - .0006),
             (h * .37, radius - .0004), (h * .365, radius - .0075), (h * .325, radius - .0075),
             (h * .32, radius - .0002), (h * .12, radius)]
    half = side + crown
    profile = half + [(-x, r) for x, r in half[::-1]]
    count = len(profile)
    periods, shares = 40, (0.0, .035, .235, .27)
    angles = [2 * np.pi * (p + s) / periods for p in range(periods) for s in shares]
    verts, faces = [], []
    for i, a in enumerate(angles):
        for j, (x, r) in enumerate(profile):
            row = j if j < count // 2 else count - 1 - j
            # Косая канавка с крутыми стенками: ряды сдвинуты по углу, дно утоплено
            twist = a + 2 * np.pi / periods * .11 * float(np.clip(row - 7, 0, 8))
            if 8 <= row <= 15 and i % 4 in (1, 2):
                r -= .0070
            verts.append((center[0] + x, center[1] + r * math.cos(twist),
                          center[2] + r * math.sin(twist)))
    for i in range(SEGMENTS):
        n = (i + 1) % SEGMENTS
        for j in range(count):
            k = (j + 1) % count
            faces.append((i * count + j, i * count + k, n * count + k, n * count + j))
    return make(name, verts, faces, "Rubber", 28.0)


def rim(name, center, radius, width, out):
    """out: +1 если наружная сторона смотрит в +X."""
    h, bead = width / 2, radius * .735
    lip = bead - .004
    shell = [(h * .90, lip + .004), (h * .93, lip - .002), (h * .925, lip - .010),
             (h * .86, lip - .015), (h * .60, lip - .026), (h * .10, lip - .034),
             (-h * .70, lip - .022), (-h * .92, lip - .008), (-h * .92, lip + .004),
             (-h * .70, lip - .012), (h * .10, lip - .024), (h * .60, lip - .016)]
    parts = [lathe("barrel", [(out * x, r) for x, r in shell], "Rim_Metal", center, 120)]
    r_out, r_in = lip - .006, radius * .14
    for s in range(5):
        base = 2 * math.pi * s / 5 + math.pi / 2
        for fork in (-1, 1):
            rings = []
            for t in np.linspace(0, 1, 9):
                r = r_in + (r_out - r_in) * t
                angle = base + fork * (.10 + .135 * t ** 1.4)
                # Спица вогнута: у ступицы глубже, у обода ближе к наружной кромке
                depth = h * (.46 + .34 * t ** 1.8)
                wide = .0150 - .0045 * t + .006 * max(t - .8, 0) * 5
                thick = .017 - .006 * t
                radial = np.array([0, math.cos(angle), math.sin(angle)])
                around = np.array([0, -math.sin(angle), math.cos(angle)])
                axis = np.array([out, 0, 0])
                point = np.array(center) + axis * depth + radial * r
                rings.append([point + around * wide * u + axis * thick * v for u, v in
                              ((-1, -1), (1, -1), (1, .2), (.55, 1), (-.55, 1), (-1, .2))])
            parts.append(bevel(loft("spoke", rings, "Rim_Metal", angle=30), .0018, 2))
    for i in range(20):
        a = 2 * math.pi * i / 20 + .157
        parts.append(bolt("b", (center[0] + out * h * .925, center[1] + (lip - .007) * math.cos(a),
                                center[2] + (lip - .007) * math.sin(a)), (out, 0, 0), .0036, .002))
    return join(parts, name)


def hub(name, center, radius, width, out):
    h = width / 2
    body = [(.0, .0), (.0, .050), (h * .40, .054), (h * .47, .056), (h * .52, .053), (h * .54, .042),
            (h * .54, .0)]
    parts = [lathe("body", [(out * x, max(r, 1e-5)) for x, r in body], "Rim_Metal", center, 60,
                   closed=False)]
    # Центральная гайка с шестью шлицами
    for ring_r, start, end, mat, seg in ((.036, .54, .74, "Accent", 6), (.024, .74, .80, "Steel", 24)):
        nut = cylinder("nut", (center[0] + out * h * start, center[1], center[2]),
                       (center[0] + out * h * end, center[1], center[2]), ring_r, mat, seg, .003)
        parts.append(nut)
    for i in range(10):
        a = 2 * math.pi * i / 10
        parts.append(bolt("b", (center[0] + out * h * .54, center[1] + .046 * math.cos(a),
                                center[2] + .046 * math.sin(a)), (out, 0, 0), .0038, .003))
    return join(parts, name)


def disc(name, center, radius, out):
    """Вентилируемый диск: две пластины, рёбра между ними, перфорация и суппорт."""
    outer, inner, x0 = radius * .56, radius * .27, .0
    parts = []
    for shift in (-.011, .011):
        profile = [(x0 + shift - .005, inner), (x0 + shift + .005, inner),
                   (x0 + shift + .005, outer - .002), (x0 + shift + .003, outer),
                   (x0 + shift - .003, outer), (x0 + shift - .005, outer - .002)]
        parts.append(lathe("plate", profile, "Steel", center, 90))
    for i in range(36):
        a = 2 * math.pi * i / 36
        mid = (outer + inner) / 2
        ca, sa = math.cos(a), math.sin(a)
        parts.append(cylinder("vane", (center[0], center[1] + (inner + .006) * ca,
                                       center[2] + (inner + .006) * sa),
                              (center[0], center[1] + (outer - .006) * ca,
                               center[2] + (outer - .006) * sa), .0055, "Steel", 6))
        for k, r in enumerate((mid - .032, mid - .006, mid + .020)):
            b = a + .055 * k
            parts.append(cylinder("hole", (center[0] + out * .0155, center[1] + r * math.cos(b),
                                           center[2] + r * math.sin(b)),
                                  (center[0] + out * .0165, center[1] + r * math.cos(b),
                                   center[2] + r * math.sin(b)), .0040, "Rubber", 8))
    bell = [(x0 - .006, .045), (x0 + .006, .045), (x0 + .012, inner + .006), (x0 + .002, inner + .006)]
    parts.append(lathe("bell", [(out * x, r) for x, r in bell], "Carbon", center, 60))
    # Суппорт в задней верхней четверти
    rings = []
    for a in np.linspace(math.radians(130), math.radians(188), 11):
        c = np.array([center[0], center[1] + (outer - .022) * math.cos(a),
                      center[2] + (outer - .022) * math.sin(a)])
        radial = np.array([0, math.cos(a), math.sin(a)])
        rings.append([c + np.array([u, 0, 0]) + radial * v for u, v in
                      ((-.040, -.026), (.040, -.026), (.044, 0), (.036, .030), (-.036, .030),
                       (-.044, 0))])
    parts.append(bevel(loft("caliper", rings, "Accent", angle=30), .003, 2))
    return join(parts, name)


def drum(name, center, radius, width, out):
    """Карбоновый тормозной короб с внутренней стороны колеса."""
    h = width / 2
    profile = [(-h * .30, .05), (-h * .30, radius * .60), (-h * .42, radius * .635),
               (-h * .98, radius * .60), (-h * 1.06, radius * .53), (-h * 1.08, .04)]
    body = lathe(name, [(out * x, r) for x, r in profile], "Carbon", center, 60)
    # Заборник охлаждения
    x = center[0] - out * h * 1.10
    duct = box("scoop", (x, center[1] + radius * .30, center[2] - .02), (.045, .10, .15), "Carbon",
               edge=.012, segments=3)
    mouth = box("mouth", (x, center[1] + radius * .30 + .049, center[2] - .02), (.030, .006, .125),
                "Rubber", edge=.002)
    return join([body, duct, mouth], name)


def band(name, center, radius, width, out):
    """Тонкая цветная полоса на боковине."""
    h, bead = width / 2, radius * .735
    a, b = bead + (radius - bead) * .60, bead + (radius - bead) * .66
    ring = [(h * .9945, a), (h * 1.004, a), (h * 1.001, b), (h * .985, b)]
    return lathe(name, [(out * x, r) for x, r in ring], "Accent", center, SEGMENTS)


def build():
    collection = bpy.data.collections.new("Wheels")
    bpy.context.scene.collection.children.link(collection)
    objects = []
    for tag, (center, radius, width) in WHEELS.items():
        out = 1 if center[0] > 0 else -1
        pivot = empty(f"Wheel_{tag}", center)
        parts = [tyre(f"Tyre_{tag}", center, radius, width),
                 band(f"TyreBand_{tag}", center, radius, width, out),
                 rim(f"Rim_{tag}", center, radius, width, out),
                 hub(f"Hub_{tag}", center, radius, width, out)]
        attach(parts, pivot)
        # Диск вращается вместе с колесом; короб и суппорт относятся к той же группе
        brake = [disc(f"Disc_{tag}", center, radius, out),
                 drum(f"BrakeDuct_{tag}", center, radius, width, out)]
        attach(brake, pivot)
        for obj in [pivot] + parts + brake:
            for owner in list(obj.users_collection):
                owner.objects.unlink(obj)
            collection.objects.link(obj)
        objects += [pivot] + parts + brake
    return objects
