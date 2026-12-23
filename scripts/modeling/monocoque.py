"""Монокок, кокпит, сиденье, руль, Halo, понтоны и днище."""
import math

import numpy as np

from .common import (box, catmull, cylinder, grille, join, loft, make, pair, pchip, plate,
                     rounded, subdivide, tube, wing)

# y, полуширина, низ, верх, показатель суперэллипса, сужение книзу
BODY = np.array([
    (3.000, 0.092, 0.215, 0.300, 2.4, 0.00),
    (2.850, 0.110, 0.215, 0.345, 2.6, 0.02),
    (2.500, 0.142, 0.220, 0.425, 3.0, 0.08),
    (2.200, 0.168, 0.222, 0.490, 3.3, 0.14),
    (1.950, 0.192, 0.215, 0.540, 3.5, 0.18),
    (1.550, 0.238, 0.170, 0.605, 3.6, 0.22),
    (1.150, 0.292, 0.110, 0.645, 3.6, 0.22),
    (0.700, 0.338, 0.070, 0.660, 3.4, 0.16),
    (0.200, 0.345, 0.060, 0.665, 3.2, 0.08),
    (-0.350, 0.300, 0.060, 0.600, 3.0, 0.00),
])
NOSE_JOINT = 1.95
OPENING = (0.24, 1.12)
OPENING_HALF_WIDTH = 0.225

# Сечения правого понтона: восемь опорных точек (x, z) на каждой станции
POD_Y = [0.80, 0.55, 0.20, -0.20, -0.60, -0.95, -1.35]
POD = np.array([
    [(0.300, 0.605), (0.500, 0.618), (0.702, 0.602), (0.732, 0.576), (0.710, 0.440), (0.520, 0.395), (0.350, 0.375), (0.270, 0.490)],
    [(0.270, 0.622), (0.500, 0.628), (0.727, 0.604), (0.757, 0.578), (0.738, 0.365), (0.510, 0.285), (0.350, 0.250), (0.230, 0.440)],
    [(0.220, 0.622), (0.480, 0.606), (0.724, 0.559), (0.754, 0.533), (0.740, 0.270), (0.490, 0.180), (0.320, 0.140), (0.180, 0.400)],
    [(0.170, 0.575), (0.420, 0.535), (0.667, 0.469), (0.697, 0.443), (0.705, 0.195), (0.470, 0.115), (0.290, 0.085), (0.120, 0.330)],
    [(0.120, 0.485), (0.330, 0.435), (0.547, 0.359), (0.577, 0.333), (0.600, 0.145), (0.400, 0.085), (0.250, 0.070), (0.080, 0.270)],
    [(0.080, 0.390), (0.230, 0.345), (0.387, 0.279), (0.417, 0.253), (0.435, 0.118), (0.290, 0.075), (0.180, 0.065), (0.050, 0.220)],
    [(0.040, 0.285), (0.120, 0.255), (0.212, 0.209), (0.242, 0.183), (0.235, 0.105), (0.150, 0.075), (0.100, 0.065), (0.020, 0.170)],
])


def taper(count, middle, end):
    """Радиусы трубы, сходящей на нет у обоих концов."""
    return [end] + [middle] * (count - 2) + [end]


def body_at(y):
    return [pchip(BODY[:, 0], BODY[:, k], y) for k in range(1, 6)]


def half_ring(y, limit=0.0, count=22):
    """Половина сечения корпуса от нижней точки до верхней (или до края выреза)."""
    w, low, high, n, taper = (float(v) for v in body_at(y))
    end = math.pi / 2 if limit <= 0 else math.acos(min((limit / w) ** (n / 2), 1.0))
    theta = np.linspace(-math.pi / 2, end, count)
    c, s = np.clip(np.cos(theta), 0, None), np.sin(theta)
    x = w * c ** (2 / n)
    z = (low + high) / 2 + (high - low) / 2 * np.sign(s) * np.abs(s) ** (2 / n)
    x = x * (1 - taper * np.clip((high - z) / (high - low), 0, 1))
    x[0] = 0.0
    if limit <= 0:
        x[-1] = 0.0
    return np.stack([x, np.full(count, y), z], axis=1)


def opening_half_width(y):
    """Контур выреза кокпита: скруглён сзади, сужается вперёд."""
    back, front = OPENING
    if not back < y < front:
        return 0.0
    t = (y - back) / (front - back)
    rear = min(1.0, (1 - (1 - min(t / 0.30, 1.0)) ** 2) ** 0.5)
    nose = min(1.0, (1 - max((t - 0.30) / 0.70, 0.0) ** 2.6) ** 0.62)
    return OPENING_HALF_WIDTH * rear * nose


def build_monocoque():
    back, front = OPENING
    span = (1 - np.cos(np.linspace(0, np.pi, 25))) / 2
    ys = np.concatenate([np.linspace(NOSE_JOINT - 0.003, front + 0.04, 13),
                         (front - (front - back) * span),
                         np.linspace(back - 0.03, -0.35, 8)])
    rings = [half_ring(y, opening_half_width(y)) for y in ys]
    shell = loft("Monocoque", rings, "Livery_Primary", closed=False, caps=(False, False),
                 mirror=True, subdiv=1)
    # Закрывающая диафрагма спереди: видна в шве между носом и монококом
    ring = half_ring(NOSE_JOINT - 0.006)
    full = np.vstack([ring, (ring * (-1, 1, 1))[-2:0:-1]])
    bulkhead = make("bulkhead", full * (0.985, 1, 1), [tuple(range(len(full)))], "Carbon")
    rim = [half_ring(y, opening_half_width(y))[-1] for y in ys if back <= y <= front]
    rim = np.array(rim)
    loop = np.vstack([rim, (rim * (-1, 1, 1))[-2:0:-1]])
    return shell, bulkhead, loop


def build_cockpit(loop):
    """Ванна кокпита, мягкая окантовка, подголовник и приборная панель."""
    middle = np.array([0.0, 0.62, 0.0])
    tub_rings = []
    for scale, drop in ((1.02, 0.004), (0.985, -0.012), (0.95, -0.10), (0.90, -0.30), (0.78, -0.42)):
        ring = loop.copy()
        ring[:, :2] = middle[:2] + (ring[:, :2] - middle[:2]) * scale
        ring[:, 2] = loop[:, 2] + drop
        tub_rings.append(ring)
    parts = [loft("tub", tub_rings, "Carbon", caps=(False, True))]
    # Окантовка: сзади толще и выше, это подголовник
    pad = catmull(loop, 72, closed=True)
    back = np.clip((0.62 - pad[:, 1]) / 0.36, 0, 1)
    pad[:, 2] += 0.004 + 0.030 * back
    radii = np.stack([0.014 + 0.020 * back, 0.012 + 0.026 * back], axis=1)
    parts.append(tube("surround", pad, radii, "Rubber", sides=10, closed=True))
    rest = [np.array([(x * s, 0.285 + 0.07 * (1 - s) + 0.035 * abs(x) / 0.15, 0.56 + z * s)
                      for x, z in rounded([(-.15, 0), (.15, 0), (.12, .16), (-.12, .16)], .05)])
            for s in (0.8, 1.0)]
    rest = [rest[1] - (0, 0.10, 0), rest[1], rest[0]]
    parts.append(loft("headrest", rest, "Rubber"))
    # Панель приборов под передним срезом
    dash = plate("dash", rounded([(-.13, .47), (.13, .47), (.115, .625), (-.115, .625)], .03),
                 0.03, "Carbon", axis="Y", offset=0.985, edge=0.004)
    parts.append(dash)
    for i, x in enumerate((-0.07, 0.0, 0.07)):
        parts.append(cylinder(f"gauge{i}", (x, 0.972, 0.575), (x, 0.964, 0.575), 0.019, "Steel",
                              20, 0.002))
    for x in (-0.08, -0.05, 0.05, 0.08):
        parts.append(cylinder("switch", (x, 0.972, 0.52), (x, 0.955, 0.52), 0.005, "Accent", 8))
    return join(parts, "Cockpit")


def build_windscreen():
    """Низкий прозрачный дефлектор перед кокпитом."""
    rings = []
    for lift in (0.0, 0.5, 1.0):
        arc = []
        for a in np.linspace(-1.0, 1.0, 15):
            x = 0.155 * math.sin(a * 1.25) * (1 - 0.06 * lift)
            y = 0.97 + 0.17 * math.cos(a * 1.25) - 0.045 * lift
            arc.append((x, y, 0.640 + 0.062 * lift - 0.012 * abs(a)))
        rings.append(arc)
    return loft("Windscreen", rings, "Glass", closed=False, caps=(False, False))


def build_seat():
    """Анатомическое сиденье: профиль спинки и подушки с боковой поддержкой."""
    spine = catmull([(0.36, 0.60), (0.40, 0.45), (0.47, 0.32), (0.58, 0.265), (0.72, 0.285),
                     (0.86, 0.335)], 20)
    rings = []
    for i, (y, z) in enumerate(spine):
        t = i / (len(spine) - 1)
        width = 0.155 + 0.02 * math.sin(math.pi * t)
        wall = 0.085 * math.sin(math.pi * min(t * 1.1 + 0.08, 1)) + 0.015
        lean = 1 - t
        ring = []
        for u in np.linspace(-1, 1, 17):
            side = abs(u) ** 3.2
            ring.append((width * u, y + wall * side * lean * 0.9, z + wall * side * (0.35 + 0.65 * t)))
        rings.append(ring)
    seat = loft("Seat", rings, "Rubber", closed=False, caps=(False, False))
    mod = seat.modifiers.new("Thickness", "SOLIDIFY")
    mod.thickness = 0.014
    subdivide(seat, 1)
    belts = []
    for x in (-0.055, 0.055):
        belts.append(tube("belt", [(x, 0.392, 0.60), (x, 0.425, 0.45), (x * .9, 0.500, 0.335),
                                   (x * .6, 0.60, 0.288)], (0.018, 0.0025), "Accent", sides=8,
                          samples=16, up=(0, 0.6, 0.8)))
    belts.append(cylinder("buckle", (0, 0.61, 0.285), (0, 0.615, 0.302), 0.022, "Steel", 16, 0.003))
    return join([seat] + belts, "Seat")


def build_steering():
    """Прямоугольный гоночный руль с рукоятками, экраном и кнопками."""
    face = rounded([(-.085, -.045), (.085, -.045), (.10, .02), (.075, .058), (-.075, .058),
                    (-.10, .02)], .02)
    parts = [plate("body", [(x, z + .555) for x, z in face], 0.022, "Carbon", axis="Y", offset=.86)]
    for side in (-1, 1):
        parts.append(tube("grip", [(side * .092, .858, .605), (side * .125, .850, .590),
                                   (side * .130, .848, .545), (side * .105, .852, .500)],
                          (.014, .016), "Rubber", samples=16, up=(0, 1, 0)))
        parts.append(plate("paddle", rounded([(side * .06, .53), (side * .115, .535),
                                              (side * .115, .58), (side * .06, .575)], .01),
                           .003, "Steel", axis="Y", offset=.885, edge=.001))
    parts.append(plate("screen", rounded([(-.048, .558), (.048, .558), (.048, .600), (-.048, .600)],
                                         .006), .004, "Glass", axis="Y", offset=.848, edge=.001))
    for i in range(8):
        x = (-.075, -.055, .055, .075)[i % 4]
        z = .578 if i < 4 else .537
        parts.append(cylinder("button", (x, .850, z), (x, .841, z), .0065,
                              "Accent" if i in (0, 3, 5) else "Steel", 12, .001))
    parts.append(cylinder("column", (0, .87, .555), (0, 1.0, .545), .018, "Steel", 14))
    return join(parts, "Steering")


def build_halo():
    """Три сегмента: две боковые дуги и центральная стойка."""
    side = [(.292, -.03, .570), (.312, .12, .725), (.312, .36, .805), (.290, .62, .842),
            (.215, .86, .855), (.105, .975, .857), (0, 1.0, .857)]
    right = tube("halo_r", side, (.020, .023), "Carbon", sides=14, samples=40)
    left = tube("halo_l", [(-x, y, z) for x, y, z in side], (.020, .023), "Carbon", sides=14,
                samples=40)
    pillar = tube("halo_c", [(0, .985, .858), (0, 1.06, .815), (0, 1.15, .725), (0, 1.22, .630)],
                  [(.019, .024), (.014, .030), (.013, .034), (.020, .045)], "Carbon", sides=14,
                  samples=18)
    parts = [right, left, pillar]
    # Обтекатель по верхней кромке
    top = [(x, y + .004, z + .023) for x, y, z in side[2:]]
    fairing = top + [(-x, y, z) for x, y, z in top[-2::-1]]
    parts.append(tube("fairing", fairing, taper(len(fairing), (.026, .006), (.006, .002)), "Carbon", sides=10, samples=50))
    return join(parts, "Halo")


def pod_ring(y, count=36):
    controls = np.stack([[pchip(POD_Y, POD[:, k, c], y) for c in (0, 1)] for k in range(8)])
    ring = catmull(controls, count, closed=True)
    # Входная кромка наклонена: верх вынесен вперёд
    lean = 0.42 * np.clip((y - 0.30) / 0.50, 0, 1)
    return np.stack([ring[:, 0], y + (ring[:, 1] - 0.50) * lean, ring[:, 1]], axis=1)


def shrink(ring, scale, forward):
    middle = ring.mean(axis=0)
    out = middle + (ring - middle) * scale
    out[:, 1] = ring[:, 1] + forward
    return out


def build_sidepods():
    ys = np.concatenate([[0.80, 0.785], np.linspace(0.74, -1.35, 26)])
    rings = [pod_ring(y) for y in ys]
    lip = [shrink(rings[0], 0.905, -0.006), shrink(rings[0], 0.925, 0.012),
           shrink(rings[0], 0.965, 0.016)]
    pod = loft("SidePod_R", lip + rings, "Livery_Primary", caps=(False, True), subdiv=1)
    # Воздуховод: уходит внутрь, в глубине стоит радиатор
    mouth = shrink(rings[0], 0.915, -0.004)
    duct = loft("duct", [mouth, shrink(mouth, .90, -.10), shrink(mouth, .84, -.30)], "Carbon",
                caps=(False, True))
    core = shrink(mouth, .86, -.27)
    fins = []
    for z in np.linspace(core[:, 2].min() + .015, core[:, 2].max() - .015, 13):
        level = core[:, 2] - z
        cross = [core[i, 0] + (core[(i + 1) % len(core), 0] - core[i, 0]) * level[i]
                 / (level[i] - level[(i + 1) % len(core)])
                 for i in range(len(core)) if level[i] * level[(i + 1) % len(core)] < 0]
        depth = float(core[:, 1].mean() + (z - .5) * .42)
        if len(cross) >= 2:
            fins.append(box("fin", ((min(cross) + max(cross)) / 2, depth, z),
                            (max(cross) - min(cross), .03, .004), "Steel", edge=0))
    screen = shrink(mouth, .965, -.055)
    middle_y, middle_z = screen[:, 1].mean(), screen[:, 2].mean()
    net = grille("net", screen[:, [0, 2]], lambda x, z: middle_y + (z - middle_z) * .42,
                 spacing=.020)
    intake = join([duct, net] + fins, "Intake_R")
    return pair(pod, "SidePod") + pair(intake, "Intake")


def build_floor():
    """Днище с вырезом перед задними колёсами, кромочным крылом и направляющими."""
    edge = [(1.28, .17), (1.16, .34), (1.02, .56), (.84, .715), (.55, .775), (.0, .795),
            (-.60, .795), (-.84, .765), (-.98, .640), (-1.06, .545), (-1.45, .515)]
    side = [(x, y) for y, x in edge]
    outline = side + [(-x, y) for x, y in side[::-1]]
    parts = [plate("deck", rounded(outline, .05, 4), .018, "Carbon", axis="Z", offset=.052,
                   edge=.004)]
    parts.append(plate("plank", rounded([(-.15, 1.25), (.15, 1.25), (.15, -1.45), (-.15, -1.45)],
                                        .04), .012, "Rubber", axis="Z", offset=.038, edge=.002))
    for sign in (1, -1):
        # Кромочное крыло: узкая полоса над краем
        parts.append(tube("edge", [(sign * .790, .50, .083), (sign * .818, .1, .090),
                                   (sign * .820, -.40, .092), (sign * .795, -.80, .088)],
                          taper(4, (.030, .0035), (.004, .002)), "Carbon", sides=8,
                          samples=24))
        for y in (.40, .05, -.30, -.65):
            parts.append(box("stay", (sign * .797, y, .073), (.004, .035, .034), "Carbon",
                             edge=.001))
        for i, x in enumerate((.36, .47, .58, .68)):
            y0 = 1.13 - .11 * i
            parts.append(tube("fence", [(sign * (x - .06), y0, .105), (sign * x, y0 - .14, .115),
                                        (sign * (x + .035), y0 - .34, .09)],
                              [(.002, .012), (.003, .056), (.002, .010)], "Carbon", sides=8,
                              samples=14))
    return join(parts, "Floor")


def build():
    shell, bulkhead, loop = build_monocoque()
    objects = [shell, bulkhead, build_cockpit(loop), build_windscreen(), build_seat(),
               build_steering(), build_halo(), build_floor()]
    bulkhead.name = bulkhead.data.name = "Bulkhead"
    return objects + build_sidepods()
