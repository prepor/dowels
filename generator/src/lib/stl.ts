// Binary STL from replicad's mesh(), without the zero-area triangles. replicad's own blobSTL (OCCT StlAPI_Writer)
// keeps a triangle with the apex twice at every cone apex: the six cover-rib lead-ins each gave one, and FreeCAD's
// mesh check then counts six extra non-manifold components (wall_clamp_check: 'closed manifold STL').
import type { Shape3D } from 'replicad';

export function stlBytes(shape: Shape3D, tolerance: number, angularTolerance: number, header = 'dowel generator (replicad)'):
  { bytes: Buffer; dropped: number } {
  const { vertices, triangles } = shape.mesh({ tolerance, angularTolerance });
  const v = Float32Array.from(vertices);           // the STL's own precision decides what coincides
  const keep: number[] = [];
  let dropped = 0;
  for (let t = 0; t < triangles.length; t += 3) {
    const [a, b, c] = [triangles[t], triangles[t + 1], triangles[t + 2]];
    const same = (i: number, j: number) => v[3 * i] === v[3 * j] && v[3 * i + 1] === v[3 * j + 1] && v[3 * i + 2] === v[3 * j + 2];
    if (same(a, b) || same(b, c) || same(a, c)) dropped++;
    else keep.push(a, b, c);
  }
  const n = keep.length / 3;
  const out = Buffer.alloc(84 + 50 * n);
  out.write(header.slice(0, 80), 0, 'ascii');
  out.writeUInt32LE(n, 80);
  for (let k = 0; k < n; k++) {
    const p = [0, 1, 2].map((j) => [0, 1, 2].map((d) => v[3 * keep[3 * k + j] + d]));
    const u = p[1].map((x, d) => x - p[0][d]), w = p[2].map((x, d) => x - p[0][d]);
    const nx = u[1] * w[2] - u[2] * w[1], ny = u[2] * w[0] - u[0] * w[2], nz = u[0] * w[1] - u[1] * w[0];
    const len = Math.hypot(nx, ny, nz) || 1;
    const o = 84 + 50 * k;
    [nx / len, ny / len, nz / len, ...p.flat()].forEach((x, i) => out.writeFloatLE(x, o + 4 * i));
  }
  return { bytes: out, dropped };
}
