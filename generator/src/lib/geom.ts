// Geometry helpers shared by every family. They mirror the builder helpers of the FreeCAD scripts (cyl, box, polygon,
// hexagon, house, fillet, profile/extrude in wall_clamp.py and accessories.py build()) and keep each FreeCAD primitive's
// placement convention, so a ported part reads like its original. Raw OCCT appears only where replicad has no
// wrapper (torus, fuzzy fuse, tight bounding box, validity, topology counts, volume, line probes).
//
// replicad gotcha: translate / rotate / mirror delete their receiver. Clone a shape before reusing it.
import { Plane, cast, draw, getOC, makeBox, makeCylinder, makeLine, makeSphere, measureDistanceBetween } from 'replicad';
import type { AnyShape, Edge, Shape3D } from 'replicad';

export type V2 = [number, number];
export type V3 = [number, number, number];
export type Segment = [V2, V2] | [V2, V2, V2];   // line, or three-point arc (start, middle, end)

export const add = (a: V3, b: V3): V3 => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
export const sub = (a: V3, b: V3): V3 => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
export const mul = (a: V3, k: number): V3 => [a[0] * k, a[1] * k, a[2] * k];
export const dot = (a: V3, b: V3) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
export const norm = (a: V3) => Math.hypot(a[0], a[1], a[2]);
const cross = (a: V3, b: V3): V3 => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
export const rad = (deg: number) => (deg * Math.PI) / 180;
const Y: V3 = [0, 1, 0];
export const Z: V3 = [0, 0, 1];

/** FreeCAD profile() placement: local (a, b) -> xyz + a u + b v; the sketch normal (extrusion direction) is u x v. */
export const profilePlane = (xyz: V3, u: V3, v: V3) => new Plane(xyz, u, cross(u, v));

/** A closed loop of lines and three-point arcs (FreeCAD profile segments); a final straight edge is drawn by close(). */
export function loop(segments: Segment[]) {
  let pen = draw(segments[0][0]);
  segments.forEach((s, i) => {
    if (s.length === 3) pen = pen.threePointsArcTo(s[2], s[1]);
    else if (i < segments.length - 1) pen = pen.lineTo(s[1]);
  });
  return pen.close();
}

/** FreeCAD extrude(profile(...)): the closed profile on the plane (xyz, u, v), extruded `length` along u x v. */
export function extrudeProfile(segments: Segment[], xyz: V3, u: V3, v: V3, length: number): Shape3D {
  return loop(segments).sketchOnPlane(profilePlane(xyz, u, v)).extrude(length) as Shape3D;
}

/** FreeCAD polygon(): a closed polyline profile extruded along its sketch normal. */
export function polygon(points: V2[], xyz: V3, u: V3, v: V3, length: number): Shape3D {
  return extrudeProfile(points.map((p, i) => [p, points[(i + 1) % points.length]]), xyz, u, v, length);
}

/** Part::Cylinder: base at xyz, axis along `direction`. */
export const cyl = (r: number, h: number, xyz: V3, direction: V3 = Y): Shape3D => makeCylinder(r, h, xyz, direction);

/** Part::Box: dims (x, y, z) from the corner xyz. */
export const box = (dims: V3, xyz: V3): Shape3D => makeBox(xyz, add(xyz, dims));

export const sphere = (r: number, centre: V3): Shape3D => makeSphere(r).translate(centre);

/** Part::Torus (full ring, axis +z) at height z: raw OCCT, replicad has no torus maker. */
export function torus(r1: number, r2: number, z: number): Shape3D {
  const oc = getOC();
  const ax = new oc.gp_Ax2(new oc.gp_Pnt(0, 0, z), new oc.gp_Dir(0, 0, 1));
  const maker = new oc.BRepPrimAPI_MakeTorus(ax, r1, r2);
  const shape = cast(maker.Shape()) as Shape3D;
  maker.delete(); ax.delete();
  return shape;
}

/** The cone's half profile (radius, height): a trapezoid, or a triangle when either radius is 0 (an apex). */
const coneProfile = (r1: number, r2: number, h: number): V2[] =>
  r1 > 0 && r2 > 0 ? [[0, 0], [r1, 0], [r2, h], [0, h]] : r1 > 0 ? [[0, 0], [r1, 0], [0, h]] : [[0, 0], [r2, h], [0, h]];

/** Part::Cone along +y: radius r1 at base y, r2 at base y + h. The OCCT build in replicad-opencascadejs has no
 *  BRepPrimAPI_MakeCone, so the trapezoid (triangle when r1 or r2 = 0) is revolved; OCCT makes that a true conical face. */
export function coneY(r1: number, r2: number, h: number, base: V3): Shape3D {
  const pts = coneProfile(r1, r2, h);
  const sk = loop(pts.map((p, i) => [p, pts[(i + 1) % pts.length]]))
    .sketchOnPlane(profilePlane(base, [1, 0, 0], [0, 1, 0]));
  return sk.revolve([0, 1, 0], { origin: base }) as Shape3D;
}

/** Part::Cone along +z (as coneY, in the x-z plane). */
export function coneZ(r1: number, r2: number, h: number, base: V3): Shape3D {
  const pts = coneProfile(r1, r2, h);
  const sk = loop(pts.map((p, i) => [p, pts[(i + 1) % pts.length]]))
    .sketchOnPlane(profilePlane(base, [1, 0, 0], [0, 0, 1]));
  return sk.revolve([0, 0, 1], { origin: base }) as Shape3D;
}

/** FreeCAD hexagon(): Part::Prism along +y from xyz, flats facing +-x (vertices at +-z), across flats `af`. */
export function hexagon(af: number, length: number, xyz: V3): Shape3D {
  const rc = af / Math.sqrt(3);
  const pts: V2[] = [30, 90, 150, 210, 270, 330].map((deg) => [rc * Math.sin(rad(deg)), rc * Math.cos(rad(deg))]);
  return polygon(pts, xyz, [0, 0, 1], [1, 0, 0], length);   // plane (u = +z, v = +x): normal +y
}

/** FreeCAD hexagon(..., direction=(0, 0, 1), angle=0): Part::Prism along +z from xyz, vertices at +-x (flats +-y). */
export function hexagonZ(af: number, length: number, xyz: V3): Shape3D {
  const rc = af / Math.sqrt(3);
  const pts: V2[] = [0, 60, 120, 180, 240, 300].map((deg) => [rc * Math.cos(rad(deg)), rc * Math.sin(rad(deg))]);
  return polygon(pts, xyz, [1, 0, 0], [0, 1, 0], length);   // plane (u = +x, v = +y): normal +z
}

/** FreeCAD house(): round lower 270 degrees, tangent 45-degree roof (+z); the solid spans y from xyz.y to
 *  xyz.y + length (the sketch normal is -y, so it starts at the far end). */
export function house(radius: number, length: number, xyz: V3): Shape3D {
  const q = radius / Math.SQRT2;
  const segs: Segment[] = [[[-q, q], [0, -radius], [q, q]], [[q, q], [0, radius * Math.SQRT2]],
    [[0, radius * Math.SQRT2], [-q, q]]];
  return extrudeProfile(segs, add(xyz, [0, length, 0]), [1, 0, 0], [0, 0, 1], length);
}

export interface Bounds { xMin: number; yMin: number; zMin: number; xMax: number; yMax: number; zMax: number;
  xLen: number; yLen: number; zLen: number }

export function bounds(shape: AnyShape, optimal = false): Bounds {
  let lo: number[], hi: number[];
  if (optimal) {
    const oc = getOC();
    const b = new oc.Bnd_Box();
    oc.BRepBndLib.AddOptimal(shape.wrapped, b, false, false);
    const mn = b.CornerMin(), mx = b.CornerMax();
    lo = [mn.X(), mn.Y(), mn.Z()]; hi = [mx.X(), mx.Y(), mx.Z()];
    mn.delete(); mx.delete(); b.delete();
  } else {
    [lo, hi] = shape.boundingBox.bounds;
  }
  return { xMin: lo[0], yMin: lo[1], zMin: lo[2], xMax: hi[0], yMax: hi[1], zMax: hi[2],
    xLen: hi[0] - lo[0], yLen: hi[1] - lo[1], zLen: hi[2] - lo[2] };
}

/** FreeCAD fillet(): fillet every edge whose bounding box passes `predicate` (Part::Fillet, as replicad). Throws if no
 *  edge is selected or the result is invalid: a fillet that silently fails must fail the build. */
export function filletWhere(shape: Shape3D, radius: number, predicate: (b: Bounds) => boolean, label: string): Shape3D {
  let count = 0;
  const out = shape.fillet((edge: Edge) => (predicate(bounds(edge)) ? (count++, radius) : null));
  if (!count) throw new Error(`${label}: no edge selected`);
  if (!isValid(out)) throw new Error(`${label}: fillet produced an invalid shape`);
  return out;
}

/** Part::Chamfer with equal distances on every edge whose bounding box passes `predicate`; throws like filletWhere. */
export function chamferWhere(shape: Shape3D, distance: number, predicate: (b: Bounds) => boolean, label: string): Shape3D {
  let count = 0;
  const out = shape.chamfer((edge: Edge) => (predicate(bounds(edge)) ? (count++, distance) : null));
  if (!count) throw new Error(`${label}: no edge selected`);
  if (!isValid(out)) throw new Error(`${label}: chamfer produced an invalid shape`);
  return out;
}

export function fuseAll(shapes: Shape3D[], simplify = true): Shape3D {
  return shapes.slice(1).reduce((acc, s) => acc.fuse(s, { simplify }), shapes[0]);
}

/** One Boolean operation with many tools (FreeCAD's multiFuse / a cut by a fused tool list), then the same cleanup as
 *  replicad's own fuse and cut (`simplify`: SimplifyResult(true, true, 1e-3)). OCCT runs the general fuse once instead
 *  of once per tool: the rail pieces fuse up to five band supports, webs and coves. Throws on an OCCT error. */
export function booleanMany(kind: 'fuse' | 'cut', base: Shape3D, tools: Shape3D[], simplify = true): Shape3D {
  if (!tools.length) return base.clone();
  const oc = getOC();
  const args = new oc.NCollection_List_TopoDS_Shape(), list = new oc.NCollection_List_TopoDS_Shape();
  args.Append(base.wrapped);
  for (const t of tools) list.Append(t.wrapped);
  const op = kind === 'fuse' ? new oc.BRepAlgoAPI_Fuse() : new oc.BRepAlgoAPI_Cut();
  op.SetArguments(args); op.SetTools(list);
  op.Build();
  if (op.HasErrors() || !op.IsDone()) { op.delete(); throw new Error(`${kind} of ${tools.length} tools failed`); }
  if (simplify) op.SimplifyResult(true, true, 1e-3);
  const out = cast(op.Shape()) as Shape3D;
  op.delete(); args.delete(); list.delete();
  return out;
}

/** Sequential fuse with a fuzzy tolerance and no simplify: raw OCCT, as replicad's fuse has no fuzzy option. */
export function fuzzyFuseAll(shapes: Shape3D[], fuzzy: number): Shape3D {
  const oc = getOC();
  let acc = shapes[0].wrapped;
  for (const s of shapes.slice(1)) {
    const args = new oc.NCollection_List_TopoDS_Shape(), tools = new oc.NCollection_List_TopoDS_Shape();
    args.Append(acc); tools.Append(s.wrapped);
    const b = new oc.BRepAlgoAPI_Fuse();
    b.SetArguments(args); b.SetTools(tools); b.SetFuzzyValue(fuzzy);
    b.Build();
    if (b.HasErrors()) throw new Error('fuzzy fuse failed');
    acc = b.Shape();
  }
  return cast(acc) as Shape3D;
}

export function isValid(shape: AnyShape): boolean {
  const oc = getOC();
  const an = new oc.BRepCheck_Analyzer(shape.wrapped, true, false);
  const ok = an.IsValid();
  an.delete();
  return ok;
}

/** The solids of a shape (a compound of crops, a coupon plate), each its own replicad Solid. */
export function solidsOf(shape: AnyShape): Shape3D[] {
  const oc = getOC();
  const ex = new oc.TopExp_Explorer(shape.wrapped, oc.TopAbs_ShapeEnum.TopAbs_SOLID, oc.TopAbs_ShapeEnum.TopAbs_SHAPE);
  const out: Shape3D[] = [];
  for (; ex.More(); ex.Next()) out.push(cast(oc.TopoDS.Solid(ex.Current())) as Shape3D);
  ex.delete();
  return out;
}

export function countTopo(shape: AnyShape, kind: 'SOLID' | 'SHELL' | 'FACE' | 'EDGE'): number {
  const oc = getOC();
  const ex = new oc.TopExp_Explorer(shape.wrapped, oc.TopAbs_ShapeEnum[`TopAbs_${kind}`], oc.TopAbs_ShapeEnum.TopAbs_SHAPE);
  let n = 0;
  for (; ex.More(); ex.Next()) n++;
  ex.delete();
  return n;
}

export function volumeArea(shape: AnyShape): { volume: number; area: number } {
  const oc = getOC();
  const v = new oc.GProp_GProps(), s = new oc.GProp_GProps();
  oc.BRepGProp.VolumeProperties(shape.wrapped, v, false, false, false);
  oc.BRepGProp.SurfaceProperties(shape.wrapped, s, false, false);
  const out = { volume: v.Mass(), area: s.Mass() };
  v.delete(); s.delete();
  return out;
}

export const volume = (shape: AnyShape) => volumeArea(shape).volume;

/** The volume by adaptive Gauss integration to relative error `eps` per face. OCCT's default (volumeArea) uses a
 *  fixed Gauss rule, which is off by up to ~0.2 mm³ on the trimmed torus faces of the wood-grip ribs (Ø25: +0.194
 *  against the analytic volume; adaptive: 0.0000, error estimate 3e-10). Use it where a volume is compared tightly. */
export function preciseVolume(shape: AnyShape, eps = 1e-4): number {
  const oc = getOC();
  const v = new oc.GProp_GProps();
  const err = oc.BRepGProp.VolumeProperties(shape.wrapped, v, eps, false, false);
  const out = v.Mass();
  v.delete();
  if (!(err >= 0 && err < 1e-3)) throw new Error(`adaptive volume did not converge (error estimate ${err})`);
  return out;
}

/** Volume of the intersection of two solids (0 when they do not overlap). Clones, so both inputs stay usable. */
export function overlap(a: Shape3D, b: Shape3D): number {
  return volume(a.clone().intersect(b.clone()));
}

/** Minimum distance between two shapes (0 if they touch or overlap). */
export const distance = (a: AnyShape, b: AnyShape) => measureDistanceBetween(a, b);

/** The material of `shape` on the segment from -> to, as [start, end] distances from `from`, sorted. */
export function intervals(shape: Shape3D, from: V3, to: V3): [number, number][] {
  const oc = getOC();
  const dir = sub(to, from), len = norm(dir), u = mul(dir, 1 / len);
  const line = makeLine(from, to);
  const op = new oc.BRepAlgoAPI_Common(shape.wrapped, line.wrapped);
  const out: [number, number][] = [];
  if (!op.HasErrors()) {
    for (const e of (cast(op.Shape()) as Shape3D).edges) {
      const a = dot(sub(e.startPoint.toTuple() as V3, from), u), b = dot(sub(e.endPoint.toTuple() as V3, from), u);
      out.push([Math.min(a, b), Math.max(a, b)]);
    }
  }
  op.delete(); line.delete();
  return out.sort((p, q) => p[0] - q[0]);
}

/** Distance from `origin` to the first material along `direction` (0 if origin is inside material, `reach` if
 *  nothing is hit), as the FreeCAD checks' ray(). */
export function ray(shape: Shape3D, origin: V3, direction: V3, reach = 30): number {
  const u = mul(direction, 1 / norm(direction));
  const hits = intervals(shape, origin, add(origin, mul(u, reach)));
  return hits.length ? Math.max(0, hits[0][0]) : reach;
}

/** A translated copy (the input is kept). */
export const moved = (shape: Shape3D, by: V3): Shape3D => shape.clone().translate(by);
