// The hook interface (scripts/accessories.py receiver(), tongue_blank(), captive_nut() and the flank ribs): the
// clamp-side dovetail receiver with the hidden M3 lock, and the hook-side dovetail tongue with its captive M3 nut.
// Every hook and holder drops into the same receiver (all are built on these functions).
//
// Frame: the FreeCAD legacy coupon frame, receiver floor at y = 21 (FLOOR_Y). A user passes `dy`, the actual floor
// minus 21: the clamp front builds its receiver at dy directly (FreeCAD: -FRONT_SETBACK), a hook builds at dy = 0 and
// is moved by dy at the end (FreeCAD: the App::Link placement). The interface itself never changes with the rod: only
// where the floor sits (hookClamp params: floor = bore + the 4.85 web).
//
// The dovetail: rear half width 8 at the floor, 5 at the face (7 deep), so each flank is the line 7 x + 3 y = 119
// (at dy = 0) with unit normal (7, 3) / sqrt 58; a 10 wide throat above the face. The tongue's flanks sit `fit`
// off the receiver's along that normal (Fits.dovetail: -0.05 press fit); its back is 0.3 off the floor.
import { box, chamferWhere, coneZ, cyl, fuseAll, hexagonZ, polygon, Z } from '../geom.ts';
import type { V2 } from '../geom.ts';
import type { Shape3D } from 'replicad';
import { FLANK_NORMAL, HOOK_IF } from './constants.ts';
import { FIT_RANGES } from '../fits.ts';

export { FLANK_NORMAL, HOOK_IF };

/** The receiver groove tool at floor offset dy: the 16/10/7 dovetail and its throat, z -14 .. 26. */
export function receiverGroove(dy: number): Shape3D {
  const pts: V2[] = [[-8, 21], [8, 21], [5, 28], [5, 31], [-5, 31], [-5, 28]];
  return polygon(pts.map(([x, y]) => [x, y + dy] as V2), [0, 0, HOOK_IF.Z0], [1, 0, 0], [0, 1, 0], HOOK_IF.HEIGHT);
}

/** ACC receiver(): the dovetail groove, the M3 lock bore, its head recess from below and (upright prints) the
 *  two-layer stepped bridge over the recess, so the bearing stays exactly at z -19. */
export function receiver(body: Shape3D, dy: number, upright: boolean): Shape3D {
  const H = HOOK_IF, y = H.LOCK_Y + dy;
  body = body.cut(receiverGroove(dy));
  body = body.cut(cyl(H.LOCK_BORE_R, H.LOCK_BORE_L, [0, y, H.LOCK_BORE_Z0], Z));
  body = body.cut(cyl(H.LOCK_HEAD_R, H.LOCK_HEAD_L, [0, y, H.LOCK_HEAD_Z0], Z));
  if (upright) {
    // First layer bridges along y over the recess, the second along x over a square; no sacrificial skin.
    const slot = box([3.3, 6.3, 0.2], [-1.65, 21.35 + dy, -19]);
    const square = box([3.3, 3.3, 0.2], [-1.65, 22.85 + dy, -18.8]);
    body = body.cut(slot.fuse(square));
  }
  return body;
}

/** ACC tongue_blank(): the dovetail tongue with `fit` normal clearance per flank, z -14 .. -14 + height, clipped to
 *  the R23 top arc (rounded) and with its four bottom edges chamfered 0.4. Legacy frame (dy = 0). */
export function tongueBlank(fit: number, height: number = HOOK_IF.HEIGHT, rounded = true): Shape3D {
  // Receiver flank: 7 x + 3 y = 119. Offset by normal distance, independently of the 0.3 floor gap.
  const inset = fit * Math.sqrt(58) / 7;
  const rearX = 8 - 3 * 0.3 / 7 - inset;
  const frontX = 5 - 3 * 0.3 / 7 - inset;
  const pts: V2[] = [[-rearX, 21.3], [rearX, 21.3], [frontX, 28.3], [-frontX, 28.3]];
  let tongue = polygon(pts, [0, 0, -14], [1, 0, 0], [0, 1, 0], height);
  if (rounded) tongue = tongue.intersect(cyl(HOOK_IF.TONGUE_ARC_R, 8, [0, 21, 0]));
  return chamferWhere(tongue, HOOK_IF.TONGUE_CHAMFER, (b) => Math.abs(b.zMin + 14) < 1e-6 && b.zLen < 1e-6,
    'TongueBottomChamfer');
}

/** The production tongue for `fit`: the blank, plus at fit 0 the two ramped 0.15 mm flank ribs (coupon pair 4). A
 *  positive fit (a printer that prints the slide tight: the dovetail coupon's loose variants) is the plain blank, with
 *  that clearance. Only fits the calibration coupons can offer (FIT_RANGES.dovetail) are built. */
export function tongue(fit: number): Shape3D {
  const r = FIT_RANGES.dovetail;
  if (!(fit >= r.min - 1e-9 && fit <= r.max + 1e-9)) {
    throw new Error(`dovetail fit ${fit} is outside the calibration coupon reachable range ${r.min.toFixed(3)}..${r.max.toFixed(3)} mm/side`);
  }
  if (fit > 0) return tongueBlank(fit);
  let t = tongueBlank(fit);
  if (fit === 0) {
    const ribs = [-1, 1].map((side) => {
      const n: [number, number] = [side * FLANK_NORMAL[0], FLANK_NORMAL[1]];
      const off = 0.3 - HOOK_IF.FLANK_RIB_CRUSH;
      const c: V2 = [side * 6.5 - n[0] * off, 24.5 - n[1] * off];
      return cyl(0.3, 2.5, [c[0], c[1], -13.3], Z).fuse(coneZ(0.1, 0.3, 0.3, [c[0], c[1], -13.6]));
    });
    t = fuseAll([t, ...ribs]);
  }
  return t;
}

/** Where the tongue may touch the receiver: the tongue minus the nominal (fit 0, unribbed) blank (ACC
 *  hook_fit_contact); empty for a positive fit (it touches nowhere). */
export const tongueFitAllowance = (fit: number): Shape3D => tongue(fit).cut(tongueBlank(0));

/** ACC captive_nut(): the hook's M3 lock bore, the 5.7 AF nut slot loaded from the back with its 0.35 retaining lip
 *  and 45-deg entry ramp. Returns the body and the ramp (the retainer the checks look at). Legacy frame. */
export function m3CaptiveNut(body: Shape3D): { body: Shape3D; ramp: Shape3D } {
  const H = HOOK_IF;
  body = body.cut(cyl(H.LOCK_BORE_R, 9, [0, H.LOCK_Y, -15], Z));
  const pocket = hexagonZ(H.M3_NUT_AF, H.M3_NUT_H, [0, H.LOCK_Y, H.M3_NUT_Z]);
  const slot = box([6.5817931, 5, H.M3_NUT_H], [-3.29089655, 19.5, H.M3_NUT_Z]);
  body = body.cut(pocket.fuse(slot));
  const ramp = polygon([[21.3, -11], [21.65, -11], [21.65, -10.45], [21.3, -10.8]], [-3.29, 0, 0], [0, 1, 0], [0, 0, 1], 6.58);
  return { body: body.fuse(ramp), ramp };
}
