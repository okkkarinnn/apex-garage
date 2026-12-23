"""Рычаги подвески, толкатели, рулевые тяги и полуоси для четырёх углов."""
import numpy as np

from .common import cylinder, join, mirrored, tube
from .wheels import WHEELS

# Точки правой стороны: внутренние крепления к корпусу и наружный шарнир у ступицы
CORNERS = {
    "F": {
        "Up": ((.120, 2.44, .385), (.155, 1.98, .470), (.700, 2.19, .455)),
        "Low": ((.125, 2.48, .255), (.165, 1.92, .262), (.700, 2.20, .215)),
        "rod": ((.655, 2.20, .240), (.115, 2.13, .440)),
        "link": ((.140, 2.33, .330), (.690, 2.33, .330)),
    },
    "R": {
        "Up": ((.120, -1.06, .435), (.085, -1.66, .390), (.640, -1.40, .505)),
        "Low": ((.170, -1.02, .200), (.110, -1.70, .205), (.640, -1.40, .225)),
        "rod": ((.600, -1.40, .480), (.150, -1.28, .240)),
        "link": ((.115, -1.60, .290), (.630, -1.56, .300)),
    },
}


def arm(name, first, second, outer):
    """Треугольный рычаг: две обтекаемые балки и шаровой шарнир."""
    parts = []
    for inner in (first, second):
        a, b = np.array(inner), np.array(outer)
        inside = a + (a - b) / np.linalg.norm(a - b) * .035
        parts.append(tube("leg", [inside, a, a * .5 + b * .5, b],
                          [(.021, .0095), (.019, .0085), (.017, .0078), (.013, .0085)], "Steel",
                          sides=16, samples=12))
        parts.append(cylinder("bush", a - (0, .020, 0), a + (0, .020, 0), .0125, "Steel", 16, .002))
    out = np.array(outer)
    parts.append(cylinder("ball", out - (0, 0, .020), out + (0, 0, .020), .017, "Steel", 18, .003))
    return join(parts, name)


def build():
    objects = []
    for axle, data in CORNERS.items():
        right = [arm(f"Wishbone_{axle}R_Up", *data["Up"]), arm(f"Wishbone_{axle}R_Low", *data["Low"])]
        right.append(tube(f"Pushrod_{axle}R", [data["rod"][0], data["rod"][1]], (.0125, .0105),
                          "Steel", sides=16))
        right.append(tube(f"TrackRod_{axle}R", [data["link"][0], data["link"][1]], (.0135, .0075),
                          "Steel", sides=16))
        center = np.array(WHEELS[f"{axle}R"][0])
        # Поворотный кулак соединяет верхний и нижний шарниры внутри обода
        up, low = np.array(data["Up"][2]), np.array(data["Low"][2])
        right.append(tube(f"Upright_{axle}R", [up, center * (0, 1, 1) + (up[0] + .012, 0, 0), low],
                          [(.018, .016), (.040, .024), (.018, .016)], "Steel", sides=14, samples=14,
                          up=(1, 0, 0)))
        if axle == "R":
            right.append(tube("Halfshaft_RR", [(.08, -1.42, .300), (.70, -1.40, .355)],
                              (.017, .017), "Steel", sides=18))
        objects += right
        objects += [mirrored(o, o.name.replace(f"{axle}R", f"{axle}L")) for o in right]
    return objects
