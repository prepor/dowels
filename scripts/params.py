"""Shared frame constants for Dowel Wall Storage v3, in millimetres.

Owned by the FRAME package (build.py, check.py, render.py import it). The
"SHARED INTERFACE" block below is the single source for both builders:
accessories.py imports it too, and integrate.py checks that the frame and
accessory outputs agree with it and that a change here reaches both.

Global frame (SPEC section 0): wall plane y=0, +y into the room, z=0 at the
bottom of the dowels, dowel axes at x = 20, 110, 200, 290, 380 and y = 21.
Seen from the room the frame is right-handed, so +x runs right-to-left.
Values marked "design choice" are untested CAD allowances, not measurements.

v3 mount (owner's spec): at every support one pan-head 5 x 70 wood screw
runs through a clearance hole in the rod, a clearance hole in the printed
support and into a 6 mm wall plug. The rod is drilled on the bench through its
supports' printed holes (no jig). A piece of tape on each support's back stays in
the joint, flat between the support's wall face and the wall.
"""
import math

# ---------------------------------------------------------------- printed holes (SPEC AM2)
# Every printed hole = functional nominal + functional clearance + printing
# allowance (0.2-0.3 mm). Name: (nominal, functional clearance, print allowance, basis).
PRINT_ALLOWANCE = 0.2
HOLES = {
    'cuff_bore': (22.0, 0.3, 0.2, 'slides over the Ø22 dowel'),
    'cuff_spine_slot': (18.0, 0.3, 0.2, 'slides over the 18 mm spine'),
}
MAKER_HOLES = {}   # no heat-set pockets in v3


def hole(name):
    nominal, clearance, allowance, _ = HOLES[name]
    return round(nominal + clearance + allowance, 3)


# ---------------------------------------------------------------- SHARED INTERFACE
# (frame and accessories both import these; never redefine them elsewhere)
DOWEL_D = 22.0                 # Ø22 pine rod (OBI Döllken Ø22 x 2400, cut to 1500), nominal
DOWEL_R = DOWEL_D / 2
WALL_GAP = 10.0                # clear gap wall -> wood (frozen)
AXIS_Y = WALL_GAP + DOWEL_R    # 21: dowel axis distance from the wall
PITCH = 90.0
DOWEL_X = tuple(20.0 + PITCH * i for i in range(5))
ROD_NOMINAL = 1500.0
ROD_MIN, ROD_MAX = 1498.0, 1502.0
Z_MIDDLE = 750.0               # middle fixing row = the level row of dots
# ---------------------------------------------------------------- end shared block

# Rows. The bottom ledge's inner face is the bottom datum (z=0): the rod stands on it. The
# top ledge never touches the rod: a hidden float covers the rod cut length (1498-1502) and
# the top support's placement error on the wall (marked with a tape measure and a level).
LEDGE_T = 3.0
TOP_PLACEMENT_TOL = 2.0          # ± top (and middle) support placement on the wall, design value
FLOAT_MIN = 1.0
TOP_FLOAT = FLOAT_MIN + TOP_PLACEMENT_TOL + (ROD_MAX - ROD_NOMINAL)     # 5: nominal float
FLOAT_RANGE = (FLOAT_MIN, TOP_FLOAT + TOP_PLACEMENT_TOL + (ROD_NOMINAL - ROD_MIN))   # 1..9
Z_BOTTOM_LEDGE_INNER = 0.0
Z_BOTTOM_LEDGE_OUTER = Z_BOTTOM_LEDGE_INNER - LEDGE_T          # -3
Z_TOP_LEDGE_INNER = ROD_NOMINAL + TOP_FLOAT                     # 1505
Z_TOP_LEDGE_OUTER = Z_TOP_LEDGE_INNER + LEDGE_T                 # 1508

# Support section (both support types). Design choices.
SPINE_W = 18.0
SPINE_HALF_W = SPINE_W / 2
SPINE_BLOCK_Y = AXIS_Y           # blank depth before the cradle is cut
CRADLE_R = 11.4                  # relieved cradle; 0.4 mm off the wood
CRADLE_Y = AXIS_Y - CRADLE_R     # 9.6 at x=0
LAND_ANGLE = 30.0                # deg from -y, both sides (inside the front edge rounds)
LAND_W = 1.6                     # tangential width of each flat seating land
LAND_R = DOWEL_R                 # lands are tangent to the true Ø22 datum
LEDGE_FRONT_Y = AXIS_Y           # ledge covers the back half of the end grain

# Every support's free face (the end away from the ledge) is FREE_FACE_OFFSET from its screw axis.
FREE_FACE_OFFSET = 18.5
# END support, local z: 0 = ledge outer face, negative toward the wood.
END_EDGE_DIST = 21.0             # ledge inner face -> screw axis: the bottom rod end distance; at the top
                                 # the end distance is END_EDGE_DIST - float = 12..20 (nominal 16)
END_MIN_EDGE = 12.0              # minimum end-grain distance at the largest float
END_HOLE_Z = -LEDGE_T - END_EDGE_DIST          # -19
END_FREE_Z = END_HOLE_Z - FREE_FACE_OFFSET     # -37.5: free face
# MIDDLE support, local z: 0 = screw axis (global z = Z_MIDDLE).
MID_TOP_Z = FREE_FACE_OFFSET     # 18.5: free face
MID_BOTTOM_Z = -19.5

# Support screw hole: PRINTED, and it is the template for the rod (owner's decision, 2026-10-28: no drilling jig; the
# rod is drilled through each support's own hole). The support prints on its flat wall face, so the hole is vertical:
# plain round, no teardrop. Printed undersize and reamed by the Ø6 brad-point on first use, as it drills the rod:
# Ø5.9 is under the smallest h9 drill (5.97) even if the hole prints true, so the guide is always the drill's own size;
# vertical FDM holes print up to ~0.2 small, which still leaves only ~0.15 of stock a side, cut in solid PETG. Range:
# >= 5.8 keeps the stock that small, <= 5.95 keeps the nominal under the drill. 0.4 x 45° chamfer at the wall face
# (the bed) against elephant foot. The Ø5 screw (thread <= 5.1) passes freely through the reamed hole (>= 5.97).
SUPPORT_HOLE_PRINT_D = 5.9                             # printed (CAD) diameter
SUPPORT_HOLE_PRINT_RANGE = (5.8, 5.95)                 # allowed nominal: enough stock, still under the drill
SUPPORT_HOLE_CHAMFER = 0.4                             # x 45°, at the wall face (the bed face in print)
SUPPORT_HOLE_D = 6.0                                   # as installed: reamed by the Ø6 brad-point
SUPPORT_ENTRY_Y = CRADLE_Y                             # 9.6: where the drill leaves the support (cradle bottom)

# Tape: tesa Powerbond Indoor 19 mm x 1.1 mm, one piece cut to the 18 mm support width, flat on the support's wall
# face (owner's decision, 2026-10-27: no channel, the face prints flat and solid). The tape stays in the joint: the screw
# clamps the support onto the wall through the foam. The support is 0.5 mm thinner on its wall side, so the model
# (tape clamped to 0.5) keeps the rod back at y = 10. How far the screw squashes the foam is not known: the gap below
# is a design range, not a measurement. 0.5, not 1.0: the clamp's rear saddle passes the wall with 0.48 mm at a 10 mm
# gap (integration check), so the gap must not shrink much below 10 even with the foam fully crushed. The tape is
# therefore part of the geometry, not only a placing aid: without it the rod back sits at 9.5 and the saddle hits the wall.
TAPE_W, TAPE_T = 19.0, 1.1
SUPPORT_BACK_Y = 0.5                         # the support's flat wall face in the model: on the tape, clamped to 0.5
TAPE_CLAMPED_T = (0.3, TAPE_T)               # tape under the screw: fully crushed foam (guess) .. not compressed
ROD_GAP_RANGE = tuple(round(WALL_GAP - SUPPORT_BACK_Y + t, 3) for t in TAPE_CLAMPED_T)   # 9.8..10.6 rod back to wall

# Screw: SPAX Halbrundkopf (pan head) 5 x 70, T20, WIROX (SPAX 0201010500703, amazon.de B007259RZ0). SPAX ETA-12/0114
# Annex A22: head Ø9.9 ± 0.6 (9.3..10.5), height 3.4 max, flat bearing face. L = 70 under the head; the thread is 61
# long from the tip, so ~9 mm of plain neck sits under the head. The CAD envelope is Ø5 over the full length.
SCREW_D, SCREW_L = 5.0, 70.0
SCREW_HEAD_D, SCREW_HEAD_K = 9.9, 3.4
SCREW_HEAD_D_SPEC = (9.3, 10.5)
SCREW_HEAD_ROUND = 1.2           # envelope only: the domed top edge
SCREW_THREAD_L = 61.0
SCREW_NECK_L = SCREW_L - SCREW_THREAD_L              # 9: plain neck under the head
# Sorting on arrival (calipers, outside jaws). The pack has 100 and the frame needs 15: use only heads <= 10.0,
# and the thread must measure <= 5.1 over the crests. check.py proves the head fit with these limits; the spec
# maximum 10.5 must fail it.
SCREW_HEAD_D_USE = 10.0
SCREW_THREAD_D_RANGE = (4.9, 5.1)    # design range of the thread over the crests (nominal 5.0)
SCREW_ALT_L = 60.0               # a 5 x 60 only if the fixture is <= 25 mm
# Plug: fischer DuoPower 6 x 30 (screws Ø4-5), set flush in a Ø6 hole.
PLUG_D, PLUG_L = 6.0, 30.0
WALL_HOLE_D = 6.0
WALL_HOLE_DEPTH = 50.0           # >= screw tip depth + 5 mm

# Rod: Ø6 brad-point clearance hole, then a flat-floored Ø11 counterbore 6.5 mm deep from the crown, piloted in the
# hole (tool below). The pan head does not centre itself. Seated square (nominal), its top is 1.6 mm below the lowest
# point of the rim; landing tilted on its worst line, with the recess at its worst offset, it is 0.11 mm below
# (check.py: pan_head_seats_in_recess). Whether tightening then pulls a tilted head flat is unverified.
CROWN_Y = AXIS_Y + DOWEL_R       # 32
ROD_HOLE_D = 6.0
CB_D, CB_DEPTH = 11.0, 6.5
CB_FLOOR_Y = CROWN_Y - CB_DEPTH  # 25.5
HEAD_TOP_Y = CB_FLOOR_Y + SCREW_HEAD_K                             # 28.9
SCREW_TIP_Y = CB_FLOOR_Y - SCREW_L                                 # -44.5
THREAD_TOP_Y = SCREW_TIP_Y + SCREW_THREAD_L                        # 16.5: plain neck above, inside the rod hole
FIXTURE_T = CB_FLOOR_Y                                             # 25.5: head bearing -> wall surface
FISCHER_MIN_L = FIXTURE_T + PLUG_L + SCREW_D                       # 60.5
HEAD_AIM_GAP_MIN = 0.4           # radial gap round a sorted head centred in the recess: enough to see and steer

# Bench drilling (the CAD's drill envelope): the rod lies crown down on a scrap board with its supports on top; the drill
# goes in from each support's back, square to it, and its lips leave the crown 1 mm into the board.
DRILL6_LIPS_Y = CROWN_Y + 1.0    # 33: the drill points +y (from the wall face toward the crown)
BRAD_SPUR_L, BRAD_SPUR_D = 1.2, 1.5

# Cuff (end cap Ø27 x 33 stone sleeve). Local z as the END support (0 = ledge top).
# Printed closed end down (owner's question, 2026-10-28: mouth down left the end wall, the face seen on every cap, a
# 22.5 mm bridge): the visible end face is the first layer; the bore, spine slot and slits open upward.
CUFF_D = 27.0
CUFF_H = 33.0                    # covers the float and the counterbore (28 in v2)
CUFF_TOP_T = 2.0
CUFF_TOP_Z = CUFF_TOP_T                      # +2
CUFF_MOUTH_Z = CUFF_TOP_Z - CUFF_H           # -31
CUFF_BORE_D = hole('cuff_bore')                         # 22.5
CUFF_SLOT_HALF = hole('cuff_spine_slot') / 2           # 9.25
CUFF_EDGE_R = 1.5                # end-face edge: R1.5 from the side down to 45°, then a 45° run-out to the face
CUFF_EDGE_RUNOUT = CUFF_EDGE_R * (2 - math.sqrt(2))   # 0.88: the run-out meets the face this far in from Ø27 (on the
                                                      # bed: nothing faces down under 45°, and it hides elephant foot)
CUFF_MOUTH_CHAMFER = 0.6
CUFF_LEADIN = 0.6
SLIT_ANGLE = 75.0                # deg from -y: flexure slits, out of the front view
SLIT_W = 0.8
SLIT_TOP_Z = -10.0               # finger root; the ridge stays 12 mm from it, as in v2
DETENT_Z = -22.0                 # ridge on the fingers
RIDGE_H = 0.6                    # ridge tip at x = 8.65
RIDGE_Y0, RIDGE_Y1 = 11.5, 13.8  # stays 0.3 mm clear of the wood behind the spine
GROOVE_DEPTH = 0.7               # 90 deg V-groove on both spine sides
GROOVE_OFFSET = 0.5              # groove centre sits 0.5 mm further from the ledge than the ridge:
GROOVE_Z = DETENT_Z - GROOVE_OFFSET  # the ridge rides 0.15 mm up the 45 deg flank nearer the ledge,
GROOVE_Y0, GROOVE_Y1 = 10.0, 15.5    # so the finger preload pulls the end wall onto the ledge (AM1)
SLOT_CLEAR = CUFF_SLOT_HALF - 9.0                                     # 0.25
DETENT_PRELOAD = GROOVE_OFFSET - (SLOT_CLEAR - RIDGE_H + GROOVE_DEPTH)  # 0.15 finger deflection seated
DETENT_RELEASE = RIDGE_H - SLOT_CLEAR                                   # 0.35 finger deflection to pull off

# Optional cover dot for the middle Ø11 counterbore (R11 crown, seats on the screw head).
DOT_D = CB_D - 0.1
DOT_BOTTOM_Y = HEAD_TOP_Y                    # 28.9
DOT_RIB_H, DOT_RIB_W = 0.12, 0.6

# Support refinements (exposed corners only; datum faces and seats untouched).
FRONT_ROUND_R = 1.5              # front vertical edges where the side meets the cradle
END_CORNER_R = 2.0               # side/end-face corners of the free faces and the middle support foot
CRADLE_CHAMFER = 1.0             # cradle edge at those end faces
END_ROUND_TOP_Z = CUFF_MOUTH_Z - 0.5   # END support: rounds only below the cuff (detent stays flat)

# Drilling (owner's decision, 2026-10-28: no drilling jig). The rod lies in its three supports on the bench; the Ø6
# brad-point goes in from each support's back, reams the printed hole to its own size and drills straight through the
# rod (see SUPPORT_HOLE_PRINT_D). Design values, not measured.
DRILL_D = (5.97, 6.00)                       # Ø6 brad-point, h9: shank and guided flutes (design; not measured)
DRILL_FLUTE_L, DRILL_L = 57.0, 93.0          # Bosch 93 / 57
HOLE_D_MAX = 6.20                            # a drilled Ø6 hole in pine or PETG (design value; not measured)
# The support as the rod's drill guide: drill to reamed support hole, typical .. worst (design values; not measured). Each
# support guides one hole, once, in the pass that reams it: no wear. Worst = any drilled Ø6 hole on the smallest drill.
SUPPORT_GUIDE_C = (0.03, round(HOLE_D_MAX - DRILL_D[0], 3))
WANDER_WALL = 0.08                           # brad-point wander through the 22 mm of pine
ROD_RESEAT = 0.05                            # rod re-seated on its lands between drilling and screwing
PLUG_CENTRING = 0.5                          # support on its plug: Ø5 screw in the Ø6 hole
PRINT_SIZE_ERR, PRINT_POS_ERR = 0.15, 0.15
ROD_D_RANGE, ROD_OVAL = (21.8, 22.2), 0.2
# Counterbore: FORMAT DIN 373 11 x 5 HSS ("M6 Kernloch", amazon.de B003YCAW6I), fixed Ø5 pilot in the Ø6 rod hole,
# Ø8 shank; depth set by a DIN 705 A 8 collar (IdtTrade B0C1XCW71F, 8 x 16 x 8) bearing on a printed ring that rests
# on the crown. The pilot has ~0.5 mm radial play: the recess may sit off the hole by up to (hole - pilot) / 2.
CB_PILOT_D, CB_PILOT_L, CB_CUT_L, CB_SHANK_D, CB_TOOL_L = 5.0, 6.0, 12.0, 8.0, 80.0
CB_PILOT_D_MIN = CB_PILOT_D - 0.05           # design allowance under the nominal pilot
CB_COLLAR_D, CB_COLLAR_B = 16.0, 8.0
CB_RING_L = 15.0                             # printed depth ring, rests on the crown
CB_COLLAR_SEP = CB_RING_L + CB_DEPTH         # 21.5: collar face to cutter face (zero on the ring, then 6.5 AWAY)

# Bambu H2D single-nozzle build volume, a conservative footprint check.
BED_X, BED_Y, BED_Z = 325.0, 320.0, 320.0


def end_spine_global_z(local_z, top):
    """Map END-support local z to global z for the top or the (rotated) bottom support."""
    return Z_TOP_LEDGE_OUTER + local_z if top else Z_BOTTOM_LEDGE_OUTER - local_z


HOLE_Z = {  # global screw axes per row
    'bottom': end_spine_global_z(END_HOLE_Z, False),   # 16
    'middle': Z_MIDDLE,                                  # 750
    'top': end_spine_global_z(END_HOLE_Z, True),       # 1484
}
FREE_FACE_Z = {  # (z, direction of the free face's outward normal)
    'bottom': (end_spine_global_z(END_FREE_Z, False), +1),  # 34.5, faces up
    'middle': (Z_MIDDLE + MID_TOP_Z, +1),                    # 768.5, faces up
    'top': (end_spine_global_z(END_FREE_Z, True), -1),      # 1465.5, faces down
}
OVERALL_Z = (end_spine_global_z(CUFF_TOP_Z, False), end_spine_global_z(CUFF_TOP_Z, True))
FINISHED_WIDTH = (DOWEL_X[-1] + CUFF_D / 2) - (DOWEL_X[0] - CUFF_D / 2)   # 387
SUPPORT_BANDS = {  # z extent of each support row (no accessory may cross these)
    'bottom': (OVERALL_Z[0], FREE_FACE_Z['bottom'][0]),
    'middle': (Z_MIDDLE + MID_BOTTOM_Z, Z_MIDDLE + MID_TOP_Z),
    'top': (FREE_FACE_Z['top'][0], OVERALL_Z[1]),
}
