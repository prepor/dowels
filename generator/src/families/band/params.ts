// Every number of the band wall clamp (option B), as a function of the rod diameter D and the fits. Source of each
// value: scripts/wall_clamp.py (W), scripts/params.py (PP); the saddle numbers come from src/lib/rod.ts. Literals are
// copied, not re-derived; the rule tags are those of rod.ts. D = 22 with the default fits reproduces FreeCAD exactly.
import { M4_LENGTHS, rodFrame } from '../../lib/rod.ts';
import { fitsWith } from '../../lib/fits.ts';
import type { Fits } from '../../lib/fits.ts';
import { M4, PRINT_ALLOWANCE, WALL_SCREW } from '../../lib/hardware.ts';
import { HEAD_RECESS_R, PLUG } from '../../lib/features/constants.ts';
import { capEdgeRunout } from '../../lib/features/capEdge.ts';

export type BandParams = ReturnType<typeof bandParams>;

/** W's gates the band rules are built around. */
export const BAND_GATES = {
  PLUG_TO_HEAD_MIN: 3.0,       // W cover_fit: plug to bolt head >= 3
  TIP_OFF_WALL_MIN: 5.0,       // W bolt_reach: the bolt tip >= 5 off the wall (nominal)
  LIGAMENT_MIN: 2.8,           // W nut_pockets: >= 2.8 of plastic from the pocket to the band side
} as const;

export function bandParams(rodDiameter = 22, fitOverrides: Partial<Fits> = {}) {
  const r = rodFrame(rodDiameter);
  const fits = fitsWith(fitOverrides);
  const { D, R, WALL_Y } = r;

  const SUP_FRONT = r.REAR_FRONT;                // W: the support face = the hook rear saddle's face
  const FRONT_BACK = r.FRONT_BACK;
  const FRONT_FACE = r.BORE_R + 3.85;            // [commented] W.FRONT_FACE 15.0: the SLIM front, 3.85 in front of the bore
  const COVER_BACK = FRONT_FACE;                 // W: the cover sits on the front face (a positive stop)
  const COVER_T = 4.3;
  const COVER_FACE = COVER_BACK + COVER_T;
  const COVER_PLUG_L = PLUG.LENGTH;              // 3.5
  const COVER_RIB_CRUSH = fits.coverPlugCrush;

  // The clamp bolts. FreeCAD: M4 x 20, heads seated at Y 25.0 ([wall]), tips at Y 5.0, 0.9 past the seated nut
  // (Y 5.9 .. 9.1): W's reach gate holds the tip between 5.0 off the wall and 0.65 past the nut, so the tip stays at
  // Y 5.0 at every rod. The front face follows the rod, so a fixed M4 x 20 head meets the cover plugs below Ø21.5
  // (README "The rod diameter": they collide at Ø18). [derived rule] The bolt is the longest standard M4 length whose head,
  // seated at Y 5.0 + L, still clears the plugs by W's 3.0: M4 x 20 from Ø21.5 up, M4 x 16 below.
  const BOLT_TIP_Y = WALL_Y + 5.0;
  const NUT_SEAT_Y = r.NUT_SEAT_Y;               // [wall] Y 5.9
  const plugTipY = COVER_BACK - COVER_PLUG_L;
  // Every family's bolt also meets the agreed +-0.65 length tolerance: 0.65 short it engages the whole nut, 0.65 long
  // it clears the wall. The rule holds the tip at Y 5.0 whatever the length, so here that is Y 5.65 / 4.35 at every rod.
  const tol = M4.lengthTol;
  if (!(BOLT_TIP_Y + tol <= NUT_SEAT_Y + 1e-9 && BOLT_TIP_Y - tol - WALL_Y > 1e-9)) {
    throw new Error(`Ø${D}: the band bolt tip leaves the +-${tol} window`);
  }
  const BOLT_L = [...M4_LENGTHS].reverse().find((L) => plugTipY - (BOLT_TIP_Y + L + M4.headK) >= BAND_GATES.PLUG_TO_HEAD_MIN - 1e-9);
  if (BOLT_L === undefined) throw new Error(`Ø${D}: no M4 length clears the cover plugs`);
  const BOLT_BEARING = BOLT_TIP_Y + BOLT_L;      // Y 25.0 with M4 x 20 (W.BOLT_BEARING = 25.0 + WALL_Y)

  const COVER_RIB_CENTRE = HEAD_RECESS_R + COVER_RIB_CRUSH - PLUG.RIB_R;   // W.COVER_RIB_CENTRE 3.65
  const ROOF_Y = r.NUT_ROOF_Y;                   // [wall] W KIT roof_y, Y 9.1
  const WS_HOLE_D = Math.round((WALL_SCREW.d + 0.3 + PRINT_ALLOWANCE) * 1000) / 1000;   // W.WS_HOLE_D 5.5
  const WS_RECESS_D = 11.5;                      // W: takes the whole ETA head range Ø9.3..10.5
  const WS_FLOOR = 5.25 + WALL_Y;                // [wall] W.WS_FLOOR: 5.25 of PETG under the SPAX head
  const RIM_ROUND = 1.5;                         // W N4: R1.5 rims except the bed edges
  const BAND_HALF_H = 14.0;                      // W.BAND_HALF_H: the clamp's length along the rod (fixed)
  const BAND_R = 8.0;
  const BAND_HALF_W = r.BOLT_X + 6.5;            // [inferred] W.BAND_HALF_W 23: keeps the 2.9 nut-pocket ligament
  const LONG_RIB_Z = 11.0;                       // W.FAMILIES.band.long_rib_z
  const ROD_TOP_ABOVE = [2.0, 10.0] as const;    // W: the rod top 2..10 above the top band (installer's range)
  const CUFF_BORE_D = D + 0.3 + PRINT_ALLOWANCE; // [explicit] PP.hole('cuff_bore'): nominal + 0.3 clearance + 0.2
  const CUFF_D = CUFF_BORE_D + 2 * 2.25;         // [inferred] PP.CUFF_D 27: keeps the 2.25 cuff wall
  const CUFF_TOP_T = 2.0;                        // PP.CUFF_TOP_T
  const CUFF_EDGE_R = 1.5;                       // PP.CUFF_EDGE_R
  const CUFF_EDGE_RUNOUT = capEdgeRunout(CUFF_EDGE_R);         // PP.CUFF_EDGE_RUNOUT (src/lib/features/capEdge.ts)
  const CAP_R = CUFF_D / 2;
  const CAP_BORE_R = CUFF_BORE_D / 2;
  const CAP_RIB_R = 0.4;
  const CAP_RIB_TIP = R - 0.2;                   // [commented] W.CAP_RIB_TIP 10.8: 0.10..0.30 a rib on D +- 0.2
  const CAP_RIB_ANGLES = [90, 210, 330];
  const CAP_MOUTH_HALF = 20;                     // W 'BandCapMouthTool' 40 x 40
  if (CAP_R >= CAP_MOUTH_HALF) throw new Error(`cap Ø${2 * CAP_R} does not fit the 40 mm mouth tool`);

  const top = BAND_HALF_H;
  const capRoof = top + ROD_TOP_ABOVE[1] + 1;
  const cap = { seatZ: top, roofZ: capRoof, topZ: capRoof + CUFF_TOP_T, ribZ0: top + ROD_TOP_ABOVE[0] - 1, lowZ: top - 11 };

  return {
    ...r, fits, SUP_FRONT, FRONT_BACK, FRONT_FACE, COVER_BACK, COVER_T, COVER_FACE, COVER_PLUG_L, COVER_RIB_CRUSH,
    COVER_RIB_CENTRE, BOLT_L, BOLT_TIP_Y, BOLT_BEARING, HEAD_RECESS_R, ROOF_Y, NUT_SEAT_Y, WS_HOLE_D, WS_RECESS_D,
    WS_FLOOR, RIM_ROUND, BAND_HALF_W, BAND_HALF_H, BAND_R, LONG_RIB_Z, ROD_TOP_ABOVE, CUFF_BORE_D, CUFF_D, CAP_R,
    CAP_BORE_R, CAP_RIB_R, CAP_RIB_TIP, CAP_RIB_ANGLES, CAP_MOUTH_HALF, CUFF_EDGE_R, CUFF_EDGE_RUNOUT, cap,
    bedZ: -BAND_HALF_H,
  };
}

/** The rods where the bolt rule switches length: plug clearance exactly W's 3.0 with the longer bolt (the tight
 *  side), and 0.01 below it (the shorter bolt). */
export function bandBreakpoints(p: BandParams): number[] {
  // plug tip Y = D + 14 - 3.5 (front face R + 0.15 + 3.85 from the axis at Y 10 + R); head top Y = 5 + L + 4.
  return M4_LENGTHS.map((L) => 5 + L + M4.headK + BAND_GATES.PLUG_TO_HEAD_MIN - (p.WALL_GAP + 0.15 + 3.85 - p.COVER_PLUG_L))
    .flatMap((d) => [d, Math.round((d - 0.01) * 1000) / 1000]);
}
