"""Носовой обтекатель, стойки и трёхэлементное переднее крыло."""
import numpy as np

from .common import (Surface, attach, bolt, empty, join, loft, make, pair, plate, rounded, tube,
                     wing)
from .monocoque import NOSE_JOINT, half_ring

FRONT_WING_PIVOT = (0.0, 2.70, 0.20)
TIP = 3.0


def build_nose():
    rings = []
    # Скруглённый кончик: сечение раскрывается по четверти эллипса
    for t in (0.001, 0.12, 0.35, 0.65, 0.88, 1.0):
        ring = half_ring(TIP - 0.05)
        middle = np.array([0, 0, ring[:, 2].mean()])
        ring = middle + (ring - middle) * (t, 0, t)
        ring[:, 1] = TIP - 0.05 + 0.05 * (1 - t * t) ** 0.5
        rings.append(ring)
    rings += [half_ring(y) for y in np.linspace(TIP - 0.09, NOSE_JOINT + 0.003, 22)]
    shell = loft("NoseCone", rings, "Livery_Primary", closed=False, caps=(False, False),
                 mirror=True, subdiv=1)
    return shell


def build_pylons():
    """Две стойки выходят из носа вперёд и держат основную плоскость крыла."""
    strut = tube("pylon", [(.062, 2.80, .262), (.068, 2.92, .215), (.074, 3.02, .172),
                           (.078, 3.07, .135)],
                 [(.008, .060), (.008, .055), (.007, .050), (.006, .045)], "Carbon", sides=14,
                 samples=16, up=(0, .75, .66))
    return pair(strut, "Nose_Wing")


def build_front_wing():
    pivot = empty("FrontWing", FRONT_WING_PIVOT)
    main = wing("FrontWing_Main", [
        (-.965, 2.960, .150, .200, 7, .05), (-.70, 3.040, .128, .230, 6, .07),
        (-.35, 3.120, .112, .255, 5, .08), (0, 3.165, .132, .265, 3, .04),
        (.35, 3.120, .112, .255, 5, .08), (.70, 3.040, .128, .230, 6, .07),
        (.965, 2.960, .150, .200, 7, .05)], "Carbon", samples=61, points=16)

    def flap(name, stations):
        right = wing(name, stations, "Carbon", samples=34, points=14, mirror=True)
        return right

    flap1 = flap("FrontWing_Flap1", [
        (.075, 2.945, .168, .150, 13, .06), (.35, 2.885, .150, .168, 20, .10),
        (.70, 2.828, .166, .162, 22, .10), (.965, 2.775, .186, .135, 16, .06)])
    flap2 = flap("FrontWing_Flap2", [
        (.085, 2.812, .222, .125, 20, .06), (.35, 2.742, .212, .150, 33, .10),
        (.70, 2.690, .232, .145, 36, .10), (.965, 2.655, .238, .110, 25, .06)])
    outline = catmull_outline()
    end = plate("EndPlate_R", outline, .010, "Livery_Primary", offset=.972, edge=.0035, segments=3,
                warp=lambda y, z: .16 * max(2.86 - y, 0) ** 1.5)
    ends = pair(end, "EndPlate")
    foot = plate("foot", rounded([(.935, 2.985), (1.0, 2.90), (1.0, 2.60), (.955, 2.56),
                                  (.93, 2.75)], .03), .006, "Carbon", axis="Z", offset=.078,
                 edge=.002)
    canard = wing("canard", [(.977, 2.85, .205, .16, 16, .08), (1.0, 2.80, .215, .09, 20, .08)],
                  "Carbon", samples=8, points=10)
    details = pair(join([foot, canard], "foot"), "FrontWing_Foot")
    # Кронштейны между элементами
    brackets = []
    for x, y0, z0 in ((.30, 2.895, .152), (.62, 2.842, .160), (.30, 2.755, .213),
                      (.62, 2.705, .226)):
        for sign in (1, -1):
            brackets.append(plate("bracket", rounded([(y0 + .055, z0 - .012), (y0 - .045, z0 + .006),
                                                      (y0 - .045, z0 + .040), (y0 + .03, z0 + .02)],
                                                     .012), .004, "Steel", offset=sign * x,
                                  edge=.001))
    bolts = []
    skin = Surface([main, flap1, flap2])
    for x in (-.86, -.62, -.30, .30, .62, .86):
        for y in ((2.90, 2.80) if abs(x) < .5 else (2.86, 2.74)):
            try:
                p, n = skin.hit((x + .012, y, 1.0), (0, 0, -1))
            except RuntimeError:
                continue
            bolts.append(bolt("b", p, n, .005))
    sides = Surface(ends)
    for y, z in ((2.90, .13), (2.80, .15), (2.72, .19), (2.64, .22), (2.64, .13)):
        for sign in (1, -1):
            p, n = sides.hit((sign * 1.4, y, z), (-sign, 0, 0))
            bolts.append(bolt("b", p, n, .0055))
    fixings = join(brackets + bolts, "FrontWing_Fixings")
    children = [main, flap1, flap2, fixings] + ends + details
    attach(children, pivot)
    return [pivot] + children


def catmull_outline():
    return rounded([(2.995, .070), (2.995, .150), (2.90, .225), (2.74, .300), (2.585, .335),
                    (2.560, .300), (2.575, .070)], .035, 6)


def build():
    return [build_nose()] + build_pylons() + build_front_wing()
