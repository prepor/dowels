// Bought hardware: the envelopes the parts and the checks are built around. Values from scripts/nut_pocket.py (NP),
// scripts/wall_clamp.py (W.KIT), scripts/accessories.py (ACC) and scripts/params.py (PP). Threads are plain cylinders.

/** ISO 4762 M4 socket head cap screw and ISO 4032 / DIN 934 M4 nut. */
export const M4 = {
  d: 4.0,                    // NP.BOLT_D
  clearance: 4.3,            // NP.HOLE_D = ACC M4Clearance (Ø4.3 printed clearance)
  headR: 3.61,               // W.KIT head_r / ACC bolt model: the head envelope
  headK: 4.0,                // W.KIT head_k (k max)
  lengthTol: 0.65,           // W.BOLT_L_TOL: the agreed length tolerance band, +-
  nutAF: 7.0, nutAFMin: 6.78, nutM: 3.2, nutMMin: 2.9, nutEMin: 7.66, nutThreadR: 2.01,
} as const;

/** The hook lock: ISO 4762 M3 x 12 from below into an ISO 4032 M3 nut in the tongue (ACC lock bolt / nut). */
export const M3 = {
  d: 3.0,
  clearance: 3.3,            // ACC M3Clearance (the lock bore r 1.65)
  headR: 2.84, headK: 3.0,   // ACC LockBolt head
  length: 12,
  nutAF: 5.5, nutM: 2.4,     // ACC LockNut
} as const;

/** The band support's wall screw: SPAX pan head 5 x 50 in a fischer DuoPower 6 x 30 (W.WS_*, PP.SCREW_*). */
export const WALL_SCREW = {
  d: 5.0,                    // PP.SCREW_D
  headD: 9.9, headDMax: 10.5, headK: 3.4,   // PP.SCREW_HEAD_D / _SPEC / _K
  length: 50,                // W.WS_L
} as const;

export const PRINT_ALLOWANCE = 0.2;   // PP.PRINT_ALLOWANCE: added to every printed clearance hole (AM2)
