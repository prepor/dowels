// Every number of frame A (the screw-through-the-rod frame: end and middle supports, the end cap, the cover dot, the
// counterbore depth ring), as a function of the rod diameter D. Source: scripts/params.py (PP) and scripts/build.py
// (FB). D = 22 reproduces FreeCAD exactly. Rule tags as in src/lib/rod.ts; [z] = along the rod, fixed (the rows,
// the end-grain distance, the cap length do not depend on the rod's diameter).
//
// Coordinates: FB's part frames. The wall at y = 0, +y into the room, the rod axis at x = 0, y = AXIS_Y, along z;
// each support's local z (END: 0 = the ledge's outer face, negative toward the wood; MIDDLE: 0 = the screw axis).
import { rodFrame } from '../../lib/rod.ts';
import { capEdgeRunout } from '../../lib/features/capEdge.ts';

export type FrameParams = ReturnType<typeof frameParams>;

/** The frame's SPAX: pan head 5 x 70 (PP), the 5 x 60 PP allows "only if the fixture is <= 25 mm". */
export const FRAME_SCREWS = [60, 70] as const;

export function frameParams(rodDiameter = 22) {
  const r = rodFrame(rodDiameter);
  const { D, R } = r;
  const AXIS_Y = r.AXIS_Y;                        // [explicit] PP.AXIS_Y = WALL_GAP + DOWEL_R (21 at 22)

  // ---------------------------------------------------------------- the support section (PP: design choices)
  const SPINE_W = D - 4;                          // [inferred] PP.SPINE_W 18: the hidden support stays 2 a side inside
  //                                                 the rod's silhouette (a fixed 18 is as wide as a Ø18 rod)
  const HW = SPINE_W / 2;
  const SPINE_BLOCK_Y = AXIS_Y;                   // [explicit] PP: blank depth before the cradle is cut
  const CRADLE_R = R + 0.4;                       // [commented] PP.CRADLE_R 11.4: "relieved cradle; 0.4 mm off the wood"
  const LAND_ANGLE = 30.0, LAND_W = 1.6;          // PP: two flat lands at +-30 deg from -y, 1.6 wide (fixed)
  const LAND_R = R;                               // [explicit] PP.LAND_R = DOWEL_R: tangent to the true rod
  const SUPPORT_BACK_Y = 0.5;                     // [wall] PP: the flat wall face on the clamped tape
  const LEDGE_T = 3.0;                            // [z] PP.LEDGE_T
  const FREE_FACE_OFFSET = 18.5;                  // [z]
  const END_EDGE_DIST = 21.0;                     // [z] ledge inner face -> end screw axis (end-grain distance)
  const END_HOLE_Z = -LEDGE_T - END_EDGE_DIST;    // -24 (PP's comment says -19: stale, END_EDGE_DIST was 16)
  const END_FREE_Z = END_HOLE_Z - FREE_FACE_OFFSET;   // -42.5 (PP's comment: -37.5)
  const MID_TOP_Z = FREE_FACE_OFFSET, MID_BOTTOM_Z = -19.5;   // [z]
  const FRONT_ROUND_R = 1.5, END_CORNER_R = 2.0, CRADLE_CHAMFER = 1.0;   // exposed corners (fixed)
  const SUPPORT_HOLE_PRINT_D = 5.9, SUPPORT_HOLE_CHAMFER = 0.4, SUPPORT_HOLE_D = 6.0;   // the Ø6 drill's template

  // ---------------------------------------------------------------- the cap (cuff) and its detent (PP)
  const CUFF_BORE_D = Math.round((D + 0.3 + 0.2) * 1000) / 1000;   // [explicit] PP.hole('cuff_bore'): + 0.3 + 0.2 (22.5)
  const CUFF_D = CUFF_BORE_D + 2 * 2.25;          // [inferred] PP.CUFF_D 27: keeps the 2.25 wall (as the band cap)
  const CUFF_H = 33.0, CUFF_TOP_T = 2.0;          // [z]
  const CUFF_TOP_Z = CUFF_TOP_T;                  // +2
  const CUFF_MOUTH_Z = CUFF_TOP_Z - CUFF_H;       // -31
  const CUFF_SLOT_HALF = Math.round((SPINE_W + 0.3 + 0.2) * 1000) / 1000 / 2;   // [explicit] PP.hole('cuff_spine_slot')
  const CUFF_EDGE_R = 1.5;
  const CUFF_EDGE_RUNOUT = capEdgeRunout(CUFF_EDGE_R);   // PP: 0.88 (src/lib/features/capEdge.ts, the band cap's too)
  const CUFF_MOUTH_CHAMFER = 0.6, CUFF_LEADIN = 0.6;
  const SLIT_ANGLE = 75.0, SLIT_W = 0.8, SLIT_TOP_Z = -10.0;   // flexure slits (fixed angle: out of the front view)
  const SLIT_R = R + 1.4;                         // [inferred] FB radial_box 12.4: the 4 mm cutter's centre stays 1.4
  //                                                 outside the rod, so it cuts the whole wall (bore R + 0.25, outer R + 2.5)
  const DETENT_Z = -22.0, RIDGE_H = 0.6;          // [z] / fixed: the ridge on the fingers
  const GROOVE_DEPTH = 0.7, GROOVE_OFFSET = 0.5;  // the 90-deg V on both spine sides, 0.5 further from the ledge (AM1)
  const GROOVE_Z = DETENT_Z - GROOVE_OFFSET;
  // [inferred] PP.RIDGE_Y0/Y1 11.5 / 13.8 ("0.3 mm clear of the wood behind the spine") and GROOVE_Y0/Y1 10 / 15.5:
  // the ridge and its groove move together with the wood at the ridge tip (x = slot half - ridge h), keeping the ridge
  // top 0.405 off the rod there and the groove open into the cradle; the spine's side face meets the cradle 0.2 above
  // the ridge top at every rod.
  const ridgeTip = CUFF_SLOT_HALF - RIDGE_H;
  const woodAt = (x: number, rr: number, axisY: number) => axisY - Math.sqrt(rr * rr - x * x);
  const DY_DETENT = woodAt(ridgeTip, R, AXIS_Y) - woodAt(9.25 - 0.6, 11, 21);
  const RIDGE_Y0 = 11.5 + DY_DETENT, RIDGE_Y1 = 13.8 + DY_DETENT;
  const GROOVE_Y0 = 10.0 + DY_DETENT, GROOVE_Y1 = 15.5 + DY_DETENT;
  const SLOT_CLEAR = CUFF_SLOT_HALF - HW;          // 0.25
  const DETENT_PRELOAD = GROOVE_OFFSET - (SLOT_CLEAR - RIDGE_H + GROOVE_DEPTH);   // 0.15 finger deflection seated
  const DETENT_RELEASE = RIDGE_H - SLOT_CLEAR;    // 0.35 to pull off
  const END_ROUND_TOP_Z = CUFF_MOUTH_Z - 0.5;     // the END support's rounds stop below the cap (the detent stays flat)

  // ---------------------------------------------------------------- the screw stack, counterbore, dot (PP)
  const CROWN_Y = AXIS_Y + R;                     // [explicit] 32
  const CB_D = 11.0, CB_DEPTH = 6.5;              // the DIN 373 11 x 5 counterbore, 6.5 from the crown (fixed tool)
  const CB_FLOOR_Y = CROWN_Y - CB_DEPTH;          // 25.5
  const SCREW_HEAD_K = 3.4, SCREW_HEAD_D_USE = 10.0, SCREW_D = 5.0, SCREW_THREAD_L = 61.0;
  const HEAD_TOP_Y = CB_FLOOR_Y + SCREW_HEAD_K;   // 28.9
  const FIXTURE_T = CB_FLOOR_Y;                   // head bearing -> wall surface
  const PLUG_L = 30.0, WALL_HOLE_DEPTH = 50.0;    // fischer DuoPower 6 x 30, the Ø6 x 50 wall hole
  // [derived rule] The screw: PP's 5 x 70 needs the fischer's minimum (fixture + plug + d) and its tip >= 5 short of
  // the 50 mm hole's bottom (PP: "WALL_HOLE_DEPTH >= screw tip depth + 5"); the fixture is 3.5 + D, so below Ø21.5 a
  // 5 x 70 reaches past it: the 5 x 60 PP allows "only if the fixture is <= 25 mm" takes over there (Ø21.5 and below).
  const fits = (L: number) => L >= FIXTURE_T + PLUG_L + SCREW_D - 1e-9 && L - FIXTURE_T <= WALL_HOLE_DEPTH - 5 + 1e-9;
  const SCREW_L = FIXTURE_T <= 25 + 1e-9 && fits(60) ? 60 : 70;
  if (!fits(SCREW_L)) throw new Error(`Ø${D}: no SPAX 5 x ${FRAME_SCREWS.join('/')} fits the ${FIXTURE_T.toFixed(2)} mm fixture`);
  const DOT_D = CB_D - 0.1;                       // the dot: 0.05 a side in the Ø11 recess
  const DOT_BOTTOM_Y = HEAD_TOP_Y;                // seats on the screw head
  const DOT_RIB_H = 0.12, DOT_RIB_W = 0.6;
  const CB_COLLAR_D = 16.0, CB_RING_L = 15.0;     // the printed depth ring rests on the crown (fixed tool)

  return {
    D, R, AXIS_Y, ROD_TOL: r.ROD_TOL, SPINE_W, HW, SPINE_BLOCK_Y, CRADLE_R, LAND_ANGLE, LAND_W, LAND_R, SUPPORT_BACK_Y,
    LEDGE_T, END_HOLE_Z, END_FREE_Z, MID_TOP_Z, MID_BOTTOM_Z, FRONT_ROUND_R, END_CORNER_R, CRADLE_CHAMFER,
    SUPPORT_HOLE_PRINT_D, SUPPORT_HOLE_CHAMFER, SUPPORT_HOLE_D, CUFF_BORE_D, CUFF_D, CUFF_H, CUFF_TOP_Z, CUFF_MOUTH_Z,
    CUFF_SLOT_HALF, CUFF_EDGE_R, CUFF_EDGE_RUNOUT, CUFF_MOUTH_CHAMFER, CUFF_LEADIN, SLIT_ANGLE, SLIT_W, SLIT_TOP_Z,
    SLIT_R, DETENT_Z, RIDGE_H, GROOVE_DEPTH, GROOVE_OFFSET, GROOVE_Z, RIDGE_Y0, RIDGE_Y1, GROOVE_Y0, GROOVE_Y1,
    DY_DETENT, SLOT_CLEAR, DETENT_PRELOAD, DETENT_RELEASE, END_ROUND_TOP_Z, CROWN_Y, CB_D, CB_DEPTH, CB_FLOOR_Y,
    SCREW_HEAD_K, SCREW_HEAD_D_USE, SCREW_D, SCREW_THREAD_L, HEAD_TOP_Y, FIXTURE_T, PLUG_L, WALL_HOLE_DEPTH, SCREW_L,
    DOT_D, DOT_BOTTOM_Y, DOT_RIB_H, DOT_RIB_W, CB_COLLAR_D, CB_RING_L,
  };
}

/** The rods where a frame rule switches: the screw (5 x 60 up to Ø21.5, 5 x 70 above), tight side and across. */
export const frameBreakpoints = (): number[] => [21.5, 21.51];
