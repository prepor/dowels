"""RING HOLDER: a hanging holder for the maintainer's floor pump, on the universal hook clamp.

    /Applications/FreeCAD.app/Contents/Resources/bin/python -B scripts/ring_holder.py

One PETG part: hook-j's dovetail tongue, 22 mm plate and captive M3 lock nut, rebuilt here from the
constants in accessories.py (read-only import, its build() is not run), plus a C-ring that snaps
round the pump's Ø35.1 barrel. The ring is the full plate height (z -14 .. +23): the pump HANGS by
its head housing, which rests on the flat ring top at z +23. The thin second tube and the gauge face
the room, in the open mouth of the C. Printed standing as installed (bed = z -14), no supports.

Clamp-local coordinates as ACCESSORIES.md: rod axis x = y = 0, +y into the room, wall at y = -21,
receiver centre z = 0. All dimensions in mm.

Third fit (the first print, bore Ø35.5 / throat 32.9, was "way too loose"; then all three slices of the
ring coupon, RING_FIT +0.20 / 0 / -0.20, were too loose, the -0.20 one the closest: COUPON_TEST). The
full holder is now printed at RING_FIT -0.40 (bore Ø33.4, throat 27.1): a full coupon step tighter than
the -0.20 slice, and it passes every screening limit printed exactly to CAD (no calibration assumption:
an 8 mm slice cannot calibrate the print offset). If it still feels loose, -0.50 is the next step.
Two separate settings:
- BORE PRELOAD (DESIGN['preload'], radial a side): the bore is SMALLER than the barrel, so the seated
  ring stays sprung round it and nothing wobbles. It is held for good, so it is set by the sustained-
  strain limit (creep / stress relaxation), STRAIN_HOLD_MAX. All strain and stress limits are
  SCREENING limits from the static TDS data, not proven: VALIDATION_TESTS proves or moves them.
- THROAT (DESIGN['delta'], how far each arm must open for the Ø35.1 barrel): the mouth is narrower than
  the barrel, which sets the snap-in and pull-out force. It lasts a second, so it is set by the short-
  term strain limit, STRAIN_SNAP_MAX.
Both are CAD values at RING_FIT 0; RING_FIT moves the whole inner contour (bore and throat together)
by one number. The fit coupon (print/accessories/ring-coupon.stl, notches 1 / 2 / 3 = COUPON_FITS)
is kept as the record of Andrey's test: built from COUPON_DESIGN, exported only with --coupon.

Ring layout (plan):
- bore on the barrel axis (0, OY); the throat rounds close the mouth to the throat width
- a narrow NECK (x +-NECK_HALF) joins the ring's back to the plate front (y 27.3); the slots either
  side let the arms flex from about 12 deg off the back, and they keep the clamp's cover free to come
  4 mm forward (its 3.5 mm plugs + 0.5) with the holder in place
- each ARM tapers from t_root at the root to t_tip at the throat, ends in the THROAT round (the snap
  contact) and flares at 50 deg into an 8 mm LIP (lead-in; short, so the head bearing on a lip end
  twists the arm less)
- OY is the original cover-clearing position plus 30 mm. The 6 mm wide, full-height web reaches
  the bed along its entire length: no suspended shelf or new underside overhang.

Print (Bambu H2S, Bambu PETG Basic): print/accessories/ring-holder.stl as it lies (standing as
installed), no supports, 0.2 mm layers, 5 wall loops (the 2.0-3.4 mm arms are then nearly all
perimeters, so the snap strain runs along the extruded lines), 40 % infill. Turn it in the slicer so
the tongue faces the back of the plate and use seam "Back": the seam then sits on the tongue's back
face, never in the bore. Press the M3 nut into the tongue slot as for hook-j.

Fitting and use: slide it down into the clamp front's receiver and lock it with the M3 x 12 from
below (as hook-j). The clamp centre must sit at least (floor to the head's underside, pump standing)
- 23 + 30 mm above the floor, so the hanging foot clears the floor by 30 mm. To hang the pump: thin
tube and gauge toward you, head just above the ring, push the barrel into the C (a firm push, about
30 N) until it clicks onto the back, then let the head down onto the ring top. To take it: lift 5 mm,
pull straight out. The clamp's cover can stay: it comes 4 mm forward and then slides down past the ring.

Snap model (snap_model / simulate; ring_holder_check.py runs it on the built solid). Each arm is a
curved beam from the ring's back, where the section is effectively rigid, to the lip end. Its section
is MEASURED on the built solid's mid-height section (rays from the bore centre), so the neck, the root
fillet and the taper are in it. Contact: the barrel circle against the solid's real section outline,
ALL penetrating points at once (active set), each force = normal + friction, both arms, off-centre
entry allowed. Compliance by Castigliano (bending); curved-beam (Winkler) factor on the tension
fibre, which is the smooth bore side at the root (the root fillet is on the compression side). The
seated barrel rests where the frictionless arm forces balance (or on the rigid back). Displacement
controlled: strains do not depend on E; forces do.
"""
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, '/Applications/FreeCAD.app/Contents/Resources/lib')
import FreeCAD as A  # noqa: E402
import Part  # noqa: E402
import MeshPart  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import accessories as AC  # noqa: E402  (read-only: hook interface constants; build() is not run)
import stable_export as SE  # noqa: E402
from params import DOWEL_R, AXIS_Y  # noqa: E402

CAD = ROOT / 'cad/accessories'
PRINT = ROOT / 'print/accessories'
V = A.Vector

# ------------------------------------------------------------------ hook interface (from accessories.py)
SB = AC.FRONT_SETBACK                       # 5: the clamp-mounted hook sits 5 mm back
P = AC.P
FLANK_CLEARANCE = AC.HOOK_FLANK_CLEARANCE   # -0.05 per flank: the chosen press fit
PLATE_BACK_Y = P['TileBack'] - SB           # 23.3
PLATE_FRONT_Y = P['TileFront'] - SB         # 27.3
FACE_Y = P['ReceiverFace'] - SB             # 23.0 clamp front face
LOCK_Y = P['LockY'] - SB                    # 19.5
Z0, Z1 = P['TongueBottom'], P['TongueTop']  # -14 (bed, stop) .. +23
PLATE_HALF = 11.0                           # accessories.py HookPlate box: x -11 .. 11
COVER_SEAM_HALF = 11.3                      # accessories.py CoverHookSeam: the cover is open for |x| < 11.3
COVER_PLUG_L = 3.5                          # ACCESSORIES.md: the cover's plugs are 3.5 mm long
COVER_FRONT_Y = PLATE_FRONT_Y               # the cover face is flush with the plate (27.3)

# ------------------------------------------------------------------ pump (the maintainer's) and loads
BARREL_D = 35.1                             # MEASURED by the maintainer
RB = BARREL_D / 2
BARREL_D_RANGE = (35.0, 35.2)               # design range: +-0.05 per side round the measurement
THIN_TUBE = dict(d=(12.0, 16.0), gap=(1.0, 6.0))   # estimated from the photo: second tube, toward the room
PUMP_MASS = 2.0                             # kg, estimate (not yet weighed); load checks use LOAD_MASS
LOAD_MASS = 2.5                             # kg: 2 kg + 25 %
LOAD_DYNAMIC = 2.0                          # setting the pump down onto the ring
G = 9.81
MU_RANGE = (0.0, 0.5)                       # PETG on the barrel's paint: unknown, so 0 .. 0.5
# How much bigger a side Andrey's printer makes this ring's inner contour than CAD. The TIGHT case is printed
# exactly to CAD (0.00): no evidence proves the ring prints loose. The ring coupon cannot: its slices are 8 mm tall,
# so they push in with 22 % of the full holder's force (printed exactly to CAD, the 3-notch slice needs only ~8 N),
# and "too loose" cannot tell a dimensional error from low stiffness. 'nominal' (+0.20) and 'loose' (+0.30) are
# ESTIMATES from the dovetail / knob coupons and his ring-coupon impression; they set the as-printed forces and the
# loose-case hold and hug, never the strain or force screens.
PRINT_OFFSET = dict(tight=0.00, nominal=0.20, loose=0.30)
PRINT_OFFSET_STATUS = dict(tight='printed exactly to CAD (no assumption)', nominal='estimate', loose='estimate')
COUPON_TEST = dict(date='2026-10-29', coupon='print/accessories/ring-coupon.stl (ebe47d2)',
                   fits={1: +0.20, 2: 0.0, 3: -0.20},
                   result='all three too loose; 3 notches (RING_FIT -0.20, bore Ø33.8, throat 27.5) the closest',
                   maintainer_words='model final model more aggressive than 3 notches option',
                   note='the slices are 8 mm tall, so their forces were 8/37 (22 %) of the full holder\'s: printed '
                        'exactly to CAD the 3-notch slice pushes in at only ~8 N. The test therefore cannot separate a '
                        'dimensional print error from low stiffness, and does not calibrate the print offset.',
                   decision='full holder at RING_FIT -0.40, a full coupon step tighter than the 3-notch slice and '
                            'inside every screen printed exactly to CAD; if it still feels loose, -0.50 is the next step '
                            '(it needs the ring to print >= ~0.10 a side loose to pass the screens)')

# ------------------------------------------------------------------ material: Bambu Lab PETG Basic
# Bambu Filament Technical Data Sheet V3.0, PETG Basic (store.bblcdn.com, Bambu_PETG_Basic_Technical_Data_Sheet.pdf):
# specimens printed on an X1C, 255 °C, 150 mm/s, 100 % infill. X-Y = along the layers (the arms bend in X-Y).
PETG_BASIC = dict(tds='Bambu PETG Basic TDS V3.0', density=1.25, tg_c=69, hdt_c_1_8mpa=68,
                  E_tensile_xy=2780, E_tensile_z=2550, sigma_tensile_xy=51, sigma_tensile_z=35,
                  elong_break_xy=9.5, elong_break_z=5.2, E_flex_xy=1950, E_flex_xy_sd=50, E_flex_z=1740,
                  sigma_flex_xy=75, sigma_flex_z=56)
E_NOM = PETG_BASIC['E_flex_xy']             # 1950 MPa: the arms bend, so the flexural modulus
E_RANGE = (0.9 * E_NOM, 1.1 * E_NOM)        # +-10 %: the TDS +-50 plus print and room-temperature spread (allowance)
EPS_FLEX = PETG_BASIC['sigma_flex_xy'] / PETG_BASIC['E_flex_xy']   # 3.85 %: linear strain at the flexural strength
# SCREENING LIMITS - NOT PROVEN: NEEDS TEST. The TDS gives static strengths only: no fatigue, creep or stress-
# relaxation data for PETG Basic, and Covestro's repetition factor is for moulded resins, it does not set PETG's
# starting allowable. These limits are judgement from the static data; VALIDATION_TESTS are what proves them.
LIMIT_STATUS = 'screening limit, not proven: needs test'
# Short-term (snap) strain: EPS_FLEX x 0.6 (Covestro snap-fit guide's repeated / single-use ratio, borrowed)
# x 0.65 (printed part: the TDS Z / X-Y tensile ratio, 35 / 51, for seams, voids and layer notches) -> 1.5 %.
STRAIN_SNAP_MAX = round(0.6 * 0.65 * EPS_FLEX, 3)                   # 0.015
# Sustained (preload) strain: 0.5 % is ~10 MPa, 1/5 of the X-Y tensile strength and 1/8 of EPS_FLEX. Chosen low
# because PETG at room temperature (Tg 69 °C) creeps and relaxes under it; how much is not in the TDS.
STRAIN_HOLD_MAX = 0.005
# Hanging-load stresses. Sustained: 1/3 of the TDS strengths, along the layers (X-Y tensile 51) and across them
# (interlayer shear from the Z tensile strength by von Mises, 35 / sqrt 3 = 20.2). Momentary (setting the pump
# down: a second, no creep, the x 2 dynamic factor already in the load): the interlayer shear strength / 1.5.
SHEAR_Z = PETG_BASIC['sigma_tensile_z'] / math.sqrt(3)
LOAD_LIMITS = dict(sigma=round(PETG_BASIC['sigma_tensile_xy'] / 3, 1), tau=round(SHEAR_Z / 3, 1),
                   tau_momentary=round(SHEAR_Z / 1.5, 1), bearing=2.0)
LIMITS = dict(
    strain_snap=dict(value=STRAIN_SNAP_MAX, status=LIMIT_STATUS,
                     basis='Bambu PETG Basic TDS X-Y flexural strength / modulus (75 / 1950 = 3.85 %) x 0.6 (repeated '
                           'snapping, Covestro ratio, borrowed) x 0.65 (printed, Z / X-Y tensile)'),
    strain_hold=dict(value=STRAIN_HOLD_MAX, status=LIMIT_STATUS,
                     basis='~10 MPa = 1/5 of the X-Y tensile strength, 1/8 of 3.85 %; PETG creep / relaxation at '
                           'room temperature is not in the TDS'),
    tau_sustained=dict(value=LOAD_LIMITS['tau'], status=LIMIT_STATUS,
                       basis='Z tensile 35 / sqrt 3 = 20.2 MPa interlayer shear, / 3, for the 2.5 kg hang'),
    tau_momentary=dict(value=LOAD_LIMITS['tau_momentary'], status=LIMIT_STATUS,
                       basis='20.2 MPa / 1.5 for setting the pump down (x 2 dynamic already in the load, < 1 s)'),
    sigma=dict(value=LOAD_LIMITS['sigma'], status=LIMIT_STATUS, basis='X-Y tensile 51 / 3'),
)
# The physical tests that prove (or move) the screening limits; for the docs batch.
VALIDATION_TESTS = [
    'Coupon (done 2026-10-29, COUPON_TEST): all three slices too loose, the 3-notch (-0.20) the closest; the full '
    'holder is printed at RING_FIT -0.40. If it still feels loose, print -0.50.',
    'Hold (sustained strain): leave the 3-notch slice (the tightest printed so far) clamped on the barrel 48 h at room '
    'temperature, then check it still grips with no wobble (it must not rock or turn freely) and shows no whitening.',
    'Hang (sustained load): hang the pump in the full holder for 1 week; then no wobble, no whitening at the arm '
    'roots or lips, the lip ends no lower than the ring top, the clamp not slipped on the rod.',
    'Snap (short-term strain): take the pump out and put it back 20 times, a firm push from up to 3 mm off-centre; '
    'no whitening or cracks on the arms.',
]
MODEL_NOTES = [
    'Contact normals are taken on the undeformed outline (small-deflection model).',
    'The barrel enters square to the ring: no tilted entry is modelled.',
    'Coupon slice 1 (RING_FIT +0.20) has zero preload on the smallest barrel (35.0) printed 0.20 loose: it is the '
    'looser bracket by design.',
    'The coupon slices are 8 mm tall: their snap and hug forces are 8/37 (22 %) of the 37 mm full holder\'s.',
]

# ------------------------------------------------------------------ design
# RING_FIT: mm a side the ring's inner contour (bore AND throat together) sits outside DESIGN's preload / delta
# (+ = looser). The single fit parameter. -0.40: Andrey's coupon (COUPON_TEST) was too loose even at -0.20; -0.40 is
# a full step tighter and passes every screen printed exactly to CAD. -0.50 printed to CAD fails them (0.54 %
# sustained > 0.5 %, 83 N push > 80 N, 1.51 % rigid snap > 1.5 %).
RING_FIT = -0.40
COUPON_FITS = {1: +0.20, 2: 0.0, 3: -0.20}  # the printed coupon's notches -> RING_FIT (the record of his test)
COUPON_H = 8.0                              # coupon slice height (forces scale with height: x 8/37 of the part)
DESIGN: dict[str, Any] = dict(
    item_diameter=BARREL_D, height=37.0,  # measured item; ring height is independent of the hook interface
    extension=30.0,       # only the straight web grows; the ring and the complete hook interface stay unchanged
    preload=0.45,          # bore Ø34.2: 0.45 radial a side under the Ø35.1 barrel (CAD); ~0.30 as Andrey prints
    delta=3.60,            # throat 27.9: each arm opens 3.6 to pass Ø35.1 (CAD); the first print had 1.1 (32.9)
    throat_r=3.2,          # inner radius of the throat bend: the snap contact (convex, smooth)
    t_root=3.4,            # arm wall at the root (torsion under the hanging head peaks here)
    t_tip=2.0,             # arm wall at the throat and in the lip
    taper=(0.5, 40.0),     # deg: taper starts this far past the root fillet, ends this far before the throat
    neck_half=3.0,         # neck x +-3
    neck_round=0.8,        # fillet neck flank -> plate front
    root_round=2.5,        # fillet neck flank -> arm outer surface (the arm root)
    lip_len=8.0, lip_angle=50.0,   # lead-in lips: 8 mm, 50 deg off the push direction (mouth ~42, the thin tube clears)
    cover_travel=COVER_PLUG_L + 0.5,
    neck_clear=0.3,        # min straight neck flank between the two neck fillets
    top_round=0.6,         # R on every top edge of the ring (the head rests on the top face)
    bed_chamfer=0.5,       # 45 deg on every bottom edge of the ring (elephant foot off the barrel)
)
# ------------------------------------------------------------------ the ring's section by item diameter
# The ring rule (generator README "Generic holder dimensions", from a range study). One rule, the same in the generator (holderParams.ts
# ringSection): from Ø35 up the section is DESIGN's, exactly (Ø35..40 are today's parts; the default is today's part,
# byte for byte, built from DESIGN itself). Below Ø35 every dimension is interpolated between the study's Ø24 anchor
# and DESIGN's values, placed at Ø35 (the study's a = (min(D, 35.1) - 24) / 11.1 would move Ø35..35.1 off today's
# parts), linear in D and extrapolated below Ø24, then the study's extra rules: preload >= 0.40, opening >= 0.90,
# top round >= 0.05, throat radius >= tip wall + 0.5. Nothing else is scaled: the hook interface, the 0.8 neck round,
# the 0.3 straight neck, the 50 deg lips, the cover's 4 mm travel and the taper (0.5 deg past the root fillet, 40 deg
# before the throat) stay. Preload and opening are the effective values at the default RING_FIT; ring_design() keeps
# DESIGN's representation (CAD at RING_FIT 0, the printer's fit applied once by derive), so RING_FIT has one meaning at
# every diameter. The minimum reach comes from derive on the real section (its cover and neck rounds), the cover's
# square root guarded for a ring wholly inside the cover seam.
RULE_SMALL, RULE_FULL = 24.0, 35.0          # the rule's anchors: the study's Ø24, and today's section from Ø35 up
SECTION_SMALL = dict(preload=0.46, delta=2.00, t_root=2.50, t_tip=1.65, throat_r=2.20, root_round=1.70, neck_half=2.50,
                     lip_len=5.65, height=42.0, reach=36.4, top_round=0.10, bed_chamfer=0.35)   # the study's Ø24 anchor
SECTION_FULL = dict(preload=0.85, delta=4.00, t_root=3.40, t_tip=2.00, throat_r=3.20, root_round=2.50, neck_half=3.00,
                    lip_len=8.00, height=37.0, reach=53.2, top_round=0.60, bed_chamfer=0.50)    # DESIGN, effective
assert abs(SECTION_FULL['preload'] - (DESIGN['preload'] - RING_FIT)) < 1e-12 \
    and abs(SECTION_FULL['delta'] - (DESIGN['delta'] - RING_FIT)) < 1e-12 \
    and all(SECTION_FULL[k] == DESIGN[k] for k in SECTION_FULL if k in DESIGN and k not in ('preload', 'delta')), \
    'SECTION_FULL is not DESIGN'
RULE_CAPS = dict(preload=0.40, delta=0.90, top_round=0.05)   # the study's floors (they bind below about Ø20)
THROAT_OVER_TIP = 0.5                       # throat radius >= tip wall + 0.5 (derive asserts it)
# The offered item diameters in load classes, each with its own range, section rule and design mass (the load checks'
# LOAD_MASS today). One class now; a lighter class below its lower end (the maintainer's decision of 2026-11-28, under
# study) is one more entry with its own anchors, mass and limits, and ring_section / ring_class pick it by diameter.
RING_CLASSES = (dict(name='standard', items=(23.0, 40.0), anchors=(RULE_SMALL, RULE_FULL), small=SECTION_SMALL,
                     full=SECTION_FULL, load_mass=LOAD_MASS),)
RING_ITEM_RANGE = (min(c['items'][0] for c in RING_CLASSES), max(c['items'][1] for c in RING_CLASSES))


def ring_class(D):
    """The load class offering an item of diameter D (None: outside the offered range)."""
    return next((c for c in RING_CLASSES if c['items'][0] - 1e-9 <= D <= c['items'][1] + 1e-9), None)


def ring_section(D) -> dict[str, float]:
    """The rule: the ring's section for an item of diameter D (mm), preload and opening a side at the default fit.
    Outside the offered range (the negatives): the standard class's rule, extrapolated with its floors."""
    c = ring_class(D) or RING_CLASSES[0]
    small, full = c['small'], c['full']
    lo, hi = c['anchors']
    if D >= hi:
        return dict(full, reach=full['reach'] - 1.5 * max(0.0, D - 38.0))   # today's reach cut above Ø38
    a = (D - lo) / (hi - lo)
    s = {k: full[k] * a + small[k] * (1 - a) for k in small}
    for k, floor in RULE_CAPS.items():
        s[k] = max(floor, s[k])
    s['throat_r'] = max(s['t_tip'] + THROAT_OVER_TIP, s['throat_r'])
    return s


def ring_design(D, **override) -> dict[str, Any]:
    """DESIGN for an item of diameter D: DESIGN itself at the default, else the rule's section (preload / delta at
    RING_FIT 0, as DESIGN keeps them) with the rule's height and reach. `override`: a deliberately other design."""
    if D == DESIGN['item_diameter'] and not override:      # (not BARREL_D: the holder suite rebinds it to its item)
        return dict(DESIGN)
    s = ring_section(D)
    if D >= RULE_FULL:                      # today's section exactly (DESIGN's own numbers), the rule's reach
        d = dict(DESIGN, item_diameter=D, reach=s['reach'])
    else:
        d = dict(DESIGN, item_diameter=D, **{k: v for k, v in s.items() if k not in ('preload', 'delta')},
                 preload=s['preload'] + RING_FIT, delta=s['delta'] + RING_FIT)
    d.update(override)
    return d


RULE_SPECIMENS = (15.0, 20.0, 22.5, 23.0, 24.0, 25.0, 30.0, 34.9, 35.0, 35.1, 40.0)


def rule_record() -> dict[str, Any]:
    """The rule as built: its classes and anchors, the offered range, the section at RULE_SPECIMENS (ring-holder.json)."""
    return dict(classes=[{k: (list(v) if isinstance(v, tuple) else v) for k, v in c.items()} for c in RING_CLASSES],
                caps=RULE_CAPS, throat_over_tip=THROAT_OVER_TIP, range=list(RING_ITEM_RANGE),
                sections={f'{D:g}': ring_section(D) for D in RULE_SPECIMENS})


def cases_for(D):
    """CASES for an item of diameter D (its tolerance +-0.1 as the default's BARREL_D_RANGE): CASES itself at the default."""
    if D == DESIGN['item_diameter']:
        return CASES
    return {name: dict(c, d_barrel=D + {'nominal': 0.0, 'loose': -0.1, 'tight': 0.1}[name]) for name, c in CASES.items()}


# The coupon as printed (ebe47d2), frozen so print/accessories/ring-coupon.stl stays the record of the test.
COUPON_DESIGN = dict(preload=0.45, delta=3.60, throat_r=3.2, t_root=3.4, t_tip=2.0, taper=(0.5, 40.0), neck_half=3.0,
                     neck_round=0.8, root_round=2.5, lip_len=8.0, lip_angle=50.0, cover_travel=COVER_PLUG_L + 0.5,
                     neck_clear=0.3, top_round=0.6, bed_chamfer=0.5)


def derive(d, fit=None) -> dict[str, Any]:
    """Derived ring layout: bore, throat, OY, throat angle, bend and root-fillet centres."""
    d = dict(d)
    fit = RING_FIT if fit is None else fit
    d['fit'] = fit
    d['item_diameter'] = d.get('item_diameter', BARREL_D)
    d['height'] = d.get('height', 37.0)
    d['bore_r'] = d['item_diameter'] / 2 - d['preload'] + fit
    w = d['item_diameter'] / 2 - d['delta'] + fit                             # throat half-width (inner extreme of the round)
    Ri, rho, tt, tr = d['bore_r'], d['throat_r'], d['t_tip'], d['t_root']
    assert rho >= tt + 0.5, 'throat_r must leave >= 0.5 on the outer bend'
    assert 2 * d['top_round'] < tt, 'top rounds would consume the thinnest wall'
    d['th1'] = math.pi - math.asin((w + rho) / (Ri + rho))
    Ro = Ri + tr
    wn, rf, rp = d['neck_half'], d['root_round'], d['neck_round']
    # (guarded: a small ring may lie wholly inside the cover seam, where the cover's 4 mm travel alone sets it)
    oy_cover = COVER_FRONT_Y + d['cover_travel'] + math.sqrt(max(0.0, Ro**2 - COVER_SEAM_HALF**2))
    oy_neck = PLATE_FRONT_Y + rp + d['neck_clear'] + math.sqrt((Ro + rf)**2 - (wn + rf)**2)
    d['extension'] = d.get('extension', 0.0)  # the printed coupon keeps its original short neck
    minimum_axis = math.ceil(max(oy_cover, oy_neck) * 2) / 2
    if 'reach' in d:
        d['extension'] = d['reach'] + PLATE_FRONT_Y - minimum_axis
        assert d['extension'] >= -1e-9, 'reach blocks the cover or leaves no straight neck between rounds'
        d['extension'] = max(0.0, d['extension'])
    d['OY'] = minimum_axis + d['extension']
    d['minimum_reach'] = minimum_axis - PLATE_FRONT_Y
    d['oy_cover'], d['oy_neck'] = oy_cover, oy_neck
    O = np.array([0.0, d['OY']])
    cf = np.array([wn + rf, d['OY'] - math.sqrt((Ro + rf)**2 - (wn + rf)**2)])
    d['root_fillet_c'] = cf
    d['thT'] = math.atan2(cf[0], O[1] - cf[1])            # arm outer tangent point of the root fillet
    d['th_ts'] = d['thT'] + math.radians(d['taper'][0])
    d['th_te'] = d['th1'] - math.radians(d['taper'][1])
    u1 = np.array([math.sin(d['th1']), -math.cos(d['th1'])])
    d['Cb'] = O + (Ri + rho) * u1                          # throat bend centre
    d['phi0'] = math.atan2(-u1[1], -u1[0])
    d['turn'] = math.radians(d['lip_angle']) + d['th1'] - math.pi / 2
    d['h'] = np.array([math.sin(math.radians(d['lip_angle'])), math.cos(math.radians(d['lip_angle']))])
    d['throat_half'] = w
    return d


def t_of(d, th):
    """Arm wall thickness (bore to outer surface) at angle th from the back."""
    a, b = d['th_ts'], d['th_te']
    if th <= a:
        return d['t_root']
    if th >= b:
        return d['t_tip']
    s = 0.5 * (1 + math.cos(math.pi * (th - a) / (b - a)))
    return d['t_tip'] + (d['t_root'] - d['t_tip']) * s


def _u(th):
    return np.array([math.sin(th), -math.cos(th)])


def _v(p, z=0.0):
    return V(float(p[0]), float(p[1]), z)


def ring_profile(d):
    """Closed plan face of neck + ring + lips, z = 0 (both halves)."""
    O = np.array([0.0, d['OY']])
    Ri, rho, tt, tr = d['bore_r'], d['throat_r'], d['t_tip'], d['t_root']
    Ro = Ri + tr
    wn, rf, rp = d['neck_half'], d['root_round'], d['neck_round']
    Py = PLATE_FRONT_Y
    z = V(0, 0, 1)

    def arc(c, r, a0, a1):          # CCW from a0 to a1 (radians)
        return Part.ArcOfCircle(Part.Circle(_v(c), z, r), a0, a1).toShape()

    right = []
    right.append(arc((wn + rp, Py + rp), rp, math.pi, 1.5 * math.pi))                      # neck -> plate fillet
    cf = d['root_fillet_c']
    right.append(Part.LineSegment(V(wn, Py + rp, 0), V(wn, cf[1], 0)).toShape())            # neck flank
    aT = math.atan2(O[1] - cf[1], O[0] - cf[0])
    right.append(arc(cf, rf, aT, math.pi))                                                  # root fillet
    if d['th_ts'] - d['thT'] > 1e-6:
        right.append(arc(O, Ro, d['thT'] - math.pi / 2, d['th_ts'] - math.pi / 2))          # root wall
    pts = [O + (Ri + t_of(d, th)) * _u(th) for th in np.linspace(d['th_ts'], d['th_te'], 31)]
    bs = Part.BSplineCurve()
    bs.interpolate(Points=[_v(p) for p in pts], InitialTangent=_v(np.array([math.cos(d['th_ts']), math.sin(d['th_ts'])])),
                   FinalTangent=_v(np.array([math.cos(d['th_te']), math.sin(d['th_te'])])))
    right.append(bs.toShape())                                                              # taper
    right.append(arc(O, Ri + tt, d['th_te'] - math.pi / 2, d['th1'] - math.pi / 2))          # thin wall to throat
    Cb, phi0, turn, h, L = d['Cb'], d['phi0'], d['turn'], d['h'], d['lip_len']
    right.append(arc(Cb, rho - tt, phi0 - turn, phi0))                                      # outer bend
    dend = np.array([math.cos(phi0 - turn), math.sin(phi0 - turn)])
    po, pi_ = Cb + (rho - tt) * dend, Cb + rho * dend
    right.append(Part.LineSegment(_v(po), _v(po + L * h)).toShape())                          # lip outer
    ce = Cb + (rho - tt / 2) * dend + L * h
    right.append(Part.Arc(_v(po + L * h), _v(ce + tt / 2 * h), _v(pi_ + L * h)).toShape())    # lip end round
    right.append(Part.LineSegment(_v(pi_ + L * h), _v(pi_)).toShape())                       # lip inner
    right.append(arc(Cb, rho, phi0 - turn, phi0))                                           # throat round
    left = [e.mirror(V(0, 0, 0), V(1, 0, 0)) for e in right]
    centre = [Part.LineSegment(V(-(wn + rp), Py, 0), V(wn + rp, Py, 0)).toShape(),          # on the plate front
              arc(O, Ri, -d['th1'] - math.pi / 2, d['th1'] - math.pi / 2)]                 # bore
    wire = Part.Wire(Part.__sortEdges__(right + left + centre))
    assert wire.isClosed(), 'ring profile not closed'
    return Part.Face(wire)


def hook_interface(clearance=FLANK_CLEARANCE):
    """hook-j's tongue, plate and captive M3 nut, as accessories.py builds them, placed (setback)."""
    inset = clearance * math.sqrt(58) / 7
    rear_x = 8 - 3 * .3 / 7 - inset
    front_x = 5 - 3 * .3 / 7 - inset
    pts = [(-rear_x, 21.3), (rear_x, 21.3), (front_x, 28.3), (-front_x, 28.3)]
    poly = Part.makePolygon([V(x, y, -14) for x, y in pts] + [V(pts[0][0], pts[0][1], -14)])
    tongue = Part.Face(poly).extrude(V(0, 0, 40))
    tongue = tongue.common(Part.makeCylinder(23, 8, V(0, 21, 0), V(0, 1, 0)))
    edges = [e for e in tongue.Edges if abs(e.BoundBox.ZMin + 14) < 1e-6 and e.BoundBox.ZLength < 1e-6]
    tongue = tongue.makeChamfer(.4, edges)
    plate = Part.makeBox(22, 4, 40, V(-11, 28.3, -14)).common(Part.makeCylinder(23, 4, V(0, 28.3, 0), V(0, 1, 0)))
    body = tongue.fuse(plate).removeSplitter()
    body = body.cut(Part.makeCylinder(1.65, 9, V(0, 24.5, -15), V(0, 0, 1)))
    r = 5.7 / math.sqrt(3)
    hexw = Part.makePolygon([V(r * math.cos(k * math.pi / 3), 24.5 + r * math.sin(k * math.pi / 3), -11) for k in range(7)])
    pocket = Part.Face(hexw).extrude(V(0, 0, 2.8))
    slot = Part.makeBox(6.5817931, 5, 2.8, V(-3.29089655, 19.5, -11))
    body = body.cut(pocket.fuse(slot))
    ramp_w = Part.makePolygon([V(-3.29, y, z) for y, z in [(21.3, -11), (21.65, -11), (21.65, -10.45), (21.3, -10.8), (21.3, -11)]])
    body = body.fuse(Part.Face(ramp_w).extrude(V(6.58, 0, 0))).removeSplitter()
    body.translate(V(0, -SB, 0))
    return body


def ring_solid(d, z0=Z0, height=None):
    """Neck + ring + lips, z z0 .. z0 + height, top edges rounded, bottom edges chamfered."""
    height = d['height'] if height is None else height
    ring = ring_profile(d).extrude(V(0, 0, height))
    ring.translate(V(0, 0, z0))
    z1 = z0 + height
    back = lambda e: e.BoundBox.YMax < PLATE_FRONT_Y + 1e-4     # noqa: E731  the edge on the plate front
    top = [e for e in ring.Edges if abs(e.BoundBox.ZMin - z1) < 1e-6 and e.BoundBox.ZLength < 1e-6 and not back(e)]
    ring = ring.makeFillet(d['top_round'], top)
    bot = [e for e in ring.Edges if abs(e.BoundBox.ZMax - z0) < 1e-6 and e.BoundBox.ZLength < 1e-6 and not back(e)]
    ring = ring.makeChamfer(d['bed_chamfer'], bot)
    return ring


def build_shape(design=None, clearance=FLANK_CLEARANCE, fit=None):
    d = derive(design or DESIGN, fit)
    part = hook_interface(clearance).fuse(ring_solid(d)).removeSplitter()
    assert part.isValid() and len(part.Solids) == 1, 'Ring holder is not one valid solid'
    return part, d


# ------------------------------------------------------------------ fit coupon
COUPON_BLOCK_Y = (21.3, PLATE_FRONT_Y)      # root block behind the neck (plate + tongue depth): holds the neck as the part does
COUPON_PITCH = 60.0


def coupon_slice(fit, notches, design=None):
    """One COUPON_H slice of the ring at `fit`, on a 22 x 6 root block with `notches` vertical notches on its back."""
    d = derive(design or DESIGN, fit)
    ring = ring_solid(d, 0.0, COUPON_H)
    block = Part.makeBox(2 * PLATE_HALF, COUPON_BLOCK_Y[1] - COUPON_BLOCK_Y[0], COUPON_H,
                         V(-PLATE_HALF, COUPON_BLOCK_Y[0], 0))
    for j in range(notches):
        x = (j - (notches - 1) / 2) * 2.4
        block = block.cut(Part.makeBox(0.8, 1.0, COUPON_H + 2, V(x - 0.4, COUPON_BLOCK_Y[0] - 0.01, -1)))
    s = block.fuse(ring).removeSplitter()
    assert s.isValid() and len(s.Solids) == 1, f'coupon slice {notches} is not one valid solid'
    return s, d


def build_coupon(design=None):
    solids, layout = [], {}
    for k, (n, fit) in enumerate(sorted(COUPON_FITS.items())):
        s, d = coupon_slice(fit, n, design or COUPON_DESIGN)
        s.translate(V((k - 1) * COUPON_PITCH, 0, 0))
        solids.append(s)
        layout[n] = dict(fit=fit, bore_d=2 * d['bore_r'], throat=2 * d['throat_half'],
                         preload_per_side=RB - d['bore_r'], opening_per_side=RB - d['throat_half'])
    return Part.makeCompound(solids), layout


# ------------------------------------------------------------------ snap model on the real section
def section_polygons(shape, z):
    """Closed polygons of the solid's plan section at height z."""
    polys = []
    for w in shape.slice(V(0, 0, 1), z):
        pts = np.array([(p.x, p.y) for p in w.discretize(Distance=0.04)])
        polys.append(pts)
    return polys


def _ray_hits(polys, O, th):
    dvec = _u(th)
    hits = []
    for pts in polys:
        a, b = pts, np.roll(pts, -1, axis=0)
        e = b - a
        den = dvec[0] * (-e[:, 1]) - dvec[1] * (-e[:, 0])
        ok = np.abs(den) > 1e-12
        ao = a - O
        r = np.where(ok, (ao[:, 0] * (-e[:, 1]) - ao[:, 1] * (-e[:, 0])) / np.where(ok, den, 1), -1)
        s = np.where(ok, (dvec[0] * ao[:, 1] - dvec[1] * ao[:, 0]) / np.where(ok, den, 1), -1)
        m = ok & (r > 0) & (s >= 0) & (s < 1)
        hits.extend(r[m].tolist())
    return sorted(hits)


def winkler(ri, t):
    """Curved rectangular beam: inner / outer fibre stress over the straight-beam 6M/(b t^2)."""
    ro = ri + t
    rn = t / math.log(ro / ri)
    e = (ri + t / 2) - rn
    k_in = (rn - ri) * t / (6 * e * ri)
    k_out = (ro - rn) * t / (6 * e * ro)
    return k_in, k_out


def snap_model(shape, d, z=None, n=400) -> dict[str, Any]:
    """Right-arm beam: stations from the back (th = 0) to the lip end, section measured on `shape`;
    contact candidates = the right half of the real section outline in front of the plate."""
    z = Z0 + d['height'] / 2 if z is None else z
    # The straight web is a separate beam, not a very thick radial ring station. Clip at the
    # translated original neck root so the unchanged ring keeps its measured flexural model.
    root_y = PLATE_FRONT_Y + d['extension']
    shape = shape.common(Part.makeBox(200, 200, 100, V(-100, root_y, -50)))
    # A translated interface is the rigid fixture for this ring-only calculation. It supplies
    # the original rigid-back stations; it is never exported. Web flexibility is in support_report.
    fixture = hook_interface()
    # Include the old 0.8 mm mounting round in the fixture: it is part of the web boundary,
    # not the flexible ring. Otherwise a radial ray switches from the fictitious plate edge
    # to the straight web at a different station and spuriously changes the snap forces.
    local_design = dict(d, extension=0.0)
    local_design.pop('reach', None)
    local = derive(local_design, d['fit'])
    root_round = ring_solid(local).common(Part.makeBox(100, d['neck_round'], 100,
                                                    V(-50, PLATE_FRONT_Y, -50)))
    fixture = fixture.fuse(root_round)
    fixture.translate(V(0, d['extension'], 0))
    shape = shape.fuse(fixture).removeSplitter()
    polys = section_polygons(shape, z)
    O = np.array([0.0, d['OY']])
    Ri = d['bore_r']
    xs, ts, kin, kout = [], [], [], []
    for th in np.linspace(0.0, d['th1'], n):
        r = [h for h in _ray_hits(polys, O, th) if h > Ri - 0.3]
        r_in, r_out = r[0], r[1]
        t = r_out - r_in
        xs.append(O + (r_in + r_out) / 2 * _u(th)); ts.append(t)
        ki, ko = winkler(r_in, t)
        kin.append(ki); kout.append(ko)
    Cb, rho, tt = d['Cb'], d['throat_r'], d['t_tip']
    rc = rho - tt / 2
    for p in np.linspace(0, d['turn'], 40)[1:]:
        ph = d['phi0'] - p
        xs.append(Cb + rc * np.array([math.cos(ph), math.sin(ph)])); ts.append(tt); kin.append(1.0); kout.append(1.0)
    last = xs[-1].copy()
    for s in np.linspace(0, d['lip_len'], 30)[1:]:
        xs.append(last + s * d['h']); ts.append(tt); kin.append(1.0); kout.append(1.0)
    xs = np.array(xs); ts = np.array(ts)
    ds = np.concatenate([[0], np.linalg.norm(np.diff(xs, axis=0), axis=1)])
    pts = np.vstack(polys)
    pts = pts[(pts[:, 0] > 0.3) & (pts[:, 1] > root_y + 1.0)]
    keep = [0]
    for i in range(1, len(pts)):
        if np.linalg.norm(pts[i] - pts[keep[-1]]) > 0.15:
            keep.append(i)
    pts = pts[keep]
    th = np.arctan2(pts[:, 0], O[1] - pts[:, 1])           # stations by angle on the arc, by distance on bend/lip
    arcst = np.clip(np.rint(th / d['th1'] * (n - 1)), 0, n - 1).astype(int)
    tail = np.array([n + int(np.argmin(np.linalg.norm(xs[n:] - q, axis=1))) for q in pts])
    st = np.where(th <= d['th1'], arcst, tail)
    rigid = ts[st] > 2.5 * d['t_root']                      # neck block: the barrel seats on it
    return dict(xs=xs, t=ts, ds=ds, kin=np.array(kin), kout=np.array(kout), cp=pts, cst=st, rigid=rigid,
                O=O, b=d['height'], d=d, _cum={})


def _cum(model, dt, E):
    key = (round(dt, 6), round(E, 3))
    if key not in model['_cum']:
        xs, t, ds = model['xs'], model['t'] + dt, model['ds']
        w = ds / (E * model['b'] * t**3 / 12)
        X, Y = xs[:, 0], xs[:, 1]
        model['_cum'][key] = np.stack([np.cumsum(w), np.cumsum(X * w), np.cumsum(Y * w),
                                       np.cumsum(X * X * w), np.cumsum(Y * Y * w), np.cumsum(X * Y * w)])
    return model['_cum'][key]


def _points(model, err):
    """Contact outline printed `err` bigger a side (radially from the bore centre)."""
    P_, O = model['cp'], model['O']
    r = P_ - O
    return P_ + err * r / np.linalg.norm(r, axis=1)[:, None]


def contacts(model, c, rb, mu, v, E, dt=0.0, err=0.0):
    """All contacts of the right arm with the barrel circle (centre c, radius rb) moving along v:
    active-set solve of N >= 0, gap >= 0. Returns None or dict(N, Q, s, f, pen)."""
    P_ = _points(model, err)
    rel = P_ - c
    dist = np.linalg.norm(rel, axis=1)
    pen = rb - dist
    cand = np.where((pen > -0.02) & ~model['rigid'])[0]
    if len(cand) == 0 or pen[cand].max() <= 0:
        return None
    n = rel[cand] / dist[cand][:, None]
    vt = v[None, :] - (n @ v)[:, None] * n
    nt = np.linalg.norm(vt, axis=1)
    tau = np.where(nt[:, None] > 1e-9, vt / np.maximum(nt, 1e-9)[:, None], 0.0)
    f = n + mu * tau                                        # force on the ring: normal + friction along the motion
    Q, s = P_[cand], model['cst'][cand]
    S = _cum(model, dt, E)

    def coef(u):                                            # moment at a station X of a unit force u at Q = a + bx X + by Y
        return Q[:, 0] * u[:, 1] - Q[:, 1] * u[:, 0], -u[:, 1], u[:, 0]
    an, bxn, byn = coef(n)
    af, bxf, byf = coef(f)
    k = np.minimum(s[:, None], s[None, :])
    S0, Sx, Sy, Sxx, Syy, Sxy = (S[q][k] for q in range(6))
    C = (an[:, None] * af[None, :] * S0 + (an[:, None] * bxf[None, :] + bxn[:, None] * af[None, :]) * Sx
         + (an[:, None] * byf[None, :] + byn[:, None] * af[None, :]) * Sy + bxn[:, None] * bxf[None, :] * Sxx
         + byn[:, None] * byf[None, :] * Syy + (bxn[:, None] * byf[None, :] + byn[:, None] * bxf[None, :]) * Sxy)
    p = pen[cand]
    act = [int(np.argmax(p))]
    for _ in range(60):
        NA = np.linalg.solve(C[np.ix_(act, act)], p[act])
        if (NA < 0).any() and len(act) > 1:
            act.pop(int(np.argmin(NA))); continue
        r = p - C[:, act] @ NA
        j = int(np.argmax(r))
        if r[j] <= 1e-4 or j in act:
            break
        act.append(j)
    N = np.clip(np.linalg.solve(C[np.ix_(act, act)], p[act]), 0, None)
    return dict(N=N, Q=Q[act], s=s[act], f=f[act], pen=p[act])


def arm_strain(model, sol, dt, E):
    """Peak tension / compression strain along the arm for the solved contact forces."""
    xs, t = model['xs'], model['t'] + dt
    M = np.zeros(len(xs))
    for Nj, Qj, sj, fj in zip(sol['N'], sol['Q'], sol['s'], sol['f']):
        r = Qj[None, :] - xs[:sj + 1]
        M[:sj + 1] += Nj * (r[:, 0] * fj[1] - r[:, 1] * fj[0])
    base = np.abs(M) * 6 / (E * model['b'] * t**2)
    tens = base * np.where(M < 0, model['kin'], model['kout'])      # M < 0 opens the arm: bore side in tension
    comp = base * np.where(M < 0, model['kout'], model['kin'])
    return tens, comp


def rigid_seat(model, rb, e=0.0, err=0.0):
    """Barrel-centre y where the barrel (at x = e) touches the rigid back."""
    P_ = _points(model, err)[model['rigid']]
    dx = P_[:, 0] - e
    ok = np.abs(dx) < rb
    return float(np.max(P_[ok, 1] + np.sqrt(rb**2 - dx[ok]**2)))


def seat(model, rb, err=0.0, dt=0.0, E=E_NOM):
    """Seated centre y (frictionless arm forces in balance, or on the rigid back) and the seated contacts."""
    down = np.array([0.0, -1.0])

    def pull_in(y):                                         # force of both arms on the barrel toward the back
        sol = contacts(model, np.array([0.0, y]), rb, 0.0, down, E, dt, err)
        return (2 * float(sol['N'] @ sol['f'][:, 1]) if sol is not None else 0.0), sol
    y0 = rigid_seat(model, rb, 0.0, err)
    lo = y0
    if pull_in(lo)[0] < 0:                                  # the arms push it off the back: find the balance
        hi = lo + 0.5
        while pull_in(hi)[0] < 0 and hi < y0 + 8:
            hi += 0.5
        for _ in range(25):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if pull_in(mid)[0] < 0 else (lo, mid)
        lo = hi
    return lo, pull_in(lo)[1]


def simulate(model, d_barrel=BARREL_D, err=0.0, dt=0.0, mu=0.3, e=0.0, E=E_NOM, steps=240, travel=28.0):
    """Barrel centre moves along x = e from `travel` in front of the seat to the seat (off-centre: to 1 mm in
    front of it). err: inner contour printed this much bigger a side (+ = looser); dt: arm wall error.
    Push / pull = what you push / pull with (N); eps = peak tension strain per position (both arms)."""
    rb = d_barrel / 2
    y_eq, seated = seat(model, rb, err, dt, E)
    y_end = y_eq if e == 0 else y_eq + 1.0
    ys = np.linspace(y_end + travel, y_end, steps)
    out = {k: np.zeros(steps) for k in ('push', 'pull', 'eps', 'comp', 'delta')}
    out['y'] = ys - model['O'][1]
    out['peak_station'] = 0
    best = -1.0
    for side in (1, -1):                                    # left arm = mirror image with the barrel at -e
        for direction in ('push', 'pull'):
            v = np.array([0.0, -1.0 if direction == 'push' else 1.0])
            for i, yb in enumerate(ys):
                sol = contacts(model, np.array([side * e, yb]), rb, mu, v, E, dt, err)
                if sol is None:
                    continue
                out[direction][i] += float(sol['N'] @ (sol['f'] @ v))
                tens, comp = arm_strain(model, sol, dt, E)
                if tens.max() > out['eps'][i]:
                    out['eps'][i] = tens.max()
                    if tens.max() > best:
                        best = tens.max(); out['peak_station'] = int(np.argmax(tens))
                out['comp'][i] = max(out['comp'][i], comp.max())
                out['delta'][i] = max(out['delta'][i], sol['pen'].max())
    out['seat_y'] = y_eq - model['O'][1]
    out['seat_back_y'] = rigid_seat(model, rb, 0.0, err) - model['O'][1]
    if seated is not None:
        tens, _ = arm_strain(model, seated, dt, E)
        out['seat'] = dict(hug=float(seated['N'].sum()), pull_in=2 * float(seated['N'] @ seated['f'][:, 1]),
                           eps=float(tens.max()), squeeze=float(seated['pen'].max()))
    else:
        out['seat'] = dict(hug=0.0, pull_in=0.0, eps=0.0, squeeze=0.0)
    return out


# Off-centre entry. The pump is held in the hand while its barrel goes in, so the barrel is free to move sideways
# against the hand's lateral stiffness: the lips and arms centre it. A human arm at the hand is of the order of
# 1 N/mm or softer sideways (assumption, not measured); the check uses K_HAND, 4 N/mm. A rigid fixture (k = inf)
# is not the use: there the entry must be centred within ~1 mm.
K_HAND = 4.0                # N/mm, lateral stiffness of the hand holding the pump (screening value)


def catch_range(d):
    """Half the mouth (between the lip-end inner edges) minus the barrel radius: the entry offsets the lips accept."""
    dend = np.array([math.cos(d['phi0'] - d['turn']), math.sin(d['phi0'] - d['turn'])])
    inner_end = d['Cb'] + d['throat_r'] * dend + d['lip_len'] * d['h']
    return float(inner_end[0] - d['item_diameter'] / 2)


def _both_arms(model, x, y, rb, mu, v, E, dt, err):
    """Contacts of the right arm (barrel at x) and the left arm (mirror: barrel at -x); the x force on the barrel."""
    R = contacts(model, np.array([x, y]), rb, mu, v, E, dt, err)
    L = contacts(model, np.array([-x, y]), rb, mu, v, E, dt, err)
    Fx = (-float(R['N'] @ R['f'][:, 0]) if R is not None else 0.0) + (float(L['N'] @ L['f'][:, 0]) if L is not None else 0.0)
    return Fx, R, L


def simulate_entry(model, e, k_hand=K_HAND, d_barrel=BARREL_D, err=0.0, dt=0.0, mu=0.3, E=E_NOM, steps=110,
                   travel=24.0):
    """Push in and pull out with the hand aiming e off-centre and holding the barrel through a lateral spring k_hand:
    at every step the barrel sits where the arms' and the hand's x forces balance (bracketed in [0, e]). The path
    ends 1 mm in front of the seat (the throat is passed; the bore centres the rest)."""
    rb = d_barrel / 2
    y_eq, _ = seat(model, rb, err, dt, E)
    ys = np.linspace(y_eq + 1.0 + travel, y_eq + 1.0, steps)
    out = dict(eps=0.0, push=0.0, pull=0.0, x_max=0.0, peak_station=0)
    for direction in ('push', 'pull'):
        v = np.array([0.0, -1.0 if direction == 'push' else 1.0])
        for y in (ys if direction == 'push' else ys[::-1]):
            g = lambda x: _both_arms(model, x, y, rb, mu, v, E, dt, err)[0] - k_hand * (x - e)   # noqa: E731
            a, b = 0.0, e
            ga, gb = g(a), g(b)
            if gb >= 0:                                   # nothing pushes it back from where the hand aims
                x = b
            elif ga <= 0:
                x = a
            else:                                         # Illinois on the bracket
                for _ in range(40):
                    x = (a * gb - b * ga) / (gb - ga)
                    gx = g(x)
                    if abs(gx) < 1e-3 or b - a < 1e-4:
                        break
                    if gx > 0:
                        a, ga = x, gx
                        gb /= 2
                    else:
                        b, gb = x, gx
                        ga /= 2
            _, R, L = _both_arms(model, x, y, rb, mu, v, E, dt, err)
            F = 0.0
            for sol in (R, L):
                if sol is None:
                    continue
                F += float(sol['N'] @ (sol['f'] @ v))
                tens, _ = arm_strain(model, sol, dt, E)
                if tens.max() > out['eps']:
                    out['eps'] = float(tens.max()); out['peak_station'] = int(np.argmax(tens))
                out['x_max'] = max(out['x_max'], abs(x))
            out[direction] = max(out[direction], F)
    return out


def entry_sweep(model, d, k_hand=K_HAND, offsets=None, cases=('nominal', 'tight'), table=None) -> dict[str, Any]:
    """Peak strain and forces for hand-held entry across the whole catch range (default: 1/3, 2/3 and all of it).
    table: the load cases (default CASES; cases_for(D) for another item diameter)."""
    table = CASES if table is None else table
    c = catch_range(d)
    offsets = offsets if offsets is not None else [c / 3, 2 * c / 3, c]
    rows = []
    for name in cases:
        mu = 0.5 if name == 'tight' else 0.3
        for e in offsets:
            r = simulate_entry(model, e, k_hand, mu=mu, **table[name])
            X = model['xs'][r['peak_station']]
            rows.append(dict(case=name, mu=mu, offset=e, k_hand=k_hand, eps=r['eps'], push=r['push'], pull=r['pull'],
                             barrel_x_max=r['x_max'], peak_theta_deg=math.degrees(math.atan2(X[0], model['O'][1] - X[1]))))
    return dict(catch=c, offsets=list(offsets), k_hand=k_hand, rows=rows, worst=max(rows, key=lambda r: r['eps']))


def snap_summary(model, **kw):
    r = simulate(model, **kw)
    st = r['peak_station']
    X = model['xs'][st]
    return dict(push_max=float(r['push'].max()), pull_max=float(r['pull'].max()),
                eps_max=float(r['eps'].max()), eps_comp_max=float(r['comp'].max()), opening_max=float(r['delta'].max()),
                peak_theta_deg=math.degrees(math.atan2(X[0], model['O'][1] - X[1])),
                seat_y=float(r['seat_y']), seat_back_y=float(r['seat_back_y']),
                hug_per_arm=r['seat']['hug'], seat_pull_in=r['seat']['pull_in'], seat_eps=r['seat']['eps'])


# Cases (err = a side the printed inner contour is bigger than CAD; dt = arm wall error):
OFFSET = 0.5                # off-centre entry the momentary strain limit covers
CASES = {
    # as Andrey's printer is ESTIMATED to make this ring (PRINT_OFFSET nominal), nominal barrel and walls
    'nominal': dict(d_barrel=BARREL_D, err=PRINT_OFFSET['nominal'], dt=0.0, E=E_NOM),
    # his printer at its loosest, the smallest barrel, thin walls, soft PETG: the hug and the hold must survive
    'loose': dict(d_barrel=BARREL_D_RANGE[0], err=PRINT_OFFSET['loose'], dt=-0.15, E=E_RANGE[0]),
    # printed exactly to CAD, the largest barrel, thick walls, stiff PETG: every strain and force screen
    'tight': dict(d_barrel=BARREL_D_RANGE[1], err=PRINT_OFFSET['tight'], dt=+0.15, E=E_RANGE[1]),
}


def snap_report(shape, d, table=None):
    """The seven snap / hold cases; table: the load cases (default CASES; cases_for(D) for another item diameter)."""
    table = CASES if table is None else table
    m = snap_model(shape, d)
    rep = {}
    for name, mus in (('nominal', (0.0, 0.3, 0.5)), ('loose', (0.0, 0.3)), ('tight', (0.5,))):
        for mu in mus:
            for e in ((0.0, OFFSET) if name == 'tight' else (0.0,)):
                rep[f'{name}_mu{mu}_e{e}'] = snap_summary(m, mu=mu, e=e, **table[name])
    return m, rep


# ------------------------------------------------------------------ hanging load
COG_AHEAD = 15.0            # assumed: the pump's centre of mass this far in front of the barrel axis (tube, gauge, hose)


def hanging_report(shape, d, model=None, lip_share=1.0):
    """Stresses for the pump hanging by its head on the ring top. The head bears on the ring top INCLUDING the
    lips: with the centre of mass COG_AHEAD in front of the barrel, a head that bore only behind the barrel would
    tip forward and lever the barrel out through the throat (head_on_back_only below). Two arm cases, each with
    the load on ONE lip end (lip_share of it; any split between the lips is covered):
      sustained: W_s = LOAD_MASS x g (24.5 N), judged by LOAD_LIMITS tau (6.7 MPa)
      set-down:  W_d = W_s x LOAD_DYNAMIC (49 N), judged by LOAD_LIMITS tau_momentary (13.5 MPa)
    Neck: all of W_d at the lip ends. Interface: W_d on the centre-of-mass line, against hook-j with W_d on its
    arm floor."""
    W_s = LOAD_MASS * G
    W = W_s * LOAD_DYNAMIC
    W_arm = W * lip_share
    # (1) neck: the whole load, applied at the lip ends (the farthest point the head can bear on)
    ytip = d['Cb'][1] + d['lip_len'] * d['h'][1] + d['throat_r']
    y_cut = PLATE_FRONT_Y + 0.3
    faces = [Part.Face(w) for w in shape.slice(V(0, 1, 0), y_cut)]
    neck = [f for f in faces if f.CenterOfMass.z > Z0 - 1 and abs(f.CenterOfMass.x) < 10]
    area = sum(f.Area for f in neck)
    zc = sum(f.Area * f.CenterOfMass.z for f in neck) / area
    I = sum(f.MatrixOfInertia.A11 + f.Area * (f.CenterOfMass.z - zc)**2 for f in neck)  # about x through zc
    cz = max(max(abs(f.BoundBox.ZMax - zc), abs(f.BoundBox.ZMin - zc)) for f in neck)
    M_neck = W * (ytip - y_cut)
    sig_neck = M_neck * cz / I
    tau_neck = 1.5 * W / area
    # (2) one arm: up to ALL of W on one lip end: bending + torsion along the curved arm
    m = model or snap_model(shape, d)
    xs, t, h = m['xs'], m['t'], d['height']
    Q = d['Cb'] + d['lip_len'] * d['h'] + (d['throat_r'] - d['t_tip'] / 2) * np.array(
        [math.cos(d['phi0'] - d['turn']), math.sin(d['phi0'] - d['turn'])])
    tang = np.gradient(xs, axis=0); tang /= np.linalg.norm(tang, axis=1)[:, None]
    r = Q - xs
    Mx, My = -W_arm * r[:, 1], W_arm * r[:, 0]          # moment of a downward W_arm at Q about each station
    T = Mx * tang[:, 0] + My * tang[:, 1]               # torsion
    Mb = -Mx * tang[:, 1] + My * tang[:, 0]             # bending about the in-plane normal
    sig_arm = 6 * np.abs(Mb) / (t * h**2)
    beta = (1 - 0.63 * t / h) / 3
    tau_arm = np.abs(T) / (beta * h * t**2)             # set-down: W_arm on one lip end
    free = t < 2.5 * d['t_root']                        # stations that are an arm, not the neck block
    tau_sustained = float(tau_arm[free].max()) / LOAD_DYNAMIC   # the same lever, W_s on one lip end
    # If the head bore only on the ring's back (y OY - Ro), the forward centre of mass would tip it: the barrel
    # top then pushes out through the throat with this force (couple over the ring height), static 2.5 kg.
    back_y = d['OY'] - (d['bore_r'] + d['t_root'])
    lever_out = W_s * (d['OY'] + COG_AHEAD - back_y) / d['height']
    # (3) the hook interface: moment about the lock line, against hook-j with the same load on its arm floor
    M_lock = W * (d['OY'] + COG_AHEAD - LOCK_Y)
    M_hookj = W * ((37.3 + 52.3) / 2 - LOCK_Y)
    # (4) the head on the ring top: bearing pressure if it sits on 25 % of the top face only
    # The extra web is not head-bearing area. Keep the original ring/neck bearing patch.
    bearing = shape.common(Part.makeBox(200, 200, 100, V(-100, PLATE_FRONT_Y + d['extension'], -50)))
    top = [f for f in bearing.Faces if abs(f.BoundBox.ZMin - (Z0 + d['height'])) < 1e-6 and f.BoundBox.ZLength < 1e-6]
    top_area = sum(f.Area for f in top)
    return dict(W=W, W_sustained=W_s, W_arm=W_arm, lip_share=lip_share, y_load=float(ytip), neck_area=area,
                neck_sigma=sig_neck, neck_tau=tau_neck, arm_sigma=float(sig_arm[free].max()),
                arm_tau=float(tau_arm[free].max()), arm_tau_sustained=tau_sustained,
                head_on_back_only_pushout_N=lever_out,
                lock_moment_Nm=M_lock / 1000, hookj_moment_Nm=M_hookj / 1000, top_area=top_area,
                bearing_MPa=W / (0.25 * top_area))


# Same material and safety factors as the existing shear screens, now explicitly applied to Z tension.
Z_LIMITS = dict(sustained=float(PETG_BASIC['sigma_tensile_z']) / 3,
                momentary=float(PETG_BASIC['sigma_tensile_z']) / 1.5)
SAG_MAX = 2.0  # mm immediate elastic tip drop, including the deliberately flexible interface bound below


def section_properties(shape, axis, position) -> dict[str, Any]:
    """Net CAD section, including holes and slots (never add an inner wire as material)."""
    faces = Part.makeFace(shape.slice(axis, position), 'Part::FaceMakerBullseye').Faces
    area = sum(f.Area for f in faces)
    cy = sum(f.Area * f.CenterOfMass.y for f in faces) / area
    cz = sum(f.Area * f.CenterOfMass.z for f in faces) / area
    ix = sum(f.MatrixOfInertia.A11 + f.Area * ((f.CenterOfMass.y - cy)**2 +
                                             (f.CenterOfMass.z - cz)**2) for f in faces)
    iy = sum(f.MatrixOfInertia.A22 + f.Area * (f.CenterOfMass.z - cz)**2 for f in faces)
    bb = Part.makeCompound(faces).BoundBox
    return dict(area=area, cy=cy, cz=cz, ix=ix, iy=iy, xmin=bb.XMin, xmax=bb.XMax,
                ymin=bb.YMin, ymax=bb.YMax, zmin=bb.ZMin, zmax=bb.ZMax)


def support_report(shape, d, model=None) -> dict[str, Any]:
    """Nominal beam screens, not FEA or a rating. Measure the web and net tongue/plate sections.

    Conservatively carry the complete load/moment across each interface section, ignoring the
    receiver's distributed support. Cover the nut-slot ramp, bore and uncut section explicitly.
    The horizontal section stresses include biaxial bending for the ONE-lip case. Its front is
    in interlayer tension; rear compression is also screened against the Z tensile allowable.
    The dovetail takes the pitch couple. Gravity seats the tongue; nevertheless charge the lock
    with the entire vertical load, including nut-roof bearing and punching shear. Bolt preload,
    receiver flexibility/slip and long-term creep are not modelled.

    Sag uses Castigliano bending + rectangular-section torsion + transverse shear at the ring,
    and the measured web. Also report an intentionally soft interface bound: the whole 33.5 mm
    tongue/plate is a vertical cantilever, fixed only at its bottom. Integrate its net sections
    between every slot/ramp/bore transition. Dovetail support should reduce that component;
    clamp/rod motion is extra. Nominal CAD sections use the existing solid-beam screening
    assumption; actual perimeter/infill stiffness and creep need the physical hang test.
    """
    m: dict[str, Any] = model or snap_model(shape, d)
    h = d['height']
    xs, t, ds = m['xs'], m['t'], m['ds']
    Q = d['Cb'] + d['lip_len'] * d['h'] + (d['throat_r'] - d['t_tip'] / 2) * np.array(
        [math.cos(d['phi0'] - d['turn']), math.sin(d['phi0'] - d['turn'])])
    free = t < 2.5 * d['t_root']
    tang = np.gradient(xs, axis=0); tang /= np.linalg.norm(tang, axis=1)[:, None]
    r = Q - xs
    torsion = -r[:, 1] * tang[:, 0] + r[:, 0] * tang[:, 1]
    bending = r[:, 1] * tang[:, 1] + r[:, 0] * tang[:, 0]
    # Lower-end modulus and conservative shear modulus from the Z flexural modulus, nu=0.4.
    E = E_RANGE[0]
    Ez = 0.9 * float(PETG_BASIC['E_flex_z'])
    Gz = Ez / (2 * (1 + 0.4))
    he = h - d['top_round'] - d['bed_chamfer']  # inscribed section excludes the rounded/chamfered edges
    J = he * t**3 * (1 - 0.63 * t / he) / 3
    I = t * he**3 / 12
    arm_c = float(np.sum((bending**2 / (E * I) + torsion**2 / (Gz * J) +
                         1.2 / (Gz * he * t))[free] * ds[free]))
    # Use the narrowest straight web, including its actual top/bottom edge treatment.
    web = section_properties(shape, V(0, 1, 0), PLATE_FRONT_Y + d['neck_round'] + 0.01)
    b = web['xmax'] - web['xmin']
    web_j = he * b**3 * (1 - 0.63 * b / he) / 3
    web_beta = (1 - 0.63 * b / he) / 3
    root_y = float(xs[free, 1].min())
    length = root_y - PLATE_FRONT_Y
    # Integrate squared moment arms exactly along the straight web.
    e = float(Q[1] - PLATE_FRONT_Y)
    web_c = (e**3 - (e - length)**3) / (3 * E * web['ix']) + 1.2 * length / (Gz * web['area'])
    web_twist_c = Q[0]**2 * length / (Gz * web_j)
    interface = shape.common(Part.makeBox(100, PLATE_FRONT_Y + 50, 100, V(-50, -50, -50)))
    cuts = [-13.5, -11.05, -10.99, -10.8, -10.45, -8.21, -8.19, -6.01, -5.99, 0, 20]
    sections = [dict(z=z, **section_properties(interface, V(0, 0, 1), z)) for z in cuts]
    roof = section_properties(interface, V(0, 0, 1), -8.19)
    slot = section_properties(interface, V(0, 0, 1), -8.21)
    # Hex-nut footprint minus the lock bore, measured from the unchanged interface.
    hexagon = Part.makePolygon([V(5.7 / math.sqrt(3) * math.cos(k * math.pi / 3),
                                  LOCK_Y + 5.7 / math.sqrt(3) * math.sin(k * math.pi / 3), -8.19)
                               for k in range(7)])
    nut_face = Part.Face(hexagon)
    nut_face = nut_face.cut(Part.Face(Part.Wire(Part.makeCircle(1.65, V(0, LOCK_Y, -8.19)))))
    roof_area = nut_face.Area
    # At least 2.2 mm from the slot roof (-8.2) to the bore end (-6); use the hex perimeter.
    punching_area = 6 * 5.7 / math.sqrt(3) * 2.2
    cases = {}
    for name, W in [('hang_2kg', PUMP_MASS * G), ('hang_2_5kg', LOAD_MASS * G),
                    ('set_down_2_5kg_x2', LOAD_MASS * G * LOAD_DYNAMIC)]:
        rows = []
        for s in sections:
            # Actual material vertices, not the empty corners of the bounding box.
            faces = Part.makeFace(interface.slice(V(0, 0, 1), s['z']), 'Part::FaceMakerBullseye')
            values = [-W / s['area'] + W * (Q[1] - s['cy']) * (v.Point.y - s['cy']) / s['ix'] +
                      W * Q[0] * v.Point.x / s['iy'] for v in faces.Vertexes]
            rows.append(dict(z=s['z'], tension=max(values), compression=-min(values)))
        tau_direct = 1.5 * W / (t * he)
        tau_torsion = W * np.abs(torsion) / (((1 - 0.63 * t / he) / 3) * he * t**2)
        cases[name] = dict(
            W=W, web_bending=W * e * max(web['zmax'] - web['cz'], web['cz'] - web['zmin']) / web['ix'],
            web_interlayer_shear=1.5 * W / web['area'] + W * abs(Q[0]) / (web_beta * he * b**2),
            plate_tongue_z_tension=max(row['tension'] for row in rows),
            plate_tongue_z_compression=max(row['compression'] for row in rows), sections=rows,
            ring_bending=float((6 * W * np.abs(bending) / (t * he**2))[free].max()),
            ring_interlayer_shear=float((tau_direct + tau_torsion)[free].max()),
            lock_nut_roof_bearing=W / roof_area, lock_nut_roof_shear=W / punching_area,
            lock_shank_tension=W / 5.03,  # M3 tensile stress area; whole load conservatively allocated to lock
        )
    # Three-point Gauss quadrature, split at every geometric transition; prismatic spans are exact.
    levels = [-13.5, -11, -10.8, -10.45, -8.2, -6, 20]
    nodes, weights = np.polynomial.legendre.leggauss(3)
    interface_c = interface_one_c = 0.0
    for lo, hi in zip(levels[:-1], levels[1:]):
        for node, weight in zip(nodes, weights):
            s = section_properties(interface, V(0, 0, 1), (lo + hi) / 2 + node * (hi - lo) / 2)
            base = ((Q[1] - s['cy'])**2 / s['ix'] + 1 / s['area']) / Ez
            dz = weight * (hi - lo) / 2
            interface_c += base * dz
            interface_one_c += (base + Q[0]**2 / (Ez * s['iy'])) * dz
    W = PUMP_MASS * G
    sag = dict(ring_two_lips=W * arm_c / 2, web=W * web_c, interface_bound=W * interface_c,
               two_lips_total=W * (arm_c / 2 + web_c + interface_c),
               one_lip_total=W * (arm_c + web_c + web_twist_c + interface_one_c),
               fixed_interface_two_lips=W * (arm_c / 2 + web_c), E_xy=E, E_z=Ez, G_z=Gz,
               limit_mm=SAG_MAX)
    reference = 5 * G * ((37.3 + 52.3) / 2 - LOCK_Y)
    rod_reference = 5 * G * (37.3 + 52.3) / 2
    moments = {name: dict(lock_line_Nm=c['W'] * (d['OY'] + COG_AHEAD - LOCK_Y) / 1000,
                         lock_line_versus_j_5kg=c['W'] * (d['OY'] + COG_AHEAD - LOCK_Y) / reference,
                         rod_axis_Nm=c['W'] * (d['OY'] + COG_AHEAD) / 1000,
                         rod_axis_versus_j_5kg=c['W'] * (d['OY'] + COG_AHEAD) / rod_reference)
               for name, c in cases.items()}
    return dict(cases=cases, sag_mm=sag, clamp_moments=moments, hook_j_5kg_Nm=reference / 1000,
                hook_j_5kg_rod_axis_Nm=rod_reference / 1000,
                z_limits=Z_LIMITS, nut_roof_area=roof_area, nut_punching_area=punching_area,
                roof_net_area=roof['area'], slot_net_area=slot['area'], web=web,
                assumptions=support_report.__doc__)


# ------------------------------------------------------------------ outputs
def export(shape, code):
    CAD.mkdir(parents=True, exist_ok=True); PRINT.mkdir(parents=True, exist_ok=True)
    SE.write_step(CAD / f'{code}.step', shape.exportStep)          # same geometry: the file stays
    pose = shape.copy()
    bb = pose.BoundBox
    pose.translate(V(-(bb.XMin + bb.XMax) / 2, -(bb.YMin + bb.YMax) / 2, -bb.ZMin))
    mesh = MeshPart.meshFromShape(Shape=pose, LinearDeflection=.02, AngularDeflection=.1, Relative=False)
    mesh.write(str(PRINT / f'{code}.stl'))
    return pose


def build():
    report = dict(source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                  accessories_sha256=hashlib.sha256((HERE / 'accessories.py').read_bytes()).hexdigest(),
                  coordinates='Clamp-local: rod axis x=y=0, wall y=-21, receiver centre z=0, +y room',
                  print='Standing as installed: tongue, plate and ring all start on the bed (z -14). Bambu PETG Basic, '
                        'no supports, 5 wall loops.',
                  status='Third fit, RING_FIT -0.40 (the first print and the whole coupon were too loose); '
                         'no load rating.', coupon_test=COUPON_TEST, print_offset=PRINT_OFFSET,
                  print_offset_status=PRINT_OFFSET_STATUS,
                  material=PETG_BASIC, limit_status=LIMIT_STATUS, limits=LIMITS, eps_flex=EPS_FLEX,
                  load_limits=LOAD_LIMITS, validation_tests=VALIDATION_TESTS, model_notes=MODEL_NOTES,
                  k_hand=K_HAND,
                  cases=CASES, ring_fit=RING_FIT, ring_rule=rule_record(), parts={})
    shape, d = build_shape()
    export(shape, 'ring-holder')
    m, snap = snap_report(shape, d)
    old_shape, old_d = build_shape(dict(DESIGN, extension=0.0))
    rec = dict(volume_mm3=shape.Volume, mass_g=shape.Volume * PETG_BASIC['density'] * 1e-3,
               bbox=[shape.BoundBox.XMin, shape.BoundBox.XMax, shape.BoundBox.YMin, shape.BoundBox.YMax,
                     shape.BoundBox.ZMin, shape.BoundBox.ZMax],
               snap=snap, entry=entry_sweep(m, d), hanging=hanging_report(shape, d, m),
               support=support_report(shape, d, m),
               previous_hanging=hanging_report(old_shape, old_d),
               previous_support=support_report(old_shape, old_d),
               entry_stiff_hand_info=entry_sweep(m, d, 2 * K_HAND, [catch_range(d)], ('tight',)))
    lay = {k: (v.tolist() if isinstance(v, np.ndarray) else v) for k, v in d.items()}
    lay.update(barrel_axis_from_wall=lay['OY'] + AXIS_Y, bore_d=2 * lay['bore_r'], throat=2 * lay['throat_half'],
               wrap_deg=2 * math.degrees(lay['th1']), front_y=shape.BoundBox.YMax,
               front_from_wall=shape.BoundBox.YMax + AXIS_Y, width=shape.BoundBox.XLength)
    report['layout'] = lay
    report['parts']['ring-holder'] = rec
    # Remove only this builder's retired outputs. Never regenerate the rectangular family.
    for folder, suffix in ((CAD, '.step'), (PRINT, '.stl'), (ROOT / 'drawings/accessories', '.png')):
        for path in folder.glob('*ring-holder-rect' + suffix):
            path.unlink()
    coupon, clay = build_coupon()
    if '--coupon' in sys.argv[1:]:                           # the printed coupon is a record: re-export on request only
        export(coupon, 'ring-coupon')
    report['parts']['ring-coupon'] = dict(volume_mm3=coupon.Volume, solids=len(coupon.Solids), height=COUPON_H,
                                               notches=clay, test=COUPON_TEST)
    (CAD / 'ring-holder.json').write_text(json.dumps(report, indent=1, default=float) + '\n')
    return report


if __name__ == '__main__':
    import time
    t0 = time.time()
    rep = build()
    p = rep['parts']['ring-holder']
    lay = rep['layout']
    print(f"OY {lay['OY']} (barrel axis {lay['barrel_axis_from_wall']:.1f} from the wall), bore Ø{lay['bore_d']:.2f}, "
          f"throat {lay['throat']:.2f}, wrap {lay['wrap_deg']:.0f} deg, mass {p['mass_g']:.0f} g")
    for k, s in p['snap'].items():
        print(f"  {k:20s} push {s['push_max']:5.1f} N  pull {s['pull_max']:5.1f} N  eps {100*s['eps_max']:.2f} % "
              f"at {s['peak_theta_deg']:.0f} deg  open {s['opening_max']:.2f}  hug {s['hug_per_arm']:.1f} N/arm "
              f"seat eps {100*s['seat_eps']:.2f} %  seat {s['seat_y']:+.2f}")
    en = p['entry']
    for r in en['rows']:
        print(f"  entry {r['case']:8s} offset {r['offset']:.2f} (catch {en['catch']:.2f}, hand {r['k_hand']:g} N/mm): "
              f"eps {100*r['eps']:.2f} %  push {r['push']:.1f}  pull {r['pull']:.1f}  barrel x {r['barrel_x_max']:.2f}")
    print('  hanging', {k: round(v, 3) for k, v in p['hanging'].items()})
    print(f"  limits: {rep['limit_status']}:", {k: v['value'] for k, v in rep['limits'].items()})
    print('  coupon', {n: {k: round(v, 3) for k, v in c.items()} for n, c in rep['parts']['ring-coupon']['notches'].items()})
    print(f'built in {time.time() - t0:.1f} s')
