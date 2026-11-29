// The rod, the wall and the clamp saddle that every rod clamp shares (band support and front, hook clamp rear and
// front, and the rail pieces, which fuse the band support whole). Every number here is a function of the rod
// diameter D; 22 reproduces the FreeCAD numbers exactly. Nothing is scaled: each value has its own rule.
//
// Coordinates: clamp-local, as the FreeCAD scripts. Rod axis x = y = 0, along z; clamp centre z = 0; the wall at
// y = WALL_Y; +y into the room. "Y" in comments is the distance from the wall (Y = y - WALL_Y).
//
// Rule kinds, tagged on every value:
//   [explicit]   the FreeCAD code writes the relation (e.g. AXIS_Y = WALL_GAP + D / 2).
//   [commented]  a FreeCAD literal whose comment ties it to the rod (e.g. the bore "0.15 clear of the rod").
//   [inferred]   a FreeCAD literal with no stated relation that must move with the rod or the part breaks; the rule
//                keeps the margin it has at 22 (named in the comment).
//   [wall]       fixed from the wall (constant Y): the gap behind the rod is frozen, so anything that sits between
//                rod and wall keeps its place when the rod changes.
//   [axis]       fixed from the rod axis (constant y).
// Sources: scripts/params.py (PP), scripts/accessories.py (ACC, its P dict), scripts/wall_clamp.py (W).

export const ROD_D_DEFAULT = 22;
/** Presets offered next to the slider: 3/4", Andrey's rods (verified against FreeCAD), 7/8", 1". */
export const ROD_PRESETS = [19.05, 22, 22.225, 25.4] as const;

export type RodFrame = ReturnType<typeof rodFrame>;

export function rodFrame(rodDiameter: number = ROD_D_DEFAULT) {
  const D = rodDiameter;
  if (!(D > 0) || !Number.isFinite(D)) throw new Error(`rod diameter must be a positive number, got ${D}`);
  const R = D / 2;

  // ---------------------------------------------------------------- the rod and the wall
  const WALL_GAP = 10.0;                     // PP.WALL_GAP: clear gap wall -> wood, frozen
  const AXIS_Y = WALL_GAP + R;               // [explicit] PP.AXIS_Y = WALL_GAP + DOWEL_R (21 at 22)
  const WALL_Y = -AXIS_Y;                    // [explicit] W.WALL_Y
  const ROD_TOL = 0.2;                       // PP.ROD_D_RANGE 21.8..22.2: +-0.2 on the nominal diameter (checks)

  // ---------------------------------------------------------------- the saddle (ACC P, duplicated in W.ACC)
  const BORE_R = R + 0.15;                   // [commented] ACC BoreRadius 11.15: the smooth saddle bore, 0.15 off the rod
  const RIB_R = 0.6;                         // ACC RibRadius: the wood-grip rib tube
  const RIB_CENTRE_R = R + 0.4;              // [commented] ACC RibCentreRadius 11.4: rib tips 0.2 into the rod (the bite)
  const RIB_TIP_R = RIB_CENTRE_R - RIB_R;    // R - 0.2
  const CROSS_RIB_Z = [-10, 0, 10];          // ACC / W.ribs(): the three torus ribs along the rod (fixed)
  const LONG_RIB_X = RIB_CENTRE_R * 0.5;     // [commented] the literal 5.7 = 11.4 sin 30: the long ribs at +-30 deg
  const LONG_RIB_Y = -RIB_CENTRE_R * Math.sqrt(3) / 2;   // [explicit] -RibCentreRadius cos 30, as both builders
  const BOLT_X = BORE_R + 5.35;              // [inferred] ACC BoltX 16.5: keeps the 3.2 web from the Ø4.3 hole to the bore
  const REAR_FRONT = -6.5;                   // [axis] ACC RearFront: the rear saddle / wall support face (the split)
  const FRONT_BACK = -5.3;                   // [axis] ACC FrontBack: the front's back face, 1.2 clamp gap
  const MOUTH_W = D + 1;                     // [inferred] the fronts' 23 mm entry: keeps its 0.5 a side over the rod
  const MOUTH_Y: [number, number] = [-6, 1]; // [axis] the entry box's y range (both fronts)
  const NUT_ROOF_Y = WALL_Y + 9.1;           // [wall] W KIT roof_y / ACC rear roof -11.9: the M4 nut's roof at Y 9.1
  const NUT_SEAT_Y = WALL_Y + 5.9;           // [wall] W.NUT_SEAT_Y: the seated 3.2 nut ends at Y 5.9

  return {
    D, R, WALL_GAP, AXIS_Y, WALL_Y, ROD_TOL, BORE_R, RIB_R, RIB_CENTRE_R, RIB_TIP_R, CROSS_RIB_Z, LONG_RIB_X,
    LONG_RIB_Y, BOLT_X, REAR_FRONT, FRONT_BACK, MOUTH_W, MOUTH_Y, NUT_ROOF_Y, NUT_SEAT_Y,
  };
}

/** Standard ISO 4762 lengths the generator may pick a clamp bolt from (M4 x 12 .. M4 x 40). */
export const M4_LENGTHS = [12, 16, 20, 25, 30, 35, 40] as const;
