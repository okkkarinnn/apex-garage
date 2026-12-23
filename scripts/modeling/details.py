"""Мелкие детали: зеркала, жабры, болты, лючки, антенны, трубка Пито."""
import math

import numpy as np
from mathutils import Matrix, Vector

from .common import (Surface, bevel, bolt, box, cylinder, join, loft, make, pair, plate, rounded,
                     subdivide, tube)


def frame(normal, along):
    """Матрица поворота: Z по нормали, Y вдоль направления `along`."""
    z = Vector(normal).normalized()
    y = Vector(along)
    y = (y - z * y.dot(z)).normalized()
    x = y.cross(z)
    return Matrix((x, y, z)).transposed()


def build_mirrors():
    y, x, z = .985, .505, .705
    rings = []
    for dy, s in ((.075, .10), (.070, .42), (.050, .72), (.020, .92), (-.015, 1.0), (-.038, 1.0),
                  (-.040, .93), (-.030, .90)):
        rings.append([(x + u * s, y + dy, z + v * s) for u, v in
                      rounded([(-.085, -.030), (.085, -.026), (.080, .030), (-.080, .030)], .022)])
    shell = loft("Mirror_R", rings, "Livery_Primary", angle=40)
    face = plate("face", [(x + u * .90, z + v * .90) for u, v in
                          rounded([(-.085, -.030), (.085, -.026), (.080, .030), (-.080, .030)], .022)],
                 .002, "Rim_Metal", axis="Y", offset=y - .032, edge=0)
    stalks = [tube("stalk", [(x - .055, y + .012, z - .022), (x - .115, y - .010, z - .055),
                             (.285, y - .050, .600)], (.012, .004), "Carbon", samples=14),
              tube("stalk", [(x + .045, y + .005, z - .022), (x + .050, y - .080, z - .065),
                             (x + .045, y - .195, .600)], (.004, .013), "Carbon", samples=14)]
    return pair(shell, "Mirror") + pair(join([face] + stalks, "MirrorMount_R"), "MirrorMount")


def louvre(point, normal, along, length, depth=.010):
    """Жабра: тёмная щель и приподнятая ламель над ней."""
    basis = frame(normal, along)
    slot = box("slot", point + basis @ Vector((0, 0, .0005)), (length, .016, .003), "Rubber", basis,
               edge=.0012)
    tilt = basis @ Matrix.Rotation(math.radians(-24), 3, "X")
    blade = box("blade", point + basis @ Vector((0, .007, .0055)), (length * 1.04, .021, .0026),
                "Carbon", tilt, edge=.001)
    return [slot, blade]


def build_louvres(cover, pods):
    parts = []
    skin = Surface([cover])
    for s in (1, -1):
        for i in range(6):
            y = -.50 - i * .052
            p, n = skin.hit((s * 1.0, y, .615 - i * .013), (-s, 0, 0))
            parts += louvre(p, n, (0, 1, 0), .085 - i * .004)
    tops = Surface(pods)
    for s in (1, -1):
        for i in range(8):
            y = .30 - i * .055
            p, n = tops.hit((s * (.50 - i * .008), y, 1.2), (0, 0, -1))
            parts += louvre(p, n, (0, 1, 0), .170 - i * .006)
    return join(parts, "Louvres")


def build_fasteners(objects):
    """Винты на панелях: по стыкам носа, кожуха, понтонов и днища."""
    skin = Surface([objects["Monocoque"], objects["NoseCone"], objects["EngineCover"],
                    objects["SidePod_L"], objects["SidePod_R"]])
    parts = []

    def side(y, z, r=.005):
        for s in (1, -1):
            parts.append(bolt("b", *skin.hit((s * 1.5, y, z), (-s, 0, 0)), r, .0015))

    def top(x, y, r=.005):
        for s in (1, -1):
            parts.append(bolt("b", *skin.hit((s * x, y, 1.5), (0, 0, -1)), r, .0015))

    for y in (1.975, 1.925):
        for z in (.30, .38, .46):
            side(y, z, .0045)
        top(.05, y, .0045)
        top(.13, y, .0045)
    for y in np.linspace(-.35, -1.65, 7):
        side(y, .36 + .16 * (y + 1.65) / 1.3, .0045)
    for y in (.70, .45, .20, -.05):
        top(.33, y, .0048)
    for y in (1.75, 1.55, 1.35):
        top(.10, y, .0048)
    floor = Surface([objects["Floor"]])
    for y in (.6, .3, 0, -.3, -.6):
        for s in (1, -1):
            parts.append(bolt("b", *floor.hit((s * .735, y, .3), (0, 0, -1)), .006, .002))
    return join(parts, "Fasteners")


def build_small(objects):
    nose = Surface([objects["NoseCone"], objects["Monocoque"]])
    base, _ = nose.hit((0, 2.42, 1), (0, 0, -1))
    parts = [tube("pitot", [base - Vector((0, 0, .01)), base + Vector((0, 0, .050)),
                            base + Vector((0, .012, .062)), base + Vector((0, .080, .063))],
                  (.0032, .0032), "Steel", sides=10, samples=18, up=(1, 0, 0))]
    for y in (1.62, 1.50):
        p, _ = nose.hit((0, y, 1), (0, 0, -1))
        parts.append(plate("antenna", [(y + .016, p.z - .004), (y - .012, p.z + .055),
                                       (y - .020, p.z + .055), (y - .018, p.z - .004)], .0025,
                           "Carbon", edge=.0008))
    # Лючок на верхней панели: рамка и крышка
    p, n = nose.hit((0, 1.80, 1), (0, 0, -1))
    basis = frame(n, (0, 1, 0))
    parts.append(box("hatch", p, (.13, .085, .003), "Carbon", basis, edge=.001))
    for u in (-.055, .055):
        for v in (-.033, .033):
            parts.append(bolt("b", p + basis @ Vector((u, v, .0015)), n, .0042, .0015))
    # Буксировочная петля и выключатель у дуги безопасности
    skin = Surface([objects["EngineCover"]])
    for z, mat in ((.735, "Accent"), (.705, "Steel")):
        p, n = skin.hit((-1, .06, z), (1, 0, 0))
        parts.append(cylinder("kill", p - n * .002, p + n * .008, .010, mat, 16, .002))
    return join(parts, "SmallParts")


def build(objects):
    return build_mirrors() + [
        build_louvres(objects["EngineCover"], [objects["SidePod_L"], objects["SidePod_R"]]),
        build_fasteners(objects), build_small(objects)]
