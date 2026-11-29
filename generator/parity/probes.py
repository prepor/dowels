"""Probes for functional dimensions, run the same way on the FreeCAD and the replicad solid (FreeCAD's Python).

Each per-family module (dims_<family>.py) lists, per part code, a function shape, datums -> {name: value}: rays from
known axes, cylinder radii, plane positions, the shared nut-pocket check. The datums (ray origins) come from the
generator's build.json, so a probe lands on the same spot in both models; the measured values are compared.
"""
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]              # Dowel Wall Storage
sys.path.insert(0, '/Applications/FreeCAD.app/Contents/Resources/lib')
sys.path.insert(0, str(ROOT / 'scripts'))
import FreeCAD as A  # noqa: E402
import Part  # noqa: E402
import nut_pocket as NP  # noqa: E402,F401  (re-exported for the dims modules)

V = A.Vector


def ray(shape, origin, direction, reach=30.0):
    """Distance from origin to the first material along direction (0 if origin is inside material, reach if none)."""
    o, d = V(*origin), V(*direction).normalize()
    hit = Part.makeLine(o, o + d * reach).common(shape)
    return min(((v.Point - o).Length for v in hit.Vertexes), default=reach)


def intervals(shape, start, end):
    """The material on the segment start -> end, as sorted [from, to] distances from start."""
    o, e = V(*start), V(*end)
    d = (e - o).normalize()
    hit = Part.makeLine(o, e).common(shape)
    return sorted([sorted([(ed.Vertexes[0].Point - o).dot(d), (ed.Vertexes[-1].Point - o).dot(d)]) for ed in hit.Edges])


def xz(angle):
    a = math.radians(angle)
    return (math.cos(a), 0, math.sin(a))


def xy(angle):
    a = math.radians(angle)
    return (math.cos(a), math.sin(a), 0)


def cylinders(shape, axis, tol=1e-6):
    """(radius, centre x, y, z) of the cylindrical faces whose axis is parallel to `axis`."""
    out = []
    for f in shape.Faces:
        s = f.Surface
        if isinstance(s, Part.Cylinder) and abs(abs(s.Axis.dot(V(*axis))) - 1) < tol:
            out.append((round(s.Radius, 6), round(s.Center.x, 6), round(s.Center.y, 6), round(s.Center.z, 6)))
    return sorted(set(out))


def axis_radii(shape, axis=(0, 0, 1)):
    """Radii of the cylinders coaxial with the z axis through the origin (the rod seat)."""
    return sorted({c[0] for c in cylinders(shape, axis) if abs(c[1]) < 1e-6 and abs(c[2]) < 1e-6})


def plane_y(shape, near, normal_y, xz_radius=6.0):
    """y of the planar faces with normal +-y near the x-z point `near`."""
    ys = []
    for f in shape.Faces:
        if isinstance(f.Surface, Part.Plane) and f.BoundBox.YLength < 1e-7 \
                and math.hypot(f.CenterOfMass.x - near[0], f.CenterOfMass.z - near[1]) < xz_radius \
                and f.normalAt(*f.Surface.parameter(f.CenterOfMass)).y * normal_y > .999:
            ys.append(round(f.BoundBox.YMin, 6))
    return sorted(set(ys))


def hole_spacing(s, y, bolt_x):
    """Centre-to-centre of the two bolt holes at y: each centre from the +-x ray pair inside the hole."""
    cs = []
    for x in (-bolt_x, bolt_x):
        r_plus, r_minus = ray(s, (x, y, 0), (1, 0, 0)), ray(s, (x, y, 0), (-1, 0, 0))
        cs.append(x + (r_plus - r_minus) / 2)
    return cs[1] - cs[0]


def width(shape, start, end):
    """Total length of material on the segment."""
    return sum(b - a for a, b in intervals(shape, start, end))


def plug_dims(s, x, y_mid, recess_r):
    """A cover plug at bolt x: rib tip radii from outside (0 / 180 / 270 deg), their crush in the Ø(2 recess_r)
    recess, the core radius at -45 deg."""
    tips = []
    for angle in (0, 180, 270):
        d = xz(angle)
        tips.append(6 - ray(s, (x + 6 * d[0], y_mid, 6 * d[2]), (-d[0], 0, -d[2]), 6))
    c = (math.cos(math.radians(-45)), math.sin(math.radians(-45)))
    core = 6 - ray(s, (x + 6 * c[0], y_mid, 6 * c[1]), (-c[0], 0, -c[1]), 6)
    return dict(rib_tip_r=tips, rib_crush=[t - recess_r for t in tips], core_r_az_m45=core)
