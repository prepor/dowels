// The constants of the shared features, without any geometry import: params modules (and the browser's UI thread)
// read them without loading replicad. Each feature module re-exports its own.
import { M4 } from '../hardware.ts';

// scripts/nut_pocket.py: the captive M4 nut pocket (features/nutPocketM4.ts).
export const NP = {
  NUT_AF: M4.nutAF,
  NUT_M: M4.nutM,
  POCKET_AF: 7.2,          // the hex shaft: 0.1 a side over the nut's flats, which only guide
  POCKET_CORNER_R: 0.5,    // the 7.0 nut's sharp corners still clear (4.04 vs 4.08)
  HOLE_D: M4.clearance,
  BOLT_LEAD: 0.8,          // countersink at the bolt's entry face, 45 deg: Ø4.3 -> Ø5.9
  BRIDGE_LAYER: 0.2,       // stepped-bridge layer (0.2 mm layers)
  RIB_R: 1.0,
  RIB_ANGLES: [0, 120, 240],   // deg from +x in the x-z plane: the centres of alternate flats
  RIB_BELOW: 0.5,          // the full rib reaches this far below a seated 3.2 nut
  GRIP_MIN: 0.3,           // gate: real interference (the loose first print had 0.18)
  RIB_PROUD_MIN: 0.4, RIB_WIDTH_MIN: 1.5,   // printable: proud of the pocket flat, and wide just off it
  COUPON_GRIPS: [0.3, 0.5, 0.8, 1.1],       // nut-pocket-coupon notches 1..4
} as const;

// The front's M4 head recess (features/boltHoles.ts).
export const HEAD_RECESS_R = 3.75;     // Ø7.5 house-topped head recess (W.HEAD_RECESS_R, ACC FrontHeadTool)

// The cover plugs (features/coverPlug.ts).
export const PLUG = {
  LENGTH: 3.5,           // W.COVER_PLUG_L / ACC 3.5: the insertion into the recess
  CORE_GAP: 0.2,         // core radius = recess - 0.2 (3.55)
  RIB_R: 0.35,
  LEAD_H: 0.4,           // the conical lead at the tip
  RIB_ANGLES: [0, 180, 270],
} as const;

// The hook interface: receiver, tongue, M3 lock (features/hookInterface.ts).
export const HOOK_IF = {
  FLOOR_Y: 21,             // receiver floor (legacy frame)
  FACE_Y: 28,              // the clamp front's face; the tongue's front and the hook plate's back
  THROAT_Y: 31,            // the groove tool's throat end (past the face)
  REAR_HALF: 8, FRONT_HALF: 5, THROAT_HALF: 5,
  Z0: -14, HEIGHT: 40,     // the receiver tool and the tongue run z -14 .. 26 (TongueBottom; the tongue is clipped to R23)
  TONGUE_BACK_GAP: 0.3,    // tongue back 0.3 off the floor
  TONGUE_ARC_R: 23,        // the tongue's top arc (the Ø46 disc)
  TONGUE_CHAMFER: 0.4,     // bottom edges
  FLANK_RIB_CRUSH: 0.15,   // only with fit 0: two R0.3 ramped ribs (fit-coupon-2 pair 4)
  LOCK_Y: 24.5,            // the M3 lock axis (along z)
  LOCK_BORE_R: 1.65, LOCK_BORE_Z0: -27, LOCK_BORE_L: 18,
  LOCK_HEAD_R: 3.15, LOCK_HEAD_Z0: -34, LOCK_HEAD_L: 15,   // the head recess, bearing at z -19
  LOCK_BEARING_Z: -19,
  M3_NUT_AF: 5.7, M3_NUT_H: 2.8, M3_NUT_Z: -11,              // the hook's M3 nut slot (an ISO 4032 M3 is 5.5 AF x 2.4)
} as const;

/** Unit normal of the right flank (x > 0), pointing out of the tongue into the receiver wall. */
export const FLANK_NORMAL: [number, number] = [7 / Math.sqrt(58), 3 / Math.sqrt(58)];
