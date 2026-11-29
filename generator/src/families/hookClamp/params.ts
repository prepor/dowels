// Every number of the hook clamp (clamp-rear, clamp-front, cover; M4 only), as a function of the rod diameter D and
// the fits. Source: scripts/accessories.py (ACC: its P dict, FRONT_SETBACK, receiver(), upright_outline(), the cover
// block); the saddle numbers come from src/lib/rod.ts. D = 22 with the default fits reproduces FreeCAD exactly.
// Rule tags as in rod.ts.
import { M4_LENGTHS, rodFrame } from '../../lib/rod.ts';
import { fitsWith } from '../../lib/fits.ts';
import type { Fits } from '../../lib/fits.ts';
import { M3, M4 } from '../../lib/hardware.ts';
import { HOOK_IF, PLUG } from '../../lib/features/constants.ts';
import type { SupportFreeOutline } from '../../lib/features/outlines.ts';

export type HookClampParams = ReturnType<typeof hookClampParams>;

/** ACC's gates the hook-clamp rules are built around. */
export const HOOK_GATES = {
  RECEIVER_WEB: 4.85,          // ACC RECEIVER_WEB_THICKNESS: bore to receiver floor, "retained after print test"
  PLUG_TO_HEAD: 1.1,           // ACC cover_fit: plug to bolt head, exactly 1.1 at 22
  LOCK_HEAD_RECESS_MIN: 1.0,   // the M3 head sits 1.0 inside the foot at 22 (bearing z -19, head 3, foot z -23)
  LIGAMENT_MIN: 2.8,           // nut pocket to the disc edge (the shared pocket's gate)
  /** [bounded] The least nut engagement of a bolt 0.65 short: FreeCAD's own Ø22 case (M4 x 30, tip Y 5.4 nominal,
   *  6.05 at -0.65: 3.05 of the 3.2 nut). No standard M4 length fits the +-0.65 window at Ø22 (x 35 at +0.65 ends
   *  0.25 inside the wall), so the parity geometry keeps it as the lower bound; everywhere else the rule gives 3.2. */
  SHORT_ENGAGEMENT_MIN: 3.05,
} as const;

export function hookClampParams(rodDiameter = 22, fitOverrides: Partial<Fits> = {}) {
  const r = rodFrame(rodDiameter);
  const fits = fitsWith(fitOverrides);
  const { WALL_Y } = r;

  // The receiver. ACC: FRONT_SETBACK = 21 - BoreRadius - RECEIVER_WEB_THICKNESS moves the whole receiver (floor, face,
  // lock, head seats) so the floor sits the 4.85 web in front of the bore. [explicit]
  const RECEIVER_WEB = HOOK_GATES.RECEIVER_WEB;
  const FLOOR_Y = r.BORE_R + RECEIVER_WEB;       // 16 at 22
  const DY = FLOOR_Y - HOOK_IF.FLOOR_Y;          // -5: -FRONT_SETBACK, the legacy-frame offset of the receiver
  const FACE_Y = HOOK_IF.FACE_Y + DY;            // 23: the front face, the cover's seat
  const LOCK_Y = HOOK_IF.LOCK_Y + DY;            // 19.5: the M3 lock axis
  const BOLT_BEARING_FC = 19.4 + DY;             // [explicit] ACC FrontCounterbore at 19.4 - FRONT_SETBACK (14.4)

  // The clamp disc. ACC DiscRadius 23. [inferred] It grows with the bolt spacing to keep the 2.9 ligament from the nut
  // pocket to the disc edge (as the band's width), but never shrinks below Ø46: the M3 lock's z datums are fixed by the
  // hook (bearing z -19, a 3 mm head), so a smaller disc would leave the head proud of the foot (1.0 inside at 22).
  const DISC_R = Math.max(23, r.BOLT_X + 6.5);
  // The front's support-free foot (ACC SUPPORT_FREE_OUTLINE: Ø46 disc, flat 24, R4 blends). [derived rule] The flat
  // widens with the disc so the vertical skirt keeps its 0.82 mm and the 45-deg flank its blend: a fixed 24 mm flat
  // would let the flank run below the bed from a Ø50 disc up (D ~ 25.9).
  const OUTLINE: SupportFreeOutline = { radius: DISC_R, flatHalfWidth: 12 + (Math.SQRT2 - 1) * (DISC_R - 23),
    bottomZ: -DISC_R, blend: 4 };
  const FRONT_FOOT_TOP = -14;                    // ACC FrontLowerWindow: the foot is added below z -14 (the tongue bottom)

  // The rear saddle: back face 4.5 behind the rod ([wall]: ACC RearBack -15.5 = Y 5.5), front face the clamp split.
  const REAR_BACK = WALL_Y + 5.5;
  const REAR_FRONT = r.REAR_FRONT;
  const LONG_RIB_Z = 14;                         // ACC: the rear's long ribs run z -14 .. 14 (28 long)

  // The clamp bolts. ACC: M4 x 30, head bearing 1.6 behind the receiver floor (moves with it), tip Y 5.4 (0.5 past
  // the seated nut, Y 5.9 .. 9.1). The nut stays at Y 9.1 from the wall while the bearing follows the rod, so one fixed
  // length cannot serve every rod. [derived rule] with the agreed +-0.65 length tolerance (M4.lengthTol) on both ends:
  // a bolt 0.65 short must engage the whole nut, one 0.65 long must stay clear of the wall. In order:
  //   (i)   FreeCAD's seat, the shortest standard M4 that meets both;
  //   (ii)  else FreeCAD's seat, the shortest that engages at least HOOK_GATES.SHORT_ENGAGEMENT_MIN (FreeCAD's own Ø22,
  //         3.05) at -0.65 and clears the wall at +0.65: Ø21.85 .. 22.0, the parity geometry kept and reported;
  //   (iii) else the seat moves toward the wall by the least amount (a deeper head recess) for which the longest
  //         fitting bolt engages the whole nut at -0.65: Ø22.0 .. 22.25 (the 7/8" 22.225: M4 x 30, 0.375 deeper).
  const tol = M4.lengthTol;
  const engagedShort = (B: number, L: number) =>
    Math.min(B, r.NUT_ROOF_Y) - Math.max(B - (L - tol), r.NUT_ROOF_Y - M4.nutM);
  const fitsWindow = (B: number, L: number, shortMin: number) =>
    engagedShort(B, L) >= shortMin - 1e-9 && B - (L + tol) - WALL_Y > 1e-9;
  let BOLT_RULE = 'full nut at -0.65, FreeCAD seat';
  let BOLT_SHORT_MIN: number = M4.nutM, SEAT_SHIFT = 0;
  let BOLT_L = M4_LENGTHS.find((L) => fitsWindow(BOLT_BEARING_FC, L, M4.nutM));
  if (BOLT_L === undefined) {
    BOLT_L = M4_LENGTHS.find((L) => fitsWindow(BOLT_BEARING_FC, L, HOOK_GATES.SHORT_ENGAGEMENT_MIN));
    BOLT_SHORT_MIN = HOOK_GATES.SHORT_ENGAGEMENT_MIN;
    BOLT_RULE = `bounded: >= ${HOOK_GATES.SHORT_ENGAGEMENT_MIN} at -0.65 (FreeCAD's Ø22), FreeCAD seat`;
  }
  if (BOLT_L === undefined) {
    BOLT_L = [...M4_LENGTHS].reverse().find((L) => r.NUT_SEAT_Y + L - tol <= BOLT_BEARING_FC + 1e-9
      && fitsWindow(r.NUT_SEAT_Y + L - tol, L, M4.nutM));
    if (BOLT_L !== undefined) SEAT_SHIFT = BOLT_BEARING_FC - (r.NUT_SEAT_Y + BOLT_L - tol);
    BOLT_SHORT_MIN = M4.nutM;
    BOLT_RULE = 'full nut at -0.65, head seat deepened';
  }
  if (BOLT_L === undefined) throw new Error(`Ø${r.D}: no M4 length fits the +-${tol} window`);
  const BOLT_BEARING = BOLT_BEARING_FC - SEAT_SHIFT;
  const HEAD_RECESS_L = 11 + SEAT_SHIFT;         // ACC FrontHeadTool: 11 from the seat (14.4 .. 25.4), its end kept
  const BOLT_TIP = BOLT_BEARING - BOLT_L;
  const BOLT_SHORT_ENGAGEMENT = engagedShort(BOLT_BEARING, BOLT_L);

  // The cover (ACC cover block, legacy frame, then moved by DY like FreeCAD's App::Link): 4.3 on the front face, an
  // open top 22.6 wide (the 22 mm hook plate + 0.3 a side) from z -14.3, truncated tips with a 1.2 flat and R0.2 corners,
  // a 0.3 x 45 bed-face chamfer and two ribbed plugs in the head recesses.
  const COVER_T = 4.3;
  const COVER_SEAM_HALF = 11.3, COVER_SEAM_Z0 = -14.3;
  const COVER_TIP_R = 0.2, COVER_TIP_FLAT = 1.2;
  const COVER_TIP_Z = COVER_TIP_R + Math.sqrt((DISC_R - COVER_TIP_R) ** 2 - (COVER_SEAM_HALF + COVER_TIP_R + COVER_TIP_FLAT) ** 2);
  const COVER_CHAMFER = 0.3;
  const COVER_PLUG_CRUSH = fits.coverPlugCrush;

  return {
    ...r, fits, RECEIVER_WEB, FLOOR_Y, DY, FACE_Y, LOCK_Y, BOLT_BEARING, HEAD_RECESS_L, DISC_R, OUTLINE, FRONT_FOOT_TOP,
    REAR_BACK, REAR_FRONT, LONG_RIB_Z, BOLT_L, BOLT_TIP, BOLT_BEARING_FC, BOLT_RULE, BOLT_SHORT_MIN, SEAT_SHIFT,
    BOLT_SHORT_ENGAGEMENT, COVER_T, COVER_SEAM_HALF, COVER_SEAM_Z0, COVER_TIP_R,
    COVER_TIP_FLAT, COVER_TIP_Z, COVER_CHAMFER, COVER_PLUG_CRUSH, PLUG_L: PLUG.LENGTH, M3_HEAD_K: M3.headK,
    M4_HEAD_K: M4.headK,
  };
}

/** The rods where a hook-clamp rule switches, each at its tight side and 0.01 across it: the bolt rule's three limits
 *  per standard length (FreeCAD's bearing is Y D + 13.4): a bolt 0.65 short ends exactly at the seated nut's wall side
 *  (rule i -> ii), engages exactly the bound (ii -> iii), a bolt 0.65 long ends exactly at the wall (iii -> i). The disc
 *  stops at Ø46 at 22, swept anyway. */
export function hookClampBreakpoints(): number[] {
  const p = hookClampParams(22);
  const k = p.BOLT_BEARING_FC - p.WALL_Y - p.D;                    // 13.4: FreeCAD's bearing Y = D + k
  const seat = p.NUT_SEAT_Y - p.WALL_Y, roof = p.NUT_ROOF_Y - p.WALL_Y, tol = M4.lengthTol;
  const r3 = (d: number) => Math.round(d * 1000) / 1000;
  return M4_LENGTHS.flatMap((L) => {
    const fullShort = seat + L - tol - k, bound = roof - HOOK_GATES.SHORT_ENGAGEMENT_MIN + L - tol - k;
    const wall = L + tol - k;
    return [fullShort, fullShort + 0.01, bound, bound + 0.01, wall, wall + 0.01].map(r3);
  });
}
