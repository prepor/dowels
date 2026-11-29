// Local OCCT adapters the hook and holder curves need (lofts, sections).
import { assembleWire, cast, Edge, getOC, makeFace, makeLine, makeThreePointArc } from 'replicad';
import type { Shape3D, Wire } from 'replicad';
import type { V2, V3 } from '../../lib/geom.ts';

/** Same GeomAPI_Interpolate as Part.BSplineCurve.interpolate, chord parameters and scaled end tangents. */
export function interpolate(points: V3[], first: V3, last: V3): Edge {
  const oc = getOC();
  const array = new oc.NCollection_Array1_gp_Pnt(1, points.length);
  points.forEach((p, i) => { const q = new oc.gp_Pnt(...p); array.SetValue(i + 1, q); q.delete(); });
  const pts = new oc.NCollection_HArray1_gp_Pnt(array);
  array.delete();
  const op = new oc.GeomAPI_Interpolate(pts, false, 1e-6);
  const a = new oc.gp_Vec(...first), b = new oc.gp_Vec(...last);
  op.Load(a, b, true); op.Perform();
  if (!op.IsDone()) throw new Error('B-spline interpolation failed');
  const curve = op.Curve(), maker = new oc.BRepBuilderAPI_MakeEdge(curve);
  const result = new Edge(maker.Edge());
  maker.delete(); curve.delete(); op.delete(); a.delete(); b.delete(); pts.delete();
  return result;
}

export function prism(wire: Wire, direction: V3): Shape3D {
  const oc = getOC(), face = makeFace(wire), v = new oc.gp_Vec(...direction);
  const op = new oc.BRepPrimAPI_MakePrism(face.wrapped, v, true, true);
  const s = cast(op.Shape()) as Shape3D;
  op.delete(); v.delete(); face.delete(); return s;
}

export function revolve(wire: Wire, origin: V3, degrees: number): Shape3D {
  const oc = getOC(), face = makeFace(wire), p = new oc.gp_Pnt(...origin), d = new oc.gp_Dir(0, 0, 1);
  const axis = new oc.gp_Ax1(p, d), op = new oc.BRepPrimAPI_MakeRevol(face.wrapped, axis, degrees * Math.PI / 180, true);
  const s = cast(op.Shape()) as Shape3D;
  op.delete(); axis.delete(); p.delete(); d.delete(); face.delete(); return s;
}

export function loft(wires: Wire[]): Shape3D {
  const oc = getOC(), op = new oc.BRepOffsetAPI_ThruSections(true, false, 1e-6);
  // Loft settings: max degree 5, compatibility enabled.
  op.SetMaxDegree(5); wires.forEach(w => op.AddWire(w.wrapped)); op.Build();
  const s = cast(op.Shape()) as Shape3D; op.delete(); return s;
}

export const wirePolygon = (p: V3[]) => assembleWire(p.map((v, i) => makeLine(v, p[(i + 1) % p.length])));
export const arc2 = (c: V2, r: number, a: number, b: number, z = 0): Edge => {
  const at = (t: number): V3 => [c[0] + r * Math.cos(t), c[1] + r * Math.sin(t), z];
  return makeThreePointArc(at(a), at((a + b) / 2), at(b));
};
