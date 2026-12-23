"""Кожух двигателя, коробка передач, выхлоп, диффузор и заднее крыло."""
import math

import numpy as np

from .common import (Surface, attach, bevel, bolt, box, catmull, cylinder, empty, grille, join,
                     loft, make, pair, pchip, plate, rounded, tube, wing)

REAR_WING_PIVOT = (0.0, -2.40, 0.95)

# Половина сечения кожуха: от гребня к основанию
COVER_Y = [0.215, 0.05, -0.25, -0.65, -1.05, -1.45, -1.80]
COVER = np.array([
    [(0, .938), (.066, .915), (.104, .845), (.104, .765), (.130, .690), (.250, .635), (.300, .58)],
    [(0, .942), (.066, .918), (.105, .845), (.112, .755), (.165, .675), (.280, .610), (.330, .50)],
    [(0, .920), (.058, .893), (.095, .815), (.122, .715), (.185, .620), (.285, .520), (.335, .38)],
    [(0, .838), (.044, .810), (.080, .730), (.120, .625), (.180, .520), (.260, .405), (.300, .27)],
    [(0, .728), (.034, .702), (.068, .630), (.108, .535), (.158, .435), (.215, .325), (.245, .21)],
    [(0, .618), (.030, .597), (.060, .540), (.094, .462), (.130, .375), (.165, .285), (.180, .19)],
    [(0, .535), (.028, .518), (.056, .475), (.084, .415), (.108, .345), (.124, .270), (.130, .20)],
])


def cover_half(y, count=22):
    pts = np.stack([[pchip(COVER_Y, COVER[:, k, c], y) for c in (0, 1)] for k in range(7)])
    curve = catmull(pts, count)
    curve[0, 0] = 0.0
    return np.stack([curve[:, 0], np.full(count, y), curve[:, 1]], axis=1)


def build_cover():
    ys = np.linspace(.215, -1.80, 30)
    rings = [cover_half(y) for y in ys]
    # Передний и задний торцы заворачиваются внутрь, чтобы кромка читалась толщиной
    front = rings[0] * (.94, 1, 1) + (0, .012, 0)
    front[:, 2] = .58 + (front[:, 2] - .58) * .97
    back = rings[-1] * (.93, 1, 1) + (0, .02, -.004)
    shell = loft("EngineCover", [front] + rings + [back], "Livery_Primary", closed=False,
                 caps=(False, False), mirror=True, subdiv=1)
    # Плавник по гребню кожуха
    ridge = [(y, float(pchip(COVER_Y, COVER[:, 0, 1], y)) - .02) for y in np.linspace(-.55, -1.78, 14)]
    top = [(-1.80, .775), (-1.72, .800), (-1.30, .835), (-.95, .845)]
    fin = plate("Fin", ridge + top, .007, "Livery_Primary", edge=.0025, segments=3)
    bulk = cover_half(.20)
    full = np.vstack([bulk, (bulk * (-1, 1, 1))[-1:0:-1]])
    wall = make("wall", full * (.97, 1, .985) + (0, 0, .008), [tuple(range(len(full)))], "Carbon")
    tail = cover_half(-1.77)
    full = np.vstack([tail, (tail * (-1, 1, 1))[-1:0:-1]])
    rear_wall = make("rear_wall", full * (.95, 1, .985), [tuple(range(len(full)))], "Rubber")
    return [shell, fin, join([wall, rear_wall], "EngineCover_Bulkheads")]


def ellipse(a, b, z, y, count=36, power=2.4):
    t = np.linspace(0, 2 * np.pi, count, endpoint=False)
    c, s = np.cos(t), np.sin(t)
    x = a * np.sign(c) * np.abs(c) ** (2 / power)
    # Низ уже верха: форма скруглённого треугольника
    v = b * np.sign(s) * np.abs(s) ** (2 / power)
    x = x * (1 + .16 * v / b)
    return np.stack([x, np.full(count, y), z + v], axis=1)


def build_airbox():
    """Верхний воздухозаборник с губой, каналом и сеткой."""
    z = .846
    outer = [ellipse(.080, .070, z, .272), ellipse(.086, .076, z, .284), ellipse(.093, .083, z, .280),
             ellipse(.098, .088, z, .255), ellipse(.102, .092, z, .20), ellipse(.098, .088, z, .10),
             ellipse(.080, .070, z - .01, -.02)]
    shell = loft("Airbox", outer, "Livery_Primary", caps=(False, True), subdiv=1)
    duct = loft("duct", [ellipse(.0805, .0705, z, .274), ellipse(.072, .062, z, .16),
                         ellipse(.055, .048, z, .04)], "Carbon", caps=(False, True))
    net = grille("net", ellipse(.078, .068, z, 0)[:, [0, 2]], lambda x, zz: .235, spacing=.016)
    splitter = plate("splitter", [(.26, z - .07), (.26, z + .07), (.10, z + .06), (.10, z - .06)],
                     .005, "Carbon", edge=.0015)
    # Наклонные опоры дуги безопасности
    legs = [tube("leg", [(s * .085, .235, .785), (s * .150, .215, .700), (s * .205, .195, .640)],
                 (.012, .020), "Carbon", samples=10) for s in (1, -1)]
    camera = box("camera", (0, .06, .966), (.12, .050, .022), "Carbon", edge=.009, segments=3)
    stalk = box("stalk", (0, .055, .945), (.018, .045, .04), "Carbon", edge=.004)
    lenses = [cylinder("lens", (s * .042, .083, .966), (s * .042, .089, .966), .008, "Glass", 14)
              for s in (1, -1)]
    return [shell, join([duct, net, splitter] + legs, "Airbox_Duct"),
            join([camera, stalk] + lenses, "Camera")]


def rect_ring(y, w, low, high, radius=.035):
    return [(x, y, z) for x, z in rounded([(-w, low), (w, low), (w * .82, high), (-w * .82, high)],
                                          radius)]


def build_gearbox():
    case = loft("Gearbox", [rect_ring(y, *s) for y, s in (
        (-1.38, (.125, .13, .36)), (-1.62, (.118, .15, .37)), (-1.70, (.126, .15, .385)),
        (-1.72, (.126, .15, .385)), (-1.74, (.112, .16, .375)), (-1.92, (.092, .19, .385)),
        (-1.94, (.102, .185, .395)), (-1.96, (.102, .185, .395)), (-1.98, (.082, .21, .38)),
        (-2.14, (.062, .24, .365)), (-2.32, (.048, .265, .345)))], "Steel", angle=30)
    parts = [bevel(case, .003, 2)]
    # Рёбра жёсткости и стяжные болты фланцев
    for z in (.225, .265, .305, .345):
        for s in (1, -1):
            parts.append(box("rib", (s * (.110 - .18 * (z - .16) * .4), -1.83, z), (.012, .15, .006),
                             "Steel", edge=.0015))
    for y in (-1.722, -1.962):
        w = .126 if y > -1.8 else .102
        for z in (.19, .25, .31, .36):
            for s in (1, -1):
                parts.append(bolt("b", (s * w * (1 - .18 * (z - .15) / .235), y + .012, z),
                                  (0, 1, 0), .006, .006))
                parts.append(bolt("b", (s * w * (1 - .18 * (z - .15) / .235), y - .022, z),
                                  (0, -1, 0), .006, .006))
    light = [box("light", (0, -2.325, .305), (.062, .014, .058), "Carbon", edge=.004)]
    for i in range(5):
        light.append(box("led", (0, -2.334, .285 + i * .010), (.044, .004, .006), "Accent",
                         edge=.001))
    return [join(parts, "Gearbox"), join(light, "RearLight")]


def build_exhaust():
    path = catmull([(.075, -1.62, .425), (.078, -1.80, .440), (.074, -1.96, .462),
                    (.070, -2.08, .485)], 18)
    outer, inner = .040, .035
    skin = tube("Exhaust_R", path, (outer, outer), "Steel", sides=28, caps=False)
    bore = tube("bore", path, (inner, inner), "Rubber", sides=28, caps=False)
    direction = path[-1] - path[-2]
    direction /= np.linalg.norm(direction)
    side = np.array([1.0, 0, 0])
    up = np.cross(side, direction)
    t = np.linspace(0, 2 * np.pi, 28, endpoint=False)[:, None]
    ring = lambda r, d: path[-1] + direction * d + r * (np.cos(t) * side + np.sin(t) * up)
    lip = loft("lip", [ring(outer, 0), ring(outer + .002, .004), ring(outer, .007), ring(inner, .006),
                       ring(inner, 0)], "Steel", caps=(False, False))
    clamps = []
    for i in (6, 12):
        clamps.append(tube("clamp", [path[i], path[i] + direction * .012], (.043, .043), "Steel",
                           sides=28))
    end = path[2]
    plug = make("plug", [end + inner * (math.cos(a) * side + math.sin(a) * up)
                         for a in np.linspace(0, 2 * np.pi, 20, endpoint=False)],
                [tuple(range(20))], "Rubber")
    return pair(join([skin, bore, lip, plug] + clamps, "Exhaust_R"), "Exhaust")


def build_diffuser():
    """Восходящий канал, боковые стенки и четыре вертикальных ребра."""
    ys = np.linspace(-1.42, -2.17, 16)
    z_of = lambda y: float(pchip([-1.42, -1.62, -1.85, -2.17], [.056, .105, .205, .315], y))
    w_of = lambda y: float(pchip([-1.42, -1.80, -2.17], [.510, .500, .485], y))
    rings = []
    for y in ys:
        w, z = w_of(y), z_of(y)
        across = np.linspace(-1, 1, 19)
        drop = np.abs(across) ** 6 * .030
        upper = [(w * u, y, z + .010 - d) for u, d in zip(across, drop)]
        lower = [(w * u, y, z - .004 - d) for u, d in zip(across, drop)][::-1]
        rings.append(upper + lower)
    parts = [loft("ramp", rings, "Carbon")]

    def rib(x, start, depth):
        pts_top = [(y, z_of(y)) for y in np.linspace(start, -2.165, 10)]
        # Задняя нижняя кромка срезана наискось, рёбра не сливаются в стену
        pts_low = [(y, max(z_of(y) - depth * min(1, (start - y) / .30 + .15)
                           + .55 * max(-2.02 - y, 0), .040))
                   for y in np.linspace(-2.165, start, 14)]
        return plate("rib", pts_top + pts_low, .006, "Carbon", offset=x, edge=.002)

    for x in (.145, .325):
        for s in (1, -1):
            parts.append(rib(s * x, -1.50, .19))
    for s in (1, -1):
        parts.append(rib(s * .488, -1.44, .24))
    # Кромка Гарни по выходу
    parts.append(tube("gurney", [(u * .485, -2.172, z_of(-2.17) + .014 - abs(u) ** 6 * .03)
                                 for u in np.linspace(-1, 1, 25)], (.004, .014), "Carbon", sides=8))
    return join(parts, "Diffuser")


def build_rear_wing():
    pivot = empty("RearWing", REAR_WING_PIVOT)
    main = wing("RearWing_Main", [
        (-.492, -1.955, .805, .295, 9, .06), (-.30, -1.945, .770, .325, 11, .09),
        (0, -1.940, .758, .335, 12, .10), (.30, -1.945, .770, .325, 11, .09),
        (.492, -1.955, .805, .295, 9, .06)], "Carbon", samples=41, points=18)
    flap = wing("RearWing_Flap", [
        (-.492, -2.235, .868, .165, 27, .06), (-.30, -2.245, .852, .180, 31, .08),
        (0, -2.248, .848, .186, 32, .08), (.30, -2.245, .852, .180, 31, .08),
        (.492, -2.235, .868, .165, 27, .06)], "Carbon", samples=41, points=16)
    outline = rounded([(-1.885, .640), (-1.895, .900), (-1.965, .962), (-2.420, .975),
                       (-2.428, .755), (-2.365, .690), (-2.335, .385), (-2.020, .368)], .032, 7)
    end = plate("RearEndPlate_R", outline, .010, "Livery_Primary", offset=.500, edge=.0035,
                segments=3)
    ends = pair(end, "RearEndPlate")
    # Кронштейны закрылка, привод и болты
    fixings = []
    for x in (-.27, .27):
        fixings.append(plate("bracket", rounded([(-2.17, .812), (-2.33, .905), (-2.35, .945),
                                                 (-2.25, .905), (-2.16, .850)], .015), .005,
                             "Steel", offset=x, edge=.0015))
    pod = tube("pod", [(0, -2.19, .905), (0, -2.24, .925), (0, -2.33, .945), (0, -2.40, .950)],
               [(.006, .006), (.020, .018), (.018, .016), (.010, .012)], "Carbon", samples=16)
    fixings.append(pod)
    faces = Surface(ends)
    for y, z in ((-1.98, .80), (-2.06, .805), (-2.14, .825), (-2.22, .845), (-2.28, .885),
                 (-2.35, .92), (-2.10, .52), (-2.28, .54)):
        for s in (1, -1):
            p, n = faces.hit((s * 1.2, y, z), (-s, 0, 0))
            fixings.append(bolt("b", p, n, .0065))
    # Жабры на верхней кромке пластин
    for i in range(4):
        for s in (1, -1):
            fixings.append(box("slot", (s * .5055, -2.05 - i * .055, .925 + i * .002),
                               (.004, .040, .005), "Rubber", edge=.001))
    fixings.append(cylinder("hinge", (-.030, -2.40, .950), (.030, -2.40, .950), .0095, "Steel", 18,
                            .002))
    children = [main, flap, join(fixings, "RearWing_Fixings")] + ends
    attach(children, pivot)
    return [pivot] + children


def build_pylon():
    """Лебединая шея: от коробки передач над крылом к шарниру. Стоит неподвижно."""
    middle = catmull([(-1.900, .385), (-1.872, .540), (-1.868, .700), (-1.892, .820),
                      (-1.970, .892), (-2.110, .930), (-2.280, .955), (-2.400, .952)], 40)
    width = np.interp(np.linspace(0, 1, 40), [0, .25, .6, 1], [.050, .026, .019, .011])
    tangent = np.gradient(middle, axis=0)
    tangent /= np.linalg.norm(tangent, axis=1)[:, None]
    normal = np.stack([-tangent[:, 1], tangent[:, 0]], axis=1)
    outline = np.vstack([middle + normal * width[:, None], (middle - normal * width[:, None])[::-1]])
    parts = [plate("neck", outline, .014, "Carbon", edge=.005, segments=3)]
    parts.append(box("foot", (0, -1.90, .392), (.075, .13, .014), "Steel", edge=.003))
    for x in (-.026, .026):
        for y in (-1.95, -1.90, -1.85):
            parts.append(bolt("b", (x, y, .399), (0, 0, 1), .006, .004))
    parts.append(cylinder("pin", (-.013, -2.40, .95), (.013, -2.40, .95), .014, "Steel", 20, .002))
    return join(parts, "Pylon")


def build_beam_wing():
    beam = wing("BeamWing", [(-.494, -2.04, .410, .16, 14, .07), (0, -1.98, .428, .17, 12, .07),
                             (.494, -2.04, .410, .16, 14, .07)], "Carbon", samples=31)
    return beam


def build():
    return (build_cover() + build_airbox() + build_gearbox() + build_exhaust()
            + [build_diffuser(), build_pylon(), build_beam_wing()] + build_rear_wing())
